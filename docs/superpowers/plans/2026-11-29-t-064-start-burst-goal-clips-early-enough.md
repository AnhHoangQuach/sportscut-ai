# Plan T-064: Start burst-goal clips early enough to include the build-up (IMG_3314 goal_coverage 0.0 -> 1.0)

Design: `docs/superpowers/specs/2026-11-29-t-064-start-burst-goal-clips-early-enough-design.md`.

## Implementation plan

# T-064: Start burst-goal clips early enough to include the build-up (R-010)

## Context
- On the PO's real match IMG_3314 the only goal clip is 09:35–09:57. The team-made label is 09:31–09:47, and the ball goes in at G = 09:39 (579 s). So `goal_coverage` is 0.0. Source: the DECISIONS line 'IMG_3314 real eval after T-063' and the cut line 'R-010 real-footage cut after T-063 (IMG_3314)'.
- Root cause, from the T-062 diagnose numbers: the goal candidate peaks at 09:47 (587 s) with a 1 s run, so `_roar_bounds` returns left = 587. That onset is 8 s after the ball goes in. Players shout after the goal, while a crowd roars as it happens.
- `shape_goals` (sportscut/events/scoreboard.py:380) puts every reshaped goal at `place_window(left, L, duration, before)`. Here L = min(max(GOAL_BEFORE + GOAL_AFTER, min_len), max_len) and before = L * GOAL_BEFORE / (GOAL_BEFORE + GOAL_AFTER), which gives [onset - 12, onset + 10]. On IMG_3314 that is 575–597, so the 571 s label start is cut off.
- The T-063 burst rule (CONF_BURST = 0.3) only fires when the match has no sustained roar. It never fires on the synthetic broadcast or phone sets. So this change can only move the IMG_3314 goal clip and the T-063 synthetic players-only clip.

## Design
This is the only production change, in `sportscut/events/scoreboard.py`.

1. Add a constant directly after `GOAL_AFTER`:
```python
GOAL_BURST_BEFORE = 20.0  # T-064: on IMG_3314 the players shout 8 s after the ball goes in (onset 587 s vs goal 579 s), so a burst clip needs a longer build-up
```
The comment must contain the text `8 s` and `IMG_3314`.

2. Add a small private helper. It computes the window for one 'before' value and keeps the existing formula unchanged (DRY):
```python
def _goal_window(before: float, min_len: float, max_len: float) -> tuple[float, float]:
    """Return (length, before) of a goal window: before + GOAL_AFTER, clamped to [min_len, max_len], before/after ratio kept."""
    length = min(max(before + GOAL_AFTER, min_len), max_len)
    return length, length * before / (before + GOAL_AFTER)
```

3. In `shape_goals`:
   - Replace the two `length`/`before` lines with `roar_window = _goal_window(GOAL_BEFORE, min_len, max_len)` and `burst_window = _goal_window(GOAL_BURST_BEFORE, min_len, max_len)`.
   - Inside the existing `if right - left >= ROAR_SEC or burst:` branch, use `length, before = burst_window if burst else roar_window`, then `start, end = place_window(float(left), length, duration, before)` as before.
   - `burst` keeps its T-063 definition (`segment.event_confidence == CONF_BURST and right > left`).
   - Nothing else changes: the board-only skip (CONF_BOARD_ONLY), the reshape condition, the merging of overlapping goals, the dropping of covered non-goals, and the signature and defaults (min_len = 10, max_len = 30).

Resulting windows with the defaults:
- burst goal: [onset - 20, onset + 10], 30 s
- 0.4 or 0.9 roar goal with a run >= 6 s: [onset - 12, onset + 10], 22 s, unchanged
- 0.6 board-only goal and short-run 0.4 goal: not reshaped, unchanged

When max_len < 30 the burst window keeps the 2:1 before/after ratio. For example, max_len = 15 gives [onset - 10, onset + 5]. `place_window` keeps the window inside [0, duration].

Worked example on IMG_3314: onset 587, duration 2316.74. The window is [567, 597], which is 09:27–09:57. The label 09:31–09:47 (571–587) lies fully inside, so goal_coverage = 1.0.

## Files
- `sportscut/events/scoreboard.py`: the constant, `_goal_window` and the `shape_goals` window choice (about 10 lines).
- `tests/test_burst_goal.py` (the T-063 developer test file): new failing-first unit tests, plus an update to the pinned burst window in `test_shape_goals_widens_burst_goal`.
- `tests/test_t063_acceptance.py`: three pin updates, listed exactly in step 6. No other edits.
- `tests/test_t064_acceptance.py` (new, written by the Tester).
- `README.md`: the 'Từ T-063,' paragraph, a new 'Từ T-064,' paragraph and the 'Kết quả trên video thật của PO (IMG_3314):' line.
- `docs/superpowers/specs/2026-11-28-t-058-cut-each-goal-as-one-clip-design.md`: append one 'Updated by T-064:' line at the end.
- `docs/superpowers/specs/2026-11-29-t-063-t-063-retune-the-roar-only-design.md`: append one 'Updated by T-064:' line at the end.
- `docs/superpowers/DECISIONS.md`: the Developer appends 4 measurement lines (append-only).
- `docs/superpowers/INDEX.md`: append-only. The orchestrator writes the T-064 row.

Do not change: `sportscut/diagnose.py`, `tests/fixtures/**`, `sportscut/detect.py`, the constants `GOAL_BEFORE` and `GOAL_AFTER`, or anything under data/. Never commit data/, media or frames.

## Steps (TDD)
1. **Red.** Append these tests to `tests/test_burst_goal.py` and run `python -m pytest -q tests/test_burst_goal.py`. They must fail with AttributeError or a wrong window, not with an import error.
   - `test_burst_goal_window_starts_20s_before_onset`:
     - `r = np.zeros(2317); r[587] = 10.0`
     - `g = Segment(582, 594, 7.1, 'audio peak z=7.1; voiced burst +8.3 dB', 'goal', 0.3)`
     - assert `shape_goals([g], r, 2316.74) == [Segment(567.0, 597.0, 7.1, g.reason, 'goal', 0.3)]`
   - `test_sustained_roar_goal_window_unchanged`: for conf in (0.4, 0.9), with `r[580:588] = 10.0` and `Segment(582, 594, 5.0, 'r', 'goal', conf)`, the result is `(568.0, 590.0)`.
   - `test_goal_burst_before_constant`: `scoreboard.GOAL_BURST_BEFORE == 20.0` and `(GOAL_BEFORE, GOAL_AFTER) == (12.0, 10.0)`.
2. **Green.** Implement the Design in scoreboard.py and re-run the file. The new tests pass. The existing `test_shape_goals_widens_burst_goal` now fails.
3. Update `test_shape_goals_widens_burst_goal`: the expected Segment becomes `Segment(80.0, 110.0, 6.0, 'p; voiced burst +10.0 dB', 'goal', 0.3)` (onset 100 → [80, 110]).
4. Run `python -m pytest -q tests/test_goal_windows.py tests/test_t058_acceptance.py tests/test_scoreboard.py`. It must pass unchanged, which proves the roar and board windows did not move.
5. Measure. Use `MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`.
   - Run `python -m sportscut eval tests/fixtures/eval --json` and `python -m sportscut eval tests/fixtures/eval_phone --json`. Each must print JSON byte-identical to the JSON in the DECISIONS line 'broadcast eval after T-063' or 'phone eval after T-063'. If the fixture dirs need building first, use their `build.py` the way earlier tasks did.
   - Run `time python -m sportscut eval "$MAIN/data/eval" --json`.
   - Run `time python -m sportscut cut sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input --out /tmp/r010-t064`, from $MAIN, reading the job folder only. Read the goal segments from its output.
   - Gates:
     - (a) the synthetic outputs are byte-identical
     - (b) the real eval has goal precision == 1.0, goal recall == 1.0, goal_coverage == 1.0 and f1 >= 0.16
     - (c) the cut has exactly 1 goal at 09:27–09:57, and 90-min scaled = wall * 5400 / 2316.74 < 600
   - If a gate fails, record the JSON or line with 'STOP: <gate>' in the DECISIONS line, report it and do not retune.
6. Update the T-063 pins whose behaviour this spec replaces. These 3 edits are the only changes to that file:
   - (a) `test_ac6_shape_burst_and_unchanged_short_roar`: the expected Segment becomes `S(80.0, 110.0, 6.0, burst.reason, 'goal', 0.3)`.
   - (b) `test_ac11_readme_block`: in the assertion `CLIP.findall(after) == CLIP.findall(_cut_line())`, replace `_cut_line()` with the newest cut line: `[l for l in DECISIONS if 'R-010 real-footage cut after T-0' in l][-1]`. `_cut_line()` itself and `test_ac9_ac10_real_lines` stay unchanged.
   - (c) `test_ac12_spec_lines`: replace the `t058[-1]` assertion with `(t63,) = [l for l in t058 if l.startswith('Updated by T-063:')]` and keep the same `CONF_BURST` / `shape_goals` word checks on `t63`.
7. Docs.
   - README, inside the '### Kết quả đo video quay điện thoại (R-010)' section, after the T-059 JSON block:
     - (i) In the 'Từ T-063,' paragraph, delete only the sentence 'Clip chạy từ 12 s trước tiếng hô đến 10 s sau đó.' Keep the words '7,8 dB', 'p95', '300–3000 Hz' and 'tạm thời'.
     - (ii) Insert one paragraph directly after it: 'Từ T-064, clip của bàn thắng kiểu tiếng hô ngắn chạy từ 20 s trước tiếng hô đến 10 s sau đó (30 s), vì trên IMG_3314 cầu thủ hô khoảng 8 s sau khi bóng vào lưới. Bàn thắng có tiếng reo kéo dài vẫn giữ 12 s trước và 10 s sau.' It must contain no mm:ss–mm:ss range.
     - (iii) In the 'Kết quả trên video thật của PO (IMG_3314):' line, the clip becomes '09:27–09:57', the wall time and scaled time become the T-064 numbers in Vietnamese decimal format, and the metrics read 'goal precision 1,0, recall 1,0 và goal_coverage 1,0'. No other mm:ss–mm:ss range may appear (do not quote the label range). Keep the existing labels.csv instructions.
     - Add no 'Kết quả sau T-0…' heading and no 'Baseline đo trong T-055:' text.
   - At the end of the T-058 spec, append this line: 'Updated by T-064: shape_goals gives CONF_BURST goals the window [onset - GOAL_BURST_BEFORE (20 s), onset + GOAL_AFTER (10 s)], 30 s, via place_window; roar goals keep [onset - 12, onset + 10].'
   - At the end of the T-063 spec, append this line: 'Updated by T-064: the burst goal window is now [onset - GOAL_BURST_BEFORE (20 s), onset + 10] instead of the T-058 [onset - 12, onset + 10], because IMG_3314 players shout 8 s after the ball goes in.'
   - Append to DECISIONS (dated, prefix 'T-064 (R-010): ') these 4 lines:
     - 'broadcast eval after T-064: <json>'
     - 'phone eval after T-064: <json>'
     - 'IMG_3314 real eval after T-064 (eval wall <s> s, labels team-made, provisional): <json>'
     - 'R-010 real-footage cut after T-064 (IMG_3314): 1 goals [09:27–09:57 conf 0.3 '<reason>'], wall <s> s, 90-min scaled <s> s'
     - Clips are floor(start)–ceil(end) in mm:ss. These lines never quote earlier pinned markers, such as 'eval after T-063' or 'after T-059'.
8. Run `python -m pytest -q`. Quote the summary line.

## Interfaces
- `GOAL_BURST_BEFORE: float = 20.0` (module constant)
- `_goal_window(before: float, min_len: float, max_len: float) -> tuple[float, float]` (private)
- `shape_goals(segments, residual, duration, min_len=10, max_len=30) -> list[Segment]`: signature unchanged

## Assumptions
- 'Burst goal' means exactly the existing `burst` flag in `shape_goals`. A CONF_BURST goal with no run (right == left) is still not reshaped.
- The 8 s lag comes from one labelled goal (the labels are provisional). 20 s gives a 4 s margin over the label start (571 - 567) and still fits the 30 s default max_len.
- The longer clip can drop more 'other' candidates that it now covers. That is the existing T-058 behaviour, and it is gated by f1 >= 0.16 on IMG_3314.

## Verify
- `python -m pytest -q`
- `python -m sportscut eval tests/fixtures/eval --json`: byte-identical to 'broadcast eval after T-063'
- `python -m sportscut eval tests/fixtures/eval_phone --json`: byte-identical to 'phone eval after T-063'
- `python -m sportscut eval $MAIN/data/eval --json`: goal precision 1.0, goal recall 1.0, goal_coverage 1.0, f1 >= 0.16
- `python -m sportscut cut sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input --out /tmp/r010-t064`: 1 goal at 09:27–09:57, 90-min scaled < 600 s
- Scope: `git diff --stat` shows < 120 changed lines outside docs/superpowers and no change to sportscut/diagnose.py or tests/fixtures.

## Test plan

- Developer unit tests, in tests/test_burst_goal.py and written failing first: test_burst_goal_window_starts_20s_before_onset (AC2), test_sustained_roar_goal_window_unchanged (AC3, conf 0.4 and 0.9 → 568–590), test_goal_burst_before_constant (AC1 values). Also update test_shape_goals_widens_burst_goal so its expected start is 80.0.
- Developer pin updates in tests/test_t063_acceptance.py, exactly 3 edits: ac6 expected start 88.0 → 80.0; ac11 compares README clips with the newest 'R-010 real-footage cut after T-0' line; ac12 finds the 'Updated by T-063:' line in the T-058 spec by prefix instead of t058[-1]. The content checks are unchanged.
- Regression: tests/test_goal_windows.py, tests/test_t058_acceptance.py, tests/test_scoreboard.py and tests/test_t059_acceptance.py must pass without edits.
- Tester file tests/test_t064_acceptance.py (<= 70 lines), written from the ACs and not copied from the developer tests: test_ac1_constant_and_comment (uses inspect.getsource(scoreboard) to find the GOAL_BURST_BEFORE line); test_ac2_real_onset_window; test_ac3_roar_board_and_runless_unchanged; test_ac4_clamps_and_ratio (max_len=15, onset 5, onset 2310 with duration 2316.74); test_ac5_merge_and_drop_covered; test_ac6_synthetic_evals_byte_identical (require_ffmpeg; builds both fixture sets with their build.py into tmp_path, runs `python -m sportscut eval <dir> --json` and compares with the 'after T-063' and 'after T-064' DECISIONS lines); test_ac7_ac8_real_lines (parses the DECISIONS JSON and clip with the regex (\d\d):(\d\d)–(\d\d):(\d\d)); test_ac9_readme; test_ac10_spec_lines.
- The Tester confirms the tests can fail: temporarily set GOAL_BURST_BEFORE back to 12.0 (or use the old shape_goals) in a scratch copy and check that test_ac2 and test_ac4 fail, then revert. Report this in the review notes; it is never committed.
- Review evidence, not pytest: the real eval on $MAIN/data/eval and the real cut into /tmp/r010-t064, both logged in DECISIONS. The Tech Lead re-runs the cut and checks 09:27–09:57 and the scaled wall time < 600 s.

## Deviations

- The real cut was run from the T-064 worktree with the absolute job path (`python -m sportscut cut $MAIN/sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input --out /tmp/r010-t064`) instead of `cd $MAIN`. From $MAIN, `python -m sportscut` imports $MAIN/sportscut (the main-branch code without this change), so the cut would not measure T-064. The job folder was only read.
