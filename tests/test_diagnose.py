"""T-061: sportscut diagnose (goal-rule features of every audio candidate)."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
from sportscut import detect, diagnose, media, pipeline
from sportscut.cli import main
from sportscut.events import audio_cues, incidents, scoreboard

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = np.random.default_rng(61).normal(0, 0.1, 60 * media.SAMPLE_RATE).astype(np.float32)


def test_mmss():
    assert (diagnose.mmss(0), diagnose.mmss(2316.7), diagnose.mmss(6000)) == ("00:00", "38:36", "100:00")


def test_features_run_and_no_run():
    residual = np.zeros(60)
    residual[20:23] = 8.0
    feat = diagnose.features(residual, SAMPLES, 15.0, 27.0)
    assert (feat["peak_t"], feat["roar_run_s"], feat["max_residual_db"]) == (20.5, 3, 8.0)
    assert (feat["left"], feat["right"]) == (20, 23)
    assert feat["voice_share"] == scoreboard.voice_share(SAMPLES, 20, 23) > 0
    quiet = diagnose.features(np.full(60, 2.0), SAMPLES, 15.0, 27.0)
    assert (quiet["roar_run_s"], quiet["voice_share"], quiet["max_residual_db"]) == (0, 0.0, 2.0)


def _feat(db=8.0, run=7, voice=0.9):
    return {"max_residual_db": db, "roar_run_s": run, "voice_share": voice}


@pytest.mark.parametrize("feat, board, event, want", [
    (_feat(db=1.0), "none", "goal", None),
    (_feat(db=None), "none", "other", "no_peak>=ROAR_DB"),
    (_feat(db=5.9, run=0), "none", "other", "no_peak>=ROAR_DB"),
    (_feat(run=3), "plausible", "other", "roar_run<ROAR_SEC"),
    (_feat(), "plausible", "other", "no_board_change"),
    (_feat(), "plausible", "controversy", "event:controversy"),
    (_feat(voice=0.2), "none", "other", "voice_share<VOICE_SHARE"),
    (_feat(voice=0.2), "implausible", "save", "voice_share<VOICE_SHARE"),
    (_feat(), "none", "save", "event:save"),
])
def test_goal_reject_order(feat, board, event, want):
    assert diagnose.goal_reject(feat, board, event) == want


def test_goal_reject_reads_live_thresholds(monkeypatch):
    assert diagnose.goal_reject(_feat(run=3), "none", "other") == "roar_run<ROAR_SEC"
    monkeypatch.setattr(scoreboard, "ROAR_SEC", 2)
    assert diagnose.goal_reject(_feat(run=3, voice=0.1), "none", "other") == "voice_share<VOICE_SHARE"
    monkeypatch.setattr(scoreboard, "ROAR_DB", 9.0)
    assert diagnose.goal_reject(_feat(run=3), "none", "other") == "no_peak>=ROAR_DB"


@pytest.mark.parametrize("box, plausible, want", [
    (None, True, "none"), ((1, 2, 3, 4), False, "implausible"), ((1, 2, 3, 4), True, "plausible"),
])
def test_board_status(monkeypatch, box, plausible, want):
    seen = []
    monkeypatch.setattr(scoreboard, "find_box", lambda frames: box)
    monkeypatch.setattr(scoreboard, "score_changes", lambda frames, b: seen.append(b) or [5.0])
    monkeypatch.setattr(scoreboard, "plausible_board", lambda f, b, c: seen.append(c) or plausible)
    assert diagnose.board_status(np.zeros((3, 30, 160), np.uint8)) == want
    assert seen == ([] if box is None else [box, [5.0]])


@pytest.fixture(scope="module")
def phone(require_ffmpeg, tmp_path_factory):
    spec = importlib.util.spec_from_file_location("t061_phone_build", ROOT / "tests/fixtures/eval_phone/build.py")
    spec.loader.exec_module(build := importlib.util.module_from_spec(spec))
    videos = build.build_all(tmp_path_factory.mktemp("t061_phone"))
    return build, str(videos[0])


@pytest.fixture(scope="module")
def report(phone, tmp_path_factory):
    out = tmp_path_factory.mktemp("t061_frames") / "f"  # not yet created: diagnose must create it
    return diagnose.diagnose(phone[1], frames_dir=out) | {"_dir": out}


def test_tag_events_equals_evaluate_chain(phone):
    raw = detect.find_highlights(phone[1], top=None)
    chain = audio_cues.tag_saves(phone[1], incidents.tag_incidents(phone[1], scoreboard.tag_goals(phone[1], raw)))
    assert pipeline.tag_events(phone[1], raw) == chain


def test_diagnose_pitch_a(phone, report):
    build, video = phone
    cands, raw = report["candidates"], detect.find_highlights(video, top=None)
    assert [(c["start"], c["end"]) for c in cands] == sorted((round(s.start, 2), round(s.end, 2)) for s in raw)
    case, goals = build.CASES["pitch_a"], [g for g in build.case_labels("pitch_a") if g["type"] == "goal"]
    for c in cands:
        if any(c["start"] < g["end"] and g["start"] < c["end"] for g in goals):
            assert (c["event"], c["confidence"], c["goal_reject"]) == ("goal", 0.4, None)
    g0, glen = case["gust"]
    assert [c["goal_reject"] for c in cands if g0 <= c["peak_t"] < g0 + glen] == ["voice_share<VOICE_SHARE"]
    chance = [c for c in cands if any(t0 <= c["peak_t"] < t0 + d for t0, d in case["chances"])]
    assert chance and all(c["goal_reject"] == "roar_run<ROAR_SEC" for c in chance)
    assert report["board"] == "implausible" and report["thresholds"]["ROAR_SEC"] == scoreboard.ROAR_SEC


def test_frames_three_per_candidate(report):
    names = [n for c in report["candidates"] for n in c["frames"]]
    for c in report["candidates"]:
        stem = diagnose.mmss(c["peak_t"]).replace(":", "")
        assert c["frames"] == [f"{stem}_-5.jpg", f"{stem}_+0.jpg", f"{stem}_+30.jpg"]
    assert sorted(p.name for p in report["_dir"].iterdir()) == sorted(set(names))
    assert {media.probe_size(report["_dir"] / n)[0] for n in names} == {480}


def test_cli_json_and_error(phone, capsys, tmp_path):
    assert main(["diagnose", phone[1], "--json"]) == 0
    lines = capsys.readouterr().out.splitlines()
    keys = {"video", "duration_s", "duration", "board", "residual_db_median", "residual_db_p95", "thresholds"}
    assert len(lines) == 1 and keys | {"candidates"} <= set(json.loads(lines[0]))
    assert main(["diagnose", str(tmp_path / "missing.mp4")]) == 1
    assert capsys.readouterr().err.startswith("sportscut diagnose: error:")
