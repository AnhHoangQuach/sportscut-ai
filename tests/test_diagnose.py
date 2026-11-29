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
RNG = np.random.default_rng(61)
SAMPLES = RNG.normal(0, 0.1, 60 * media.SAMPLE_RATE).astype(np.float32)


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
