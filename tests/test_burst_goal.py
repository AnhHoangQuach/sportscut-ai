"""T-063 developer tests: the short voiced 'burst' goal rule for no-crowd footage."""

import numpy as np
import pytest

from sportscut.events import scoreboard
from sportscut.events.scoreboard import match_goals, shape_goals
from sportscut.models import Segment

SR = 16000
S = Segment(95, 107, 6.0, "p")
BURST = Segment(95, 107, 6.0, "p; voiced burst +10.0 dB", "goal", 0.3)


def _tone(hz, n, a, b):
    samples = np.zeros(n * SR, dtype=np.float32)
    t = np.arange((b - a) * SR) / SR
    samples[a * SR : b * SR] = (0.1 * np.sin(2 * np.pi * hz * t)).astype(np.float32)
    return samples


def voiced(n, a, b):
    return _tone(1000, n, a, b)


def rumble(n, a, b):
    return _tone(100, n, a, b)


def _spike(value, base=0.0):
    residual = np.full(200, base)
    residual[100] = value
    return residual


def test_burst_goal_p95_relative():
    assert match_goals([S], _spike(10.0), None, 200, samples=voiced(200, 100, 101)) == [BURST]


def test_burst_needs_voice():
    assert match_goals([S], _spike(10.0), None, 200, samples=rumble(200, 100, 101)) == [S]


@pytest.mark.parametrize(
    "value,base,event",
    [(7.8, 0.0, "goal"), (7.79, 0.0, "other"), (11.7, 4.0, "other"), (11.9, 4.0, "goal")],
)
def test_burst_threshold_inclusive_and_relative(value, base, event):
    out = match_goals([S], _spike(value, base), None, 200, samples=voiced(200, 100, 101))
    assert [s.event for s in out] == [event]


def test_burst_off_when_match_has_a_roar():
    residual = _spike(10.0)
    residual[20:26] = 10.0
    samples = voiced(200, 20, 26) + voiced(200, 100, 101)
    out = match_goals([Segment(18, 30, 5.0, "r"), S], residual, None, 200, samples=samples)
    assert out == [Segment(18, 30, 5.0, "r; sustained roar 6s", "goal", 0.4), S]


def test_burst_off_without_samples_or_with_board(monkeypatch):
    monkeypatch.setattr(scoreboard, "voice_share", lambda *a: pytest.fail("called"))
    residual = _spike(10.0)
    assert match_goals([S], residual, None, 200) == [S]
    board_only = Segment(40.0, 70.0, 3.0, "scoreboard change at 100s", "goal", 0.6)
    out = match_goals([S], residual, [100.0], 200, samples=voiced(200, 100, 101))
    assert out == [board_only, S]


def test_burst_calls_voice_share_once_per_loud_candidate(monkeypatch):
    calls = []

    def fake(samples, left, right):
        calls.append((samples, left, right))
        return 0.9

    monkeypatch.setattr(scoreboard, "voice_share", fake)
    residual = _spike(10.0)
    residual[150] = 7.0
    q = Segment(145, 157, 4.0, "q")
    save = Segment(10, 20, 1.0, "s", "save", 0.6)
    segments = [S, q, save]
    samples = voiced(200, 100, 101)
    out = match_goals(segments, residual, None, 200, samples=samples)
    assert len(calls) == 1 and calls[0][0] is samples and calls[0][1:] == (100, 101)
    assert out == [save, BURST, q]
    assert segments == [S, q, save]


def test_shape_goals_widens_burst_goal():
    out = shape_goals([BURST], _spike(10.0), 200)
    assert out == [Segment(80.0, 110.0, 6.0, "p; voiced burst +10.0 dB", "goal", 0.3)]


def test_constants():
    assert scoreboard.BURST_DB == 7.8 and scoreboard.CONF_BURST == 0.3
    assert scoreboard.ROAR_DB == 6.0 and scoreboard.ROAR_SEC == 6
    assert scoreboard.VOICE_SHARE == 0.5


def test_burst_goal_window_starts_20s_before_onset():
    r = np.zeros(2317)
    r[587] = 10.0
    g = Segment(582, 594, 7.1, "audio peak z=7.1; voiced burst +8.3 dB", "goal", 0.3)
    assert shape_goals([g], r, 2316.74) == [Segment(567.0, 597.0, 7.1, g.reason, "goal", 0.3)]


@pytest.mark.parametrize("conf", [0.4, 0.9])
def test_sustained_roar_goal_window_unchanged(conf):
    r = np.zeros(2317)
    r[580:588] = 10.0
    (out,) = shape_goals([Segment(582, 594, 5.0, "r", "goal", conf)], r, 2316.74)
    assert (out.start, out.end) == (568.0, 590.0)


def test_goal_burst_before_constant():
    assert scoreboard.GOAL_BURST_BEFORE == 20.0
    assert (scoreboard.GOAL_BEFORE, scoreboard.GOAL_AFTER) == (12.0, 10.0)
