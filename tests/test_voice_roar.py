"""T-059 developer tests: shared band-share module and the voiced roar-only goal rule."""

import ast
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from sportscut.events import audio_cues, scoreboard, spectrum
from sportscut.models import Segment

ROOT = Path(__file__).resolve().parents[1]


def test_spectrum_holds_band_share_and_audio_cues_reuses_it():
    assert spectrum.WINDOW == 1600 and spectrum.CHUNK == 600
    assert audio_cues.band_share is spectrum.band_share
    assert audio_cues.WINDOW == 1600 and audio_cues.CHUNK == 600
    assert "def band_share" not in (ROOT / "sportscut/events/audio_cues.py").read_text()
    tree = ast.parse((ROOT / "sportscut/events/spectrum.py").read_text())
    modules = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    modules += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    assert not any(m and m.startswith("sportscut.events") for m in modules)


def test_importing_scoreboard_does_not_load_audio_cues():
    code = "import sys, sportscut.events.scoreboard; assert 'sportscut.events.audio_cues' not in sys.modules"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0


SR = 16000


def _sine(hz, seconds=20, amp=0.1):
    t = np.arange(seconds * SR) / SR
    return (amp * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def test_voice_share_constants_and_signals():
    assert (scoreboard.VOICE_LOW, scoreboard.VOICE_HIGH, scoreboard.VOICE_SHARE) == (300.0, 3000.0, 0.5)
    noise = (np.random.default_rng(59).standard_normal(20 * SR) * 0.1).astype(np.float32)
    assert scoreboard.voice_share(_sine(1000), 5, 15) >= 0.99
    assert scoreboard.voice_share(_sine(100), 5, 15) <= 0.01
    assert 0.25 <= scoreboard.voice_share(noise, 5, 15) <= 0.45
    expected = spectrum.band_share(noise[5 * SR : 15 * SR], 300, 3000).mean()
    assert np.isclose(scoreboard.voice_share(noise, 5, 15), expected)
    assert scoreboard.voice_share(np.zeros(20 * SR, dtype=np.float32), 5, 15) == 0.0
    assert scoreboard.voice_share(_sine(1000), 15, 15) == 0.0
    assert scoreboard.voice_share(_sine(1000), 15, 5) == 0.0


def _roar_case():
    residual = np.zeros(60)
    residual[20:30] = 10.0
    return residual, Segment(18, 30, 5.0, "r")


def _audio(signal):
    audio = np.zeros(60 * SR, dtype=np.float32)
    audio[20 * SR : 30 * SR] = signal[: 10 * SR]
    return audio


def test_roar_only_goal_needs_voiced_audio():
    residual, seg = _roar_case()
    noise = (np.random.default_rng(7).standard_normal(10 * SR) * 0.1).astype(np.float32)
    voiced = scoreboard.match_goals([seg], residual, None, 60, samples=_audio(_sine(1000, 10)))
    assert voiced == [Segment(18, 30, 5.0, "r; sustained roar 10s", "goal", 0.4)]
    for signal in (_sine(100, 10), noise):
        assert scoreboard.match_goals([seg], residual, None, 60, samples=_audio(signal)) == [seg]


def test_voice_share_threshold_is_inclusive_and_called_once(monkeypatch):
    residual, seg = _roar_case()
    short = Segment(40, 50, 4.0, "s")
    residual[42:47] = 10.0  # 5 s run: never qualifies
    save = Segment(20, 30, 4.0, "v", "save", 0.6)
    audio = np.zeros(60 * SR, dtype=np.float32)
    for value, event in ((0.5, "goal"), (0.4999, "other")):
        calls = []
        monkeypatch.setattr(scoreboard, "voice_share", lambda *a: calls.append(a) or value)
        out = scoreboard.match_goals([seg, short, save], residual, None, 60, samples=audio)
        assert [s.event for s in out if s.reason.startswith("r")] == [event]
        assert len(calls) == 1 and calls[0][0] is audio and calls[0][1:] == (20, 30)


def test_board_paths_and_none_samples_keep_old_rule(monkeypatch):
    residual, seg = _roar_case()
    audio = np.zeros(60 * SR, dtype=np.float32)
    old_roar_only = scoreboard.match_goals([seg], residual, None, 60)
    monkeypatch.setattr(scoreboard, "voice_share", lambda *a: pytest.fail("called"))
    for changes, event in (([25.0], "goal"), ([150.0], "other")):  # matched, board-only
        out = scoreboard.match_goals([seg], residual, changes, 200, samples=audio)
        assert out == scoreboard.match_goals([seg], residual, changes, 200)
        assert out[0].event == event and len(out) == len(changes) + (event == "other")
    assert scoreboard.match_goals([seg], residual, None, 60, samples=None) == old_roar_only
    with pytest.raises(TypeError):
        scoreboard.match_goals([seg], residual, None, 60, 10, 30, audio)


def test_tag_goals_passes_its_decoded_audio_to_match_goals(monkeypatch):
    order, audio, residual, tagged, shaped = [], object(), object(), [Segment(1, 2, 1.0, "t")], []
    monkeypatch.setattr(scoreboard, "probe_duration", lambda v: order.append("probe") or 90.0)
    monkeypatch.setattr(scoreboard, "extract_audio", lambda v: order.append("audio") or audio)
    monkeypatch.setattr(scoreboard, "loudness_residual", lambda s: order.append(s) or residual)
    monkeypatch.setattr(scoreboard, "board_changes", lambda v: order.append("board") or None)
    seen = {}
    monkeypatch.setattr(scoreboard, "match_goals", lambda *a, **k: seen.update(a=a, k=k) or tagged)
    monkeypatch.setattr(scoreboard, "shape_goals", lambda *a: seen.update(shape=a) or shaped)
    assert scoreboard.tag_goals("v.mp4", [], 10, 30) is shaped
    assert order == ["probe", "audio", audio, "board"]
    assert seen["k"]["samples"] is audio and seen["a"][1] is residual
    assert seen["shape"] == (tagged, residual, 90.0, 10, 30) and seen["shape"][0] is tagged
