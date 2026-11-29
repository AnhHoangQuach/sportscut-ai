"""T-059 Tester acceptance tests: a roar-only goal needs voiced (300-3000 Hz) audio."""
import ast, importlib.util, inspect, json, math, subprocess, sys
from pathlib import Path
import numpy as np, pytest
from sportscut import detect
from sportscut.events import audio_cues, scoreboard, spectrum
from sportscut.media import extract_audio
from sportscut.models import Segment as S

ROOT, SR = Path(__file__).resolve().parents[1], 16000
PLAYER, PHONE_H = "## Theo dõi cầu thủ: xuất video tổng hợp (player)", "### Kết quả đo video quay điện thoại (R-010)"
DECISIONS = ROOT / "docs/superpowers/DECISIONS.md"
def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    spec.loader.exec_module(module := importlib.util.module_from_spec(spec))
    return module
def _eval_line(path):
    run = subprocess.run([sys.executable, "-m", "sportscut", "eval", str(path), "--json"], cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    (line,) = run.stdout.strip().splitlines()
    return line
def _band(rng, n, lo, hi):  # unit-power noise limited to [lo, hi] Hz
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    spec[(f < lo) | (f > hi)] = 0
    return (x := np.fft.irfft(spec, n)) / x.std()
def mix(voice_power, rumble_power, seconds=30, seed=59):  # 500-2500 Hz "voices" + 50 Hz rumble
    voice = math.sqrt(voice_power) * 0.05 * _band(np.random.default_rng(seed), seconds * SR, 500, 2500)
    rumble = math.sqrt(2 * rumble_power) * 0.05 * np.sin(2 * np.pi * 50 * np.arange(seconds * SR) / SR)
    return (voice + rumble).astype(np.float32)
def test_ac1_spectrum_module_and_no_import_cycle():
    assert (spectrum.WINDOW, spectrum.CHUNK, audio_cues.WINDOW, audio_cues.CHUNK) == (1600, 600, 1600, 600)
    assert audio_cues.band_share is spectrum.band_share
    assert "def band_share" not in (ROOT / "sportscut/events/audio_cues.py").read_text(encoding="utf-8")
    tree = ast.parse((ROOT / "sportscut/events/spectrum.py").read_text(encoding="utf-8"))
    mods = [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    mods += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    assert mods and not any(m.startswith("sportscut.events") for m in mods), mods
    code = "import sys, sportscut.events.scoreboard; assert 'sportscut.events.audio_cues' not in sys.modules"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0
def test_ac2_voice_share_on_mixed_signals_and_edges():
    assert (scoreboard.VOICE_LOW, scoreboard.VOICE_HIGH, scoreboard.VOICE_SHARE) == (300.0, 3000.0, 0.5)
    assert 0.65 <= scoreboard.voice_share(mix(0.7, 0.3), 4, 24) <= 0.75   # mostly voices: above 0.5
    assert 0.25 <= scoreboard.voice_share(mix(0.3, 0.7), 4, 24) <= 0.35   # mostly rumble: below 0.5
    # [left, right) slicing at non-default seconds: voices only in seconds 7..12
    b = mix(0.0, 1.0)
    b[7 * SR:13 * SR] = mix(1.0, 0.0)[7 * SR:13 * SR]
    assert scoreboard.voice_share(b, 7, 13) >= 0.99
    assert scoreboard.voice_share(b, 13, 19) <= 0.01
    assert np.isclose(v := scoreboard.voice_share(b, 6, 13), spectrum.band_share(b[6 * SR:13 * SR], 300, 3000).mean())
    assert v == pytest.approx(6 / 7, abs=0.02)
    # empty, silent, shorter than one 0.1 s window, left == right, left > right
    for args in ((np.zeros(0, np.float32), 0, 5), (np.zeros(SR * 10, np.float32), 2, 8), (b[:1000], 0, 1), (b, 9, 9), (b, 12, 8)):
        assert scoreboard.voice_share(*args) == 0.0
_residual = lambda *runs, n=120: 10.0 * sum(((np.arange(n) >= x) & (np.arange(n) < y)) for x, y in runs)  # 10 dB runs
def test_ac3_two_roars_without_board_only_voiced_becomes_goal():
    residual, a = _residual((20, 30)), mix(0.0, 1.0, 60)
    a[20 * SR:30 * SR] = mix(1.0, 0.0, 60)[20 * SR:30 * SR]
    seg = S(18, 30, 5.0, "r")
    assert scoreboard.match_goals([seg], residual, None, 60, samples=a) == [S(18, 30, 5.0, "r; sustained roar 10s", "goal", 0.4)]
    assert scoreboard.match_goals([seg], residual, None, 60, samples=mix(0.0, 1.0, 60)) == [seg]
    # two roars, the voiced one at 61-69, the rumble one at 31-38
    residual, a = _residual((31, 38), (61, 69)), mix(0.0, 1.0, 120)
    a[61 * SR:69 * SR] = mix(0.8, 0.2, 120)[61 * SR:69 * SR]
    wind, voiced = S(30, 40, 9.0, "w"), S(60, 70, 3.0, "v")
    out = scoreboard.match_goals([voiced, wind], residual, None, 120, samples=a)
    assert out == [wind, S(60, 70, 3.0, "v; sustained roar 8s", "goal", 0.4)]
    assert scoreboard.match_goals([voiced, wind], residual, None, 120)[0].event == "goal"  # old rule without samples
def test_ac4_threshold_calls_and_board_paths(monkeypatch):
    param = inspect.signature(scoreboard.match_goals).parameters["samples"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY and param.default is None
    residual, a, calls = _residual((41, 49)), np.ones(5), []
    segs = [S(40, 50, 4.0, "r"), S(10, 20, 1.0, "s", "save", 0.6), S(70, 80, 2.0, "q")]
    residual[72:77] = 10.0  # 5 s run: never qualifies
    for value, event in ((0.5, "goal"), (0.4999, "other")):
        monkeypatch.setattr(scoreboard, "voice_share", lambda s, l, r, v=value: calls.append((s, l, r)) or v)
        out = scoreboard.match_goals(segs, residual, None, 120, samples=a)
        assert [s.event for s in out] == ["save", event, "other"]
    assert len(calls) == 2 and all(c[0] is a and c[1:] == (41, 49) for c in calls)
    monkeypatch.setattr(scoreboard, "voice_share", lambda *x: pytest.fail("voice_share on a board path"))
    for changes in ([45.0], [100.0], [45.0, 100.0]):
        assert scoreboard.match_goals(segs, residual, changes, 120, samples=a) == scoreboard.match_goals(segs, residual, changes, 120)
    assert scoreboard.match_goals(segs, residual, None, 120, samples=None) == scoreboard.match_goals(segs, residual, None, 120)
def test_ac5_tag_goals_passes_decoded_audio(monkeypatch):
    order, audio, resid, tagged = [], object(), np.zeros(10), [S(0, 5, 1.0, "x")]
    fakes = {"probe_duration": lambda v: order.append("probe") or 77.0, "extract_audio": lambda v: order.append("audio") or audio,
             "loudness_residual": lambda s: order.append(("resid", s is audio)) or resid,
             "board_changes": lambda v: order.append("board") or None, "match_goals": lambda *a, **k: order.append(("match", a, k)) or tagged,
             "shape_goals": lambda *a: order.append(("shape", a)) or ["done"]}
    for name, fake in fakes.items(): monkeypatch.setattr(scoreboard, name, fake)
    assert scoreboard.tag_goals("v.mp4", [S(0, 5, 1.0, "x")], 11, 29) == ["done"]
    assert order[:4] == ["probe", "audio", ("resid", True), "board"] and order.count("audio") == 1
    (_, args, kw), (_, shape_args) = order[4], order[5]
    assert kw.keys() == {"samples"} and kw["samples"] is audio and args[1:] == (resid, None, 77.0, 11, 29)
    assert shape_args[0] is tagged and shape_args[1] is resid and shape_args[2:] == (77.0, 11, 29)

@pytest.fixture(scope="module")
def phone(require_ffmpeg, tmp_path_factory):
    out = tmp_path_factory.mktemp("t059_phone")
    (build := _load(ROOT / "tests/fixtures/eval_phone/build.py", "t059_phone_build")).build_all(out)
    return out, build, _eval_line(out)
def test_ac6_ac7_phone_shares_gust_rejected_and_gates(phone):
    out, build, line = phone
    for name, case in build.CASES.items():
        audio = extract_audio(video := out / name / "video.mp4")
        for t0, d in case["goals"]:
            assert scoreboard.voice_share(audio, math.ceil(t0), math.floor(t0 + d)) >= 0.8, (name, t0)
        g0, gd = case["gust"]
        assert scoreboard.voice_share(audio, math.ceil(g0), math.floor(g0 + gd)) <= 0.2, name
        goals = [s for s in scoreboard.tag_goals(video, detect.find_highlights(video, top=None)) if s.event == "goal"]
        assert not [s for s in goals if s.start < g0 + gd and g0 < s.end], (name, goals)
        for label in json.loads((out / name / "labels.json").read_text()):
            if label["type"] == "goal":
                assert any(s.start < label["end"] and label["start"] < s.end for s in goals), (name, label)
    report = json.loads(line)
    assert report["per_event"]["goal"]["precision"] >= 0.8 and report["per_event"]["goal"]["recall"] >= 0.9, line
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    t058 = json.loads(readme.split("Kết quả sau T-058:\n\n```json\n", 1)[1].split("\n```", 1)[0])
    for key in ("f1", "precision", "recall", "precision_at_5", "goal_coverage"):
        assert report[key] >= t058[key], key
def test_ac8_broadcast_unchanged_by_voice_check(broadcast, monkeypatch):
    cases = sorted(p for p in broadcast.iterdir() if p.is_dir())
    seen = {c: scoreboard.tag_goals(c / "video.mp4", detect.find_highlights(c / "video.mp4", top=None)) for c in cases}
    monkeypatch.setattr(scoreboard, "voice_share", lambda *a: 0.0)
    for c in cases:
        assert scoreboard.tag_goals(c / "video.mp4", detect.find_highlights(c / "video.mp4", top=None)) == seen[c], c.name
    monkeypatch.undo()
    bc = [l for l in DECISIONS.read_text(encoding="utf-8").splitlines() if "T-059 (R-010): broadcast eval after T-059" in l]
    assert len(bc) == 1 and bc[0].endswith(": " + _eval_line(broadcast))

@pytest.fixture(scope="module")
def broadcast(require_ffmpeg, tmp_path_factory):
    out = tmp_path_factory.mktemp("t059_broadcast")
    _load(ROOT / "tests/fixtures/eval/build.py", "t059_broadcast_build").build_all(out)
    return out
def test_ac9_ac10_docs(phone):
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text[text.index(PHONE_H):text.index(PLAYER)]
    t058, rest = section.split("Kết quả sau T-058:\n\n```json\n", 1)[1].split("\n```", 1)
    para, block = rest.split("\nKết quả sau T-059:\n\n```json\n", 1)
    assert all(w in para for w in ("300–3000 Hz", "50%", "data/eval/")) and text.count("Kết quả sau T-059:") == 1
    assert block.split("\n```", 1)[0] == phone[2] and "Baseline đo trong T-055:" in section.split(t058)[0]
    lines = [l for l in DECISIONS.read_text(encoding="utf-8").splitlines() if "T-059 (R-010): phone eval after T-059" in l]
    assert len(lines) == 1 and lines[0].endswith(phone[2]) and "phone eval baseline" not in lines[0]
    sl = (ROOT / "docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md").read_text(encoding="utf-8").rstrip("\n").splitlines()
    (i,) = [k for k, l in enumerate(sl) if l.startswith("Updated by T-059:")]
    assert all(w in sl[i] for w in ("voice_share", "300-3000 Hz", "crowd frequency band"))
    assert sl[i + 1].startswith("Updated by T-057:") and [l[:18] for l in sl[-3:]] == [
        "Updated by T-057: ", "Updated by T-058: ", "Updated by T-055: "]
