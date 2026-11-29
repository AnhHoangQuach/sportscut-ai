"""T-061 Tester acceptance tests: `sportscut diagnose VIDEO --json [--frames DIR]` (written from the ACs)."""
import ast, importlib.util, json, math, subprocess, sys
from pathlib import Path
import numpy as np, pytest
from sportscut import detect, diagnose, media, pipeline
from sportscut.cli import main
from sportscut.events import audio_cues, incidents, scoreboard
ROOT = Path(__file__).resolve().parents[1]
DECISIONS = ROOT / "docs/superpowers/DECISIONS.md"
BAND_VF = "fps=1,scale=160:90,format=gray,crop=160:30:0:0"
KEYS = {"start", "end", "start_mmss", "end_mmss", "peak_t", "peak_mmss", "peak_z", "roar_run_s", "max_residual_db",
        "voice_share", "board", "event", "confidence", "clip_start", "clip_end", "goal_reject"}
def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    spec.loader.exec_module(module := importlib.util.module_from_spec(spec))
    return module
def _cli(*args):
    return subprocess.run([sys.executable, "-m", "sportscut", *map(str, args)], cwd=ROOT, capture_output=True, text=True)
def _decision_json(marker):
    (line,) = [l for l in DECISIONS.read_text(encoding="utf-8").splitlines() if marker in l and "{" in l]
    return json.loads(line[line.index("{"):])
@pytest.fixture(scope="module")
def phone(require_ffmpeg, tmp_path_factory):
    out = tmp_path_factory.mktemp("t061_acc_phone")
    (build := _load(ROOT / "tests/fixtures/eval_phone/build.py", "t061_acc_phone_build")).build_all(out)
    return out, build, {name: diagnose.diagnose(out / name / "video.mp4") for name in build.CASES}
def test_ac1_cli_json_one_line_and_indented(phone, capsys):
    out, _b, reports = phone
    video = out / "pitch_a" / "video.mp4"
    assert (run := _cli("diagnose", video, "--json")).returncode == 0, run.stderr
    (line,) = run.stdout.strip().splitlines()
    top = json.loads(line)
    assert set(top) >= {"video", "duration_s", "duration", "board", "residual_db_median", "residual_db_p95", "thresholds", "candidates"}
    assert top["board"] in {"none", "implausible", "plausible"} and top["video"] == str(video)
    assert top["duration"] == diagnose.mmss(top["duration_s"]) == "10:00"
    assert top["thresholds"] == {k: getattr(scoreboard, k) for k in ("ROAR_DB", "ROAR_SEC", "VOICE_SHARE")}
    assert isinstance(top["residual_db_median"], float) and top["residual_db_p95"] >= top["residual_db_median"]
    assert main(["diagnose", str(video)]) == 0 and (text := capsys.readouterr().out)
    assert len(text.strip().splitlines()) > 1 and json.loads(text) == top == reports["pitch_a"]
def test_ac2_one_object_per_candidate_with_scoreboard_features(phone):
    out, build, reports = phone
    for name in build.CASES:
        raw = sorted(detect.find_highlights(video := out / name / "video.mp4", top=None), key=lambda s: s.start)
        cands = reports[name]["candidates"]
        assert len(cands) == len(raw) > 0 and [c["start"] for c in cands] == sorted(c["start"] for c in cands)
        residual = detect.loudness_residual(samples := media.extract_audio(video))
        for c, seg in zip(cands, raw):
            assert set(c) == KEYS, name
            assert (c["start"], c["end"], c["peak_z"]) == (round(seg.start, 2), round(seg.end, 2), round(seg.score, 2))
            (peak_t, run), (_p, left, right) = (f(residual, seg.start, seg.end) for f in (scoreboard.roar, scoreboard._roar_bounds))
            assert (c["peak_t"], c["roar_run_s"]) == (round(peak_t, 2), run)
            assert c["voice_share"] == round(scoreboard.voice_share(samples, left, right), 3)
            assert c["start_mmss"] == diagnose.mmss(seg.start) and c["peak_mmss"] == diagnose.mmss(peak_t)
def test_ac3_ac4_goal_gust_and_chances_on_both_pitches(phone):
    out, build, reports = phone
    for name, case in build.CASES.items():
        cands = reports[name]["candidates"]
        for label in [l for l in build.case_labels(name) if l["type"] == "goal"]:
            assert (hit := [c for c in cands if c["start"] < label["end"] and label["start"] < c["end"]]), label
            assert all((c["event"], c["confidence"], c["goal_reject"]) == ("goal", 0.4, None) for c in hit), hit
        g0, gd = case["gust"]
        gust = [c for c in cands if g0 <= c["peak_t"] < g0 + gd]
        assert [(c["event"], c["goal_reject"]) for c in gust] == [("other", "voice_share<VOICE_SHARE")], (name, gust)
        chance = [c for c in cands if any(t0 <= c["peak_t"] < t0 + d for t0, d in case["chances"])]
        assert len(chance) == len(case["chances"]), (name, chance)
        assert all(c["goal_reject"] == "roar_run<ROAR_SEC" and c["event"] != "goal" for c in chance), chance
def test_ac5_goal_reject_order_live_thresholds_and_no_copies(monkeypatch):
    f, gr = lambda db=8.0, run=7, voice=0.9: {"max_residual_db": db, "roar_run_s": run, "voice_share": voice}, diagnose.goal_reject
    assert gr(f(db=None, run=0, voice=0.0), "plausible", "goal") is None
    assert gr(f(db=None, run=0, voice=0.0), "plausible", "other") == "no_peak>=ROAR_DB"
    assert gr(f(run=1, voice=0.0), "plausible", "controversy") == "roar_run<ROAR_SEC"
    assert gr(f(voice=0.0), "plausible", "controversy") == "event:controversy"
    assert gr(f(voice=0.0), "plausible", "save") == "no_board_change"
    assert gr(f(voice=0.0), "implausible", "other") == "voice_share<VOICE_SHARE"
    assert gr(f(), "none", "red_card") == "event:red_card"
    monkeypatch.setattr(scoreboard, "ROAR_DB", 8.5)
    assert gr(f(), "none", "other") == "no_peak>=ROAR_DB"
    monkeypatch.setattr(scoreboard, "ROAR_DB", 6.0), monkeypatch.setattr(scoreboard, "ROAR_SEC", 8)
    assert gr(f(), "none", "other") == "roar_run<ROAR_SEC"
    monkeypatch.setattr(scoreboard, "VOICE_SHARE", 0.95), monkeypatch.setattr(scoreboard, "ROAR_SEC", 6)
    assert gr(f(), "none", "other") == "voice_share<VOICE_SHARE"
    names = {"ROAR_DB", "ROAR_SEC", "VOICE_SHARE"}
    for node in ast.walk(ast.parse((ROOT / "sportscut/diagnose.py").read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            assert not names & {a.name for a in node.names} and not any(a.name == "*" for a in node.names)
        if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            assert getattr(node, "id", getattr(node, "attr", None)) not in names, ast.dump(node)
@pytest.mark.parametrize("box, ok, want", [(None, True, "none"), ((0, 0, 9, 9), False, "implausible"), ((0, 0, 9, 9), True, "plausible")])
def test_ac6_board_status(monkeypatch, box, ok, want):
    frames = np.zeros((4, 30, 160), np.uint8)
    monkeypatch.setattr(scoreboard, "find_box", lambda fr: box if fr is frames else 1 / 0)
    monkeypatch.setattr(scoreboard, "score_changes", lambda fr, b: ["chg"] if b == box else 1 / 0)
    monkeypatch.setattr(scoreboard, "plausible_board", lambda fr, b, c: ok if (b, c) == (box, ["chg"]) else 1 / 0)
    assert diagnose.board_status(frames) == want
class Spy:  # T-056 pattern: count ffmpeg decodes of the video
    def __init__(self, monkeypatch, video):
        self.video, self.audio, self.band, self.frames, self.real = str(video), 0, 0, [], subprocess.run
        monkeypatch.setattr(media.subprocess, "run", self)
    def __call__(self, args, *a, **kw):
        args_list = [str(x) for x in args] if isinstance(args, (list, tuple)) else []
        if "-i" in args_list and args_list[args_list.index("-i") + 1] == self.video:
            self.audio += "f32le" in args_list
            self.band += BAND_VF in args_list
            if "-frames:v" in args_list and args_list[-1].endswith(".jpg"):
                self.frames.append(args_list)
        return self.real(args, *a, **kw)
def test_ac7_ac8_frames_seek_only_and_single_decode(phone, tmp_path, monkeypatch):
    video = phone[0] / "pitch_b" / "video.mp4"
    monkeypatch.setattr(media, "_audio_cache", None), monkeypatch.setattr(media, "_band_cache", None)
    spy = Spy(monkeypatch, video)
    report = diagnose.diagnose(video, frames_dir=(dest := tmp_path / "new" / "frames"))
    assert (spy.audio, spy.band) == (1, 1)
    assert len(spy.frames) == 3 * len(cands := report["candidates"]) == len(list(dest.iterdir())) > 0
    for c in cands:
        stem = diagnose.mmss(c["peak_t"]).replace(":", "")
        assert c["frames"] == [f"{stem}_-5.jpg", f"{stem}_+0.jpg", f"{stem}_+30.jpg"]
        assert {media.probe_size(dest / n)[0] for n in c["frames"]} == {480}
    for args in spy.frames:
        assert args.index("-ss") < args.index("-i") and args[args.index("-frames:v") + 1] == "1"
        assert 0.0 <= float(args[args.index("-ss") + 1]) <= report["duration_s"] - 0.5 + 1e-3
def test_ac7_seek_times_clamped_on_short_video(synthetic_video, tmp_path, monkeypatch):
    spy = Spy(monkeypatch, synthetic_video)
    duration = media.probe_duration(synthetic_video)
    assert diagnose.write_frames(synthetic_video, 2.4, duration, tmp_path / "f") == ["0002_-5.jpg", "0002_+0.jpg", "0002_+30.jpg"]
    times = [float(a[a.index("-ss") + 1]) for a in spy.frames]
    assert times == pytest.approx([0.0, 2.4, max(duration - 0.5, 0.0)], abs=1e-3)
    assert all(media.probe_size(tmp_path / "f" / n)[0] == 480 for n in ("0002_-5.jpg", "0002_+0.jpg", "0002_+30.jpg"))
    report = diagnose.diagnose(synthetic_video)  # very short clip: no crash, same keys
    assert report["duration"] == "00:06" and all(set(c) == KEYS for c in report["candidates"])
def test_ac9_tag_events_equals_evaluate_chain_and_run_uses_it(phone, tmp_path, monkeypatch):
    video = phone[0] / "pitch_b" / "video.mp4"
    raw = detect.find_highlights(video, top=None)
    chain = audio_cues.tag_saves(video, incidents.tag_incidents(video, scoreboard.tag_goals(video, raw)))
    assert pipeline.tag_events(video, raw) == chain
    class Used(Exception): pass
    monkeypatch.setattr(pipeline, "tag_events", lambda *a, **kw: (_ for _ in ()).throw(Used()))
    with pytest.raises(Used): pipeline.run(video, tmp_path / "out")
def test_ac10_missing_file_and_no_audio_exit_1(require_ffmpeg, tmp_path):
    silent = tmp_path / "noaudio.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=black:s=160x120:r=10:d=3",
                    "-c:v", "mpeg4", "-an", str(silent)], check=True, capture_output=True)
    for path in (tmp_path / "missing.mp4", silent):
        run = _cli("diagnose", path, "--json")
        assert (run.returncode, run.stdout) == (1, "") and run.stderr.startswith("sportscut diagnose: error:"), (path, run.stderr)
def test_ac11_evals_equal_after_t059_and_after_t061_lines(phone, tmp_path):
    _load(ROOT / "tests/fixtures/eval/build.py", "t061_acc_broadcast_build").build_all(broadcast := tmp_path / "broadcast")
    for path, kind in ((broadcast, "broadcast"), (phone[0], "phone")):
        assert (run := _cli("eval", path, "--json")).returncode == 0, run.stderr
        assert json.loads(run.stdout) == _decision_json(f"{kind} eval after T-059") == _decision_json(f"{kind} eval after T-061"), kind
