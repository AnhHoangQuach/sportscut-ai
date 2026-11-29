# Plan T-059: Accept a roar-only goal only when the sound is voices, not wind or mic handling

Design: `docs/superpowers/specs/2026-11-28-t-059-accept-a-roar-only-goal-only-design.md`.

## Implementation plan

# T-059: Accept a roar-only goal only when the sound is voices, not wind or mic handling

Request R-010. Restarted from main @ 65671d2. That base contains T-055 (fedde1c), T-056 (646523f), T-057 (2c25c8e, `plausible_board`) and T-058 (65671d2, `_roar_bounds` + `shape_goals`). The Tech Lead's dev_blocked decision applies: start from the latest main and do step 0 first.

## Context (read from main @ 65671d2)

- `sportscut/events/scoreboard.py::match_goals(segments, residual, changes, duration, min_len=10, max_len=30)` qualifies an 'other' segment when `roar(residual, start, end)` finds a run of at least `ROAR_SEC = 6` s at or above `ROAR_DB = 6` dB. When `changes is None` (no plausible board), every qualified segment becomes `event='goal'`, `event_confidence=CONF_ROAR_ONLY (0.4)`, reason `'<reason>; sustained roar <run>s'`. Loudness is the only test, so a 6 s+ wind gust or mic-handling noise becomes a goal (ranking priority 5). `shape_goals` (T-058) then gives it a [onset-12, onset+10] goal window.
- `_roar_bounds(residual, start, end) -> (peak, left, right)` already exists (T-058). The roar run is the seconds [left, right), with right exclusive. Reuse it unchanged.
- `tag_goals` today: `duration = probe_duration(video); residual = loudness_residual(extract_audio(video)); changes = board_changes(video); tagged = match_goals(...); return shape_goals(tagged, residual, duration, min_len, max_len)`. `extract_audio` has a one-entry cache (T-056).
- Phone set (`tests/fixtures/eval_phone/build.py`): ambient is 100-4000 Hz noise at RMS 0.02. A cheer is 300-3000 Hz noise at +12 dB (power about 14.85x ambient). The gust is 30-300 Hz noise at +12 dB: pitch_a (300, 8 s), pitch_b (150, 10 s). Expected 300-3000 Hz share: cheer ~0.98, gust ~0.04, white noise ~0.34. After T-058, each case has 2 cheer goals plus 1 gust goal (phone goal precision 0.6667, f1 0.8).
- `sportscut/events/audio_cues.py` defines `WINDOW = SAMPLE_RATE // 10` (1600), `CHUNK = 600` and `band_share(samples, low, high)`. **audio_cues imports scoreboard** (`tag_saves` calls `scoreboard.board_changes`), so scoreboard must not import audio_cues. `incidents.py` uses `audio_cues.band_share` and `audio_cues.WINDOW`, and the tests use `audio_cues.band_share`. No test monkeypatches `audio_cues.CHUNK`/`WINDOW`. `sportscut/__init__.py` and `sportscut/events/__init__.py` import nothing.
- Broadcast set: every case has a plausible board, so the roar-only branch never runs there and the broadcast eval cannot change.
- T-013's out-of-scope list has 'Restricting the roar to the crowd frequency band (e.g. to tell booing from cheering in fallback mode)'. This task reverses that note for the roar-only path. It does not add booing vs cheering.

## Design

### 1. New `sportscut/events/spectrum.py`
```python
"""Hann-window band-share maths shared by scoreboard and audio_cues."""
from __future__ import annotations
import numpy as np
from sportscut.media import SAMPLE_RATE

WINDOW = SAMPLE_RATE // 10
CHUNK = 600

def band_share(samples: np.ndarray, low: float, high: float) -> np.ndarray:
    # body and docstring moved verbatim from audio_cues.band_share
```
It imports only numpy and sportscut.media, and no `sportscut.events` module.

### 2. `sportscut/events/audio_cues.py`
Delete the `WINDOW`, `CHUNK` and `def band_share` definitions. Add `from sportscut.events.spectrum import CHUNK, WINDOW, band_share`. `_band_power`, `find_whistles`, `stoppage_after` and everything else stay byte-identical, and they now use the imported names. Do not edit incidents.py.

### 3. `sportscut/events/scoreboard.py`
```python
from sportscut.events.spectrum import band_share
from sportscut.media import SAMPLE_RATE, extract_audio, probe_duration, sample_top_band

VOICE_LOW, VOICE_HIGH = 300.0, 3000.0
VOICE_SHARE = 0.5  # synthetic-set tuning only; retune with data/eval labels

def voice_share(samples: np.ndarray, left: int, right: int) -> float:
    """Mean 300-3000 Hz Hann band share over seconds [left, right)."""
    if left >= right:
        return 0.0
    shares = band_share(samples[left * SAMPLE_RATE : right * SAMPLE_RATE], VOICE_LOW, VOICE_HIGH)
    return float(shares.mean()) if shares.size else 0.0
```
`match_goals(segments, residual, changes, duration, min_len=10, max_len=30, *, samples: np.ndarray | None = None)`. Only the `changes is None` branch changes:
```python
if changes is None:
    for index, (_peak, run) in qualified.items():
        segment = segments[index]
        if samples is not None:
            _p, left, right = _roar_bounds(residual, segment.start, segment.end)
            if voice_share(samples, left, right) < VOICE_SHARE:
                continue  # stays the input segment ('other', same reason)
        result[index] = replace(segment, event='goal', event_confidence=CONF_ROAR_ONLY,
                                reason=f'{segment.reason}; sustained roar {run}s')
    return sorted(...)
```
`voice_share` is looked up through the module global (tests monkeypatch it). It is called at most once per qualified segment and never when `changes` is a list. The threshold is inclusive, so 0.5 passes. `samples=None` keeps the pre-T-059 rule.

`tag_goals` (same signature, same call order probe_duration -> extract_audio -> board_changes):
```python
duration = probe_duration(video)
samples = extract_audio(video)
residual = loudness_residual(samples)
changes = board_changes(video)
tagged = match_goals(list(segments), residual, changes, duration, min_len, max_len, samples=samples)
return shape_goals(tagged, residual, duration, min_len, max_len)
```
No other production module changes.

## Files to touch
- `sportscut/events/spectrum.py` (new)
- `sportscut/events/audio_cues.py` (3 definitions out, 1 import in)
- `sportscut/events/scoreboard.py` (import, constants, `voice_share`, `match_goals` keyword, `tag_goals`)
- `tests/test_voice_roar.py` (new, Developer)
- `tests/test_t059_acceptance.py` (new, Tester)
- Existing tests, only the allowed edits E1-E5 below: `tests/test_t055_acceptance.py`, `tests/test_t057_acceptance.py`, `tests/test_t058_acceptance.py`, `tests/test_goal_windows.py`, `tests/test_t015_acceptance.py`
- `README.md`, `docs/superpowers/DECISIONS.md`, `docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md`

## Allowed edits to existing tests (they follow the intended change and do not weaken anything)
- **E1** `tests/test_t055_acceptance.py` (line ~137): the live phone line is compared with the `'Kết quả sau T-059:'` block instead of `'Kết quả sau T-058:'`. Nothing else changes.
- **E2** `tests/test_t058_acceptance.py::test_ac10_readme_and_decisions_hold_live_eval_lines`: the T-058 block is no longer the live line. Replace `tail.split(...)[0] == line` and `phone_lines[0].endswith(line)` with `block = tail.split('\n```', 1)[0]` and `phone_lines[0].endswith(block)`. Replace `'Kết quả sau T-0' not in tail` with `tail.count('Kết quả sau T-0') == 1 and 'Kết quả sau T-059:' in tail`. The broadcast DECISIONS check and the T-013 spec-order checks stay as they are.
- **E3** Phone `precision_at_5` pins (`test_t057_acceptance.py` line ~118 tuple and `test_t058_acceptance.py::test_ac9` loop): if the live phone `precision_at_5` differs from 0.8, change only that expected number, and only to a live value >= 0.8. f1/precision/recall pins stay (0.7692/0.625/1.0). If any of them changes, stop and report.
- **E4** `tests/test_t058_acceptance.py` line ~86 and `tests/test_goal_windows.py` line ~110: the fake `match_goals` `lambda *a: tagged` / `lambda *args: tagged` gains `**k`/`**kwargs` (the T-055 stub rule).
- **E5** `tests/test_t015_acceptance.py` FORBIDDEN set (test_ac16): remove only `'sportscut/events/audio_cues.py'`. This check runs on every branch against `git merge-base main HEAD`, and a per-task scope rule cannot freeze a file for later tasks (T-013 rule, same move as T-044's media.py drop).
If any other existing test fails, stop and report to the Tech Lead. Do not edit it.

## Docs
- README.md, section `### Kết quả đo video quay điện thoại (R-010)`: after the `Kết quả sau T-058:` json block and before `## Theo dõi cầu thủ: xuất video tổng hợp (player)`, add a blank line and then: `Từ T-059, khi không có bảng tỷ số đáng tin, một tiếng ồn kéo dài ≥ 6 giây chỉ được tính là bàn thắng nếu trung bình ít nhất 50% năng lượng trong suốt tiếng reo nằm trong dải 300–3000 Hz (giọng người); tiếng gió và tiếng cọ micro (tần số thấp hoặc dải rộng) giữ nhãn 'other'. Ngưỡng này mới chỉ chỉnh trên bộ dữ liệu tổng hợp và phải chỉnh lại khi có nhãn thật trong data/eval/.` Then a blank line, a line exactly `Kết quả sau T-059:`, a blank line, and a ```json block holding the live one-line phone eval output. Earlier README text stays unchanged.
- DECISIONS.md (append only): one line `- 2026-11-29 T-059 (R-010): phone eval after T-059 (tests/fixtures/eval_phone): <live phone JSON>` and one line `- 2026-11-29 T-059 (R-010): broadcast eval after T-059 (identical to the base): <live broadcast JSON>`. Each line ends with its JSON. Neither contains `phone eval baseline`.
- T-013 design spec: insert one line **directly before the existing `Updated by T-057:` line**, so the last three lines stay T-057, T-058, T-055 (pinned by test_t057/test_t058/test_t055, which need no edit): `Updated by T-059: with no trusted board (changes is None) a sustained-roar candidate becomes a goal only if scoreboard.voice_share(samples, left, right) >= 0.5, the mean 300-3000 Hz Hann band share (sportscut/events/spectrum.band_share) over the seconds of its roar run; otherwise it stays 'other'. tag_goals passes its decoded audio as match_goals(..., samples=samples); samples=None keeps the old rule. This reverses the out-of-scope note 'Restricting the roar to the crowd frequency band' for the roar-only path. Board-matched and board-only goals are unchanged.`

## Ordered steps (TDD)
0. **Base check and diagnosis, no code yet.** (a) `git merge-base --is-ancestor 65671d2 HEAD && grep -n plausible_board sportscut/events/scoreboard.py`. Both must succeed, otherwise stop and report. (b) `grep -n '_roar_bounds\|shape_goals' sportscut/events/scoreboard.py` must print both names (T-058 is on main; if they are missing, stop and report). (c) Record the base JSONs: `python tests/fixtures/eval/build.py && python -m sportscut eval tests/fixtures/eval --json > /tmp/t059-broadcast-before.json` and `python tests/fixtures/eval_phone/build.py && python -m sportscut eval tests/fixtures/eval_phone --json > /tmp/t059-phone-before.json`. With a throwaway script outside the repo, print `audio_cues.band_share(extract_audio(video)[a*16000:b*16000], 300, 3000).mean()` with a = ceil(t0) and b = floor(t0+d), for each cheer and gust of both cases. If any cheer is < 0.8 or any gust is > 0.2, stop and report. Do not tune thresholds or edit fixtures.
1. Write the spectrum tests (unit 1). They fail with ModuleNotFoundError. Create spectrum.py, move the code and add the audio_cues import. Run `python -m pytest -q tests/test_audio_cues.py tests/test_t014_acceptance.py tests/test_incidents.py tests/test_t015_acceptance.py tests/test_voice_roar.py` (with E5 applied).
2. Write the voice_share tests (unit 2). They fail with AttributeError. Add the constants and `voice_share`.
3. Write the match_goals tests (units 3-5). They fail with a TypeError on `samples=`. Change `match_goals`.
4. Write the tag_goals spy test (unit 6). It fails because no samples kwarg is passed. Change `tag_goals` and apply E4.
5. Re-run both evals. `diff /tmp/t059-broadcast-before.json <(python -m sportscut eval tests/fixtures/eval --json)` must print nothing. The phone JSON must meet AC7. If a gate fails, stop and report with both JSONs.
6. Add the README paragraph and block, the 2 DECISIONS lines and the T-013 spec line. Apply E1-E3. Run `python -m pytest -q` and quote the summary line.

## Commands that prove it
```bash
python -m pytest -q
python tests/fixtures/eval/build.py && python -m sportscut eval tests/fixtures/eval --json   # byte-identical to base
python tests/fixtures/eval_phone/build.py && python -m sportscut eval tests/fixtures/eval_phone --json
# phone: per_event.goal.precision >= 0.8 (expected 1.0), per_event.goal.recall >= 0.9 (expected 1.0),
# f1/precision/recall/precision_at_5/goal_coverage >= the 'Kết quả sau T-058:' block
PATH=/nonexistent python -m pytest -q   # no new failures vs base
python -c "import sys, sportscut.events.scoreboard; assert 'sportscut.events.audio_cues' not in sys.modules"
```
The PR quotes the step-0 band shares, both base JSONs and both final JSONs. Review evidence, not a test: the Tech Lead re-runs `python -m sportscut cut` on the PO's local job input into /tmp/r010-t059 and logs in DECISIONS.md the goal-clip count, the reasons and the wall time, compared with the previous R-010 run. No media is committed.

## Assumptions
- Crowd cheering and shouting put most of their energy in 300-3000 Hz. Wind and mic handling are low-frequency or broadband (white noise ~0.34), so they fall below 0.5. The threshold is tuned on the synthetic set only and must be retuned when the PO adds data/eval labels.
- 'At least 50% of its power over the roar run' is measured as the mean of the per-0.1 s Hann band shares over the whole seconds [left, right) of the run that qualified the segment. Each window counts equally.
- Only the roar-only path is gated. A board-confirmed goal already has independent evidence.
- A rejected gust stays an unlabeled 'other' prediction, so phone per_event.other.precision may go down (about 0.6 -> 0.5). This is expected and is not a gate. The prediction count, f1, precision and recall should stay the same.
- A rejected segment is returned unchanged, with no new reason text.

## Budget
Under 300 changed lines outside docs/superpowers. Developer tests <= 120 lines, Tester tests <= 150 lines. Scope is checked with git in review, with no new git-diff pytest (T-052 rule). Do not touch incidents.py, detect.py, pipeline.py, evaluate.py, media.py, ranking.py, tests/conftest.py, the eval builders, committed labels.json or agent-office/.

## Test plan

- Developer tests/test_voice_roar.py unit 1 (AC1): spectrum constants; `audio_cues.band_share is spectrum.band_share`; spectrum.py AST has no sportscut.events import; subprocess fresh-interpreter check that importing scoreboard does not load audio_cues
- unit 2 (AC2): voice_share on synthetic 16 kHz arrays: 1000 Hz sine >= 0.99, 100 Hz <= 0.01, seeded white noise in [0.25, 0.45], zeros 0.0, left >= right 0.0, np.isclose to the band_share mean
- unit 3 (AC3): match_goals roar-only with samples: 1000 Hz -> goal 0.4 with reason 'r; sustained roar 10s'; 100 Hz and white noise -> the input segment unchanged
- unit 4 (AC4): monkeypatched voice_share boundary (0.5 -> goal, 0.4999 -> other); spy args (same samples object, 20, 30) and exactly one call per qualified segment; no call for a 5 s run or a 'save' segment
- unit 5 (AC4): voice_share patched to pytest.fail; changes=[25.0] and the board-only case give outputs equal with and without samples; samples=None output equals a call without the keyword; passing samples positionally raises TypeError
- unit 6 (AC5): tag_goals spy with monkeypatched probe_duration/extract_audio/loudness_residual/board_changes/match_goals/shape_goals: call order, extract_audio called once, samples kwarg `is` the extract_audio object, shape_goals receives the match_goals result
- Tester tests/test_t059_acceptance.py, written from the ACs with its own signals: a 500-2500 Hz noise mix plus a 50 Hz rumble at chosen power ratios, so the share falls on a known side of 0.5; a 2-segment no-board case where only the voiced one becomes a goal; a run at non-default seconds to check the [left, right) slicing
- Tester mutation checks: no band (share 1.0), a 30-300 Hz band, or the check applied on the board-matched path are each caught by the AC3/AC4/AC6/AC8 oracles
- Tester integration (require_ffmpeg, build_all into tmp): AC6 cheer/gust shares; AC7 no goal overlapping the gust, every goal label overlapped, `python -m sportscut eval <tmp> --json` as a subprocess meeting the goal precision/recall gates and >= the T-058 README block
- Tester integration (require_ffmpeg): AC8 broadcast tag_goals unchanged with voice_share patched to 0.0; the live broadcast eval line equals the DECISIONS 'broadcast eval after T-059' suffix
- Tester docs checks: AC9 README paragraph/block order and the DECISIONS phone line; AC10 T-013 spec line placement and the last-three-lines order
- Full run: `python -m pytest -q` and `PATH=/nonexistent python -m pytest -q` summary lines, and the before/after eval JSONs quoted in the PR
