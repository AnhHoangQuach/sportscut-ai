# Plan T-063: T-063: Retune the roar-only goal rule against the real IMG_3314 labels

Design: `docs/superpowers/specs/2026-11-29-t-063-t-063-retune-the-roar-only-design.md`.

## Implementation plan

# T-063: Retune the roar-only goal rule against the real IMG_3314 labels

Request R-010. Builds on T-013 (goal rule), T-058 (goal window), T-059 (voice check), T-060 (real-footage check and the README pin rule), T-061 (diagnose) and T-062 (team-made labels and baseline).

## Context: what the T-062 data shows

The T-062 diagnose run on IMG_3314 (38:36, players and bench only, no crowd, no scoreboard, fixed phone camera) found 46 audio candidates. All of them are 'other'. The one labelled goal (G = 09:39, label 09:31-09:47) is the candidate with peak 09:47 (span 579.5-591.5). Its values:

| feature | goal | other 45 (min / median / max) |
|---|---|---|
| roar_run_s | 1 | 0 / 1 / 3 |
| max_residual_db | 13.14 | 5.74 / 7.47 / 12.2 |
| peak_z | 7.05 | 3.08 / 4.01 / 6.55 |
| voice_share | 0.856 | 0.0 / 0.62 / 0.883 |

The match residual has median -0.02 dB and p95 4.87 dB.

What this means:
- **roar_run_s does not separate the goal.** No candidate in the whole match reaches ROAR_SEC = 6 s; the longest run is 3 s. Shortening ROAR_SEC would tag the 3 s non-goals before the 1 s goal.
- **voice_share does not separate it either.** The goal has 0.856 and one non-goal has 0.883. VOICE_SHARE stays 0.5: it still keeps wind and handling noise out.
- **The cue that separates it is peak loudness relative to the match's own residual p95.** The goal is 13.14 - 4.87 = **+8.27 dB** over p95. The loudest non-goal is 12.2 - 4.87 = **+7.33 dB**. The midpoint is **BURST_DB = 7.8 dB**, which leaves a 0.47 dB margin on each side. peak_z is the same signal divided by the match MAD scale (13.14 / 7.05 = 12.2 / 6.55 = 1.864), so it adds nothing. The dB-over-p95 form is used because it is in dB like ROAR_DB, and diagnose already prints residual_db_p95.

Why not apply that cue everywhere: in the synthetic phone set (tests/fixtures/eval_phone), the 'chance' moments are voiced 2-3 s cheers at +12 dB over steady ambient noise. They would clear p95 + 7.8 and become false goals, so phone goal precision would drop from 1.0 to 0.4. That set models crowd footage: goals are 7-8 s roars, and the real footage does not contradict that for crowd video. What the real footage shows is a second kind of footage, with no crowd and no sustained roar anywhere in the match. So the new short-shout ('burst') rule runs **only when no candidate in the match has a sustained roar (run >= ROAR_SEC)**. IMG_3314 meets that condition (max run 3 s). Each synthetic phone case does not (its goals and gust have runs of 7-10 s). The synthetic broadcast set never reaches this branch because it has a board (changes is a list). **tests/fixtures/eval_phone is not changed**: the real footage does not prove the crowd model wrong, it adds a no-crowd case beside it.

## Design (sportscut/events/scoreboard.py only)

New constants, placed next to CONF_ROAR_ONLY / VOICE_SHARE:

```python
BURST_DB = 7.8  # T-063: IMG_3314 goal +8.27 dB over the match residual p95, best non-goal +7.33 dB
CONF_BURST = 0.3  # short voiced shout, no crowd roar in the match: weaker evidence than a roar (0.4)
```

ROAR_DB (6.0), ROAR_SEC (6), VOICE_LOW/HIGH (300/3000), VOICE_SHARE (0.5), GOAL_BEFORE (12), GOAL_AFTER (10) and every other constant stay unchanged. Change the comment on VOICE_SHARE to `# T-063: real IMG_3314 voices 0.0-0.883 do not separate the goal; kept for wind/handling`.

New private helper:

```python
def _burst_goals(segments: list[Segment], residual: np.ndarray, samples: np.ndarray) -> list[Segment]:
    """No sustained roar in the match: a short voiced shout far above the match's own p95 is a goal."""
```

Behaviour:
1. `result = list(segments)`. If `residual.size == 0`, return the result sorted by (start, end).
2. `floor = float(np.percentile(residual, 95))`. This is computed once per call, over the whole residual passed in, and is the same number diagnose prints as residual_db_p95.
3. Look only at segments whose event is 'other':
   - Get `peak, left, right = _roar_bounds(residual, segment.start, segment.end)`.
   - If `right == left`, skip it (the peak is below ROAR_DB, or there is no second).
   - `level = float(residual[int(peak)])` (peak is second + 0.5) and `margin = level - floor`.
   - If `margin < BURST_DB`, skip it, without calling voice_share.
   - If `voice_share(samples, left, right) < VOICE_SHARE`, skip it. This goes through the module-global voice_share, so a test can monkeypatch it.
   - Otherwise set `result[index] = replace(segment, event='goal', event_confidence=CONF_BURST, reason=f"{segment.reason}; voiced burst +{margin:.1f} dB")`. start, end and score are unchanged.
4. Return the result sorted by (start, end). Nothing is added and nothing is removed.

Change in `match_goals`, at the top of the `if changes is None:` branch, before the existing loop:

```python
    if changes is None:
        if not qualified and samples is not None:
            return _burst_goals(segments, residual, samples)
        ...existing sustained-roar loop, unchanged...
```

`qualified` is the existing dict of 'other' segments with run >= ROAR_SEC. When it is empty, the old loop would tag nothing anyway, so this branch only adds burst goals. The rule never runs when samples is None, when a board is trusted (changes is a list), or when any candidate has a sustained roar. The signature of match_goals does not change.

Change in `shape_goals`: the reshape condition

```python
            if right - left >= ROAR_SEC:
```

becomes

```python
            if right - left >= ROAR_SEC or (segment.event_confidence == CONF_BURST and right > left):
```

A burst goal therefore gets the T-058 build-up-to-celebration window `place_window(left, L, duration, before)`: 12 s before the shout onset to 10 s after, with the existing clamp and ratio. On IMG_3314 that is 575-597 s, '09:35–09:57'. It contains the shot (576-578 s), the ball in (579 s) and the celebration. The plain candidate window 579.5-591.5 would start after the ball went in. A 0.4 roar-only goal with a short run is still not reshaped (tests/test_goal_windows.py::test_not_reshaped stays green). Board-only goals (0.6) are unchanged.

The synthetic evals are unchanged by construction:
- Every broadcast case has `changes` as a list, so it never reaches the changes-is-None branch.
- Every phone case has a qualified run, so `_burst_goals` is not called.
- In the conftest burst_video, the bursts are white noise, whose voice share is about 0.34 (< 0.5), so T-013 AC10 still holds.
- Every existing match_goals test that passes samples also has a qualified 6 s+ run.

## Files to touch

- `sportscut/events/scoreboard.py`: two constants, `_burst_goals`, one early return in match_goals, one condition in shape_goals, and the VOICE_SHARE comment. About 30 lines.
- `tests/test_burst_goal.py` (new, Developer unit tests, <= 100 lines).
- `tests/test_t063_acceptance.py` (new, Tester acceptance tests, <= 130 lines).
- `README.md`: a T-063 paragraph plus the block 'Kết quả trên video thật của PO (IMG_3314):' (<= 15 lines).
- `docs/superpowers/DECISIONS.md`: append-only result lines.
- `docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md`: one 'Updated by T-063:' line.
- `docs/superpowers/specs/2026-11-28-t-058-cut-each-goal-as-one-clip-design.md`: one 'Updated by T-063:' line at the end.

Do not touch these files:
- sportscut/diagnose.py: test_t061 pins its thresholds dict to exactly ROAR_DB/ROAR_SEC/VOICE_SHARE.
- tests/fixtures/**.
- evaluate.py, detect.py, pipeline.py, the API or the web layer.
- Any existing test.

## Steps (TDD, in order)

1. **Failing unit tests first.** Create tests/test_burst_goal.py (pure numpy, no ffmpeg; SR = 16000). Use a helper `voiced(n, a, b)` that returns n s of float32 zeros with a 1000 Hz sine (amp 0.1) over seconds [a, b), and `rumble(n, a, b)` that does the same with a 100 Hz sine. Tests:
   - test_burst_goal_p95_relative: residual = zeros(200), residual[100] = 10.0, S = Segment(95, 107, 6.0, 'p'). `match_goals([S], r, None, 200, samples=voiced(200, 100, 101))` must equal `[Segment(95, 107, 6.0, 'p; voiced burst +10.0 dB', 'goal', 0.3)]`.
   - test_burst_needs_voice: the same call with `rumble(200, 100, 101)` returns [S] unchanged.
   - test_burst_threshold_inclusive_and_relative: (a) zeros(200) with residual[100] = 7.8 gives a goal, and 7.79 gives other. (b) Fill residual with 4.0 everywhere (np.full(200, 4.0)), so p95 is 4.0. residual[100] = 11.7 (+7.7) gives other and 11.9 (+7.9) gives goal. This proves the bar is relative to p95, not absolute.
   - test_burst_off_when_match_has_a_roar: residual[100] = 10.0 plus residual[20:26] = 10.0, with segments [Segment(18, 30, 5.0, 'r'), S] and voiced audio over both. 'r' becomes the existing 'sustained roar 6s' goal (0.4), and S stays 'other'.
   - test_burst_off_without_samples_or_with_board: with voice_share monkeypatched to pytest.fail, `match_goals([S], r, None, 200)` and `match_goals([S], r, [100.0], 200, samples=a)` both equal their pre-T-063 outputs (other, and board-matched only via the old rule, so S stays other because it has no qualified run).
   - test_burst_calls_voice_share_once_per_loud_candidate: monkeypatch voice_share to record calls and return 0.9. Use r = zeros(200), r[100] = 10.0, r[150] = 7.0, with segments S, Segment(145, 157, 4.0, 'q') and Segment(10, 20, 1.0, 's', 'save', 0.6). There must be exactly one call, `(samples, 100, 101)`. 'q' (+7.0 dB) and the save stay unchanged, and the input list is not mutated.
   - test_shape_goals_widens_burst_goal: `shape_goals([Segment(95, 107, 6.0, 'p; voiced burst +10.0 dB', 'goal', 0.3)], r, 200)` with r[100] = 10.0 must equal `[Segment(88.0, 110.0, 6.0, 'p; voiced burst +10.0 dB', 'goal', 0.3)]`.
   - test_constants: BURST_DB == 7.8, CONF_BURST == 0.3, ROAR_DB == 6.0, ROAR_SEC == 6, VOICE_SHARE == 0.5.
   Run `python -m pytest -q tests/test_burst_goal.py` and confirm it fails with AttributeError or assertion errors, not with an import or syntax error.
2. **Implement** the scoreboard.py design above. Run `python -m pytest -q tests/test_burst_goal.py tests/test_scoreboard.py tests/test_voice_roar.py tests/test_goal_windows.py tests/test_t013_acceptance.py tests/test_t058_acceptance.py tests/test_t059_acceptance.py tests/test_t061_acceptance.py tests/test_diagnose.py`. All of them must pass with no edits to existing tests. If an existing test fails, stop and report.
3. **Synthetic gates.** Run `python tests/fixtures/eval/build.py && python -m sportscut eval tests/fixtures/eval --json` and `python tests/fixtures/eval_phone/build.py && python -m sportscut eval tests/fixtures/eval_phone --json`. Each output must be byte-identical to the JSON at the end of the matching after-T-059 (= after-T-061) DECISIONS line. If either differs, stop and report. Do not tune.
4. **Real gate.** Set `MAIN=$(cd "$(git rev-parse --git-common-dir)/.." && pwd)` and run `/usr/bin/time -p python -m sportscut eval "$MAIN/data/eval" --json`. It requires per_event.goal.precision >= 0.8, per_event.goal.recall >= 0.9, and f1 >= 0.16 (the T-062 baseline). Expected: 1 goal segment, goal precision 1.0 and recall 1.0, goal_coverage probably 0.0 (see Assumptions). If a gate fails, do not change BURST_DB. Record the measured JSON and 'STOP: <gate>' in DECISIONS and report.
5. **Real cut.** Run `/usr/bin/time -p python -m sportscut cut "$MAIN/sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input" --out /tmp/r010-t063-dev`. The job folder is read-only, and no media is committed. From highlights.json, record the goal count, each goal clip as floor(start)–ceil(end) in mm:ss with its reason and confidence, the wall time, and the wall time scaled to 90 min (real_s x 5400 / 2316.74), which must be < 600 s.
6. **DECISIONS.md.** Append exactly these four lines (all start '- 2026-11-29 T-063 (R-010): '):
   - `broadcast eval after T-063: <json>`
   - `phone eval after T-063: <json>`
   - `IMG_3314 real eval after T-063 (eval wall <s> s, labels team-made, provisional): <json>`
   - `R-010 real-footage cut after T-063 (IMG_3314): <n> goals [<mm:ss–mm:ss> conf <c> '<reason>'; ...], wall <s> s, 90-min scaled <s> s`
   They must not contain the literal markers of earlier tasks.
7. **README.md.** Inside '### Kết quả đo video quay điện thoại (R-010)', after the closing ``` of the 'Kết quả sau T-059:' JSON block and before '## Theo dõi cầu thủ: xuất video tổng hợp (player)', add:
   - (a) A Vietnamese paragraph starting 'Từ T-063,'. It says that when a video has no sustained roar at all (no crowd, only players or the bench shouting), a short shout counts as a goal (confidence 0,3) if it is at least 7,8 dB above the match's own p95 and at least 50% voiced (300–3000 Hz). The clip runs from 12 s before the shout to 10 s after it. The 7,8 dB was picked from the one goal in IMG_3314, using team-made, provisional labels.
   - (b) A line starting 'Kết quả trên video thật của PO (IMG_3314):', followed by the goal clips from step 5 as mm:ss–mm:ss, the wall time, the 90-min scaled time, the real goal precision and recall from step 4, and how to label real goals: data/eval/<trận>/ with one .mp4/.mkv/.mov video (a symlink is allowed), labels.csv with the header 'start,end,type' and rows 'mm:ss,mm:ss,goal', and the command `python -m sportscut eval data/eval --json`.
   Neither part may contain 'Kết quả sau T-0' or 'Baseline đo trong T-055:' (T-060 rule; test_t058 requires exactly one 'Kết quả sau T-0' after the T-058 marker). So there is no 'Kết quả sau T-063:' README block: the synthetic results live only in DECISIONS.
8. **Specs.** In the T-013 design spec, insert one line starting 'Updated by T-063:' directly before the 'Updated by T-059:' line, so the T-059 line is still followed by T-057 and the last three lines stay T-057/T-058/T-055. It must mention 'BURST_DB 7.8', 'p95', 'CONF_BURST 0.3', 'voiced burst' and 'no sustained roar'. At the end of the T-058 design spec, append one line starting 'Updated by T-063:' saying shape_goals also widens CONF_BURST goals to the onset window. The T-059 spec is not changed (VOICE_SHARE is unchanged).
9. Run `python -m pytest -q` and `PATH=/nonexistent python -m pytest -q` (no new failures compared with base). Quote the summary lines and all three eval JSONs in the PR.

## Tech Lead review evidence (not pytest)

The Tech Lead re-runs `/usr/bin/time -p python -m sportscut cut <job input> --out /tmp/r010-t063` and logs the goal-clip count, clips, reasons and wall time (90-min scaled < 600 s) in DECISIONS.md. It is expected to match the step 5 line.

## Assumptions

- The labels are team-made from frames and provisional (T-062). BURST_DB = 7.8 rests on a single goal and a 0.47 dB margin. That is recorded, not hidden, and is retuned when the PO corrects the labels or adds matches.
- 'No sustained roar anywhere in the match' is the signal for no-crowd footage. A no-crowd match with one 6 s+ wind gust would disable the burst rule. That is accepted, because it keeps the crowd-footage behaviour exactly as tuned.
- The real goal clip is expected to be 09:35–09:57 (shout onset at 587 s, 8 s after the ball went in at 579 s). It overlaps the goal label 09:31-09:47 with IoU 0.46 (>= 0.3, so goal recall 1.0). goal_coverage stays 0.0, because the label starts 4 s before the clip. GOAL_BEFORE is shared with the crowd-roar rule (phone goal_coverage 1.0), and one label cannot justify changing it, so it is not tuned here.
- CONF_BURST 0.3 is below roar-only 0.4. Nothing in the code thresholds event_confidence; it only shows weaker evidence.

## Test plan

- Developer, tests/test_burst_goal.py (pure numpy, written first and seen to fail before the code): test_burst_goal_p95_relative (AC2 voiced), test_burst_needs_voice (AC2 rumble), test_burst_threshold_inclusive_and_relative (7.8 / 7.79 on zeros; 11.7 / 11.9 on np.full(200, 4.0)), test_burst_off_when_match_has_a_roar (AC4), test_burst_off_without_samples_or_with_board (voice_share monkeypatched to pytest.fail), test_burst_calls_voice_share_once_per_loud_candidate (one call (samples, 100, 101); a +7.0 dB candidate and a save are untouched; the input is not mutated), test_shape_goals_widens_burst_goal ((88.0, 110.0)), test_constants.
- Tester, tests/test_t063_acceptance.py, written from the ACs and not from the Developer tests: test_ac1_constants_and_signature; test_ac3_real_values_mirror (np.full(2317, 4.87) with spikes 13.14 / 12.2 -> goal / other); test_ac5_voice_share_calls_and_old_paths; test_ac6_shape_burst_and_unchanged_short_roar.
- Tester ffmpeg integration (skipped without ffmpeg via the conftest require_ffmpeg fixture): test_ac7_players_only_clip builds the 180 s video from a numpy WAV plus `ffmpeg -f lavfi color=black:s=160x120:r=5` in tmp_path, then asserts one goal (0.3, 'voiced burst +', covers 90-92, starts <= 80) and no goal over the +6 dB voiced shout or the 30-300 Hz thump.
- Tester live synthetic gates (module-scoped temp builds of tests/fixtures/eval/build.py and tests/fixtures/eval_phone/build.py): test_ac8 runs `python -m sportscut eval <dir> --json` in a subprocess and compares each JSON with the after-T-059 line and the after-T-063 line in DECISIONS (exactly one T-063 line each).
- Tester docs and evidence invariants (no live real-video run; data/ is git-ignored): test_ac9_ac10_real_lines parses the T-063 real-eval and cut lines from DECISIONS (gates or 'STOP:'; scaled < 600; no overlapping clips); test_ac11_readme_block (placement, required words, clips equal to the DECISIONS cut line, forbidden markers absent); test_ac12_spec_lines (T-013 order, T-058 last line).
- Mutation check by the Tester: temporarily set BURST_DB = 7.0 or drop the `not qualified` guard and confirm test_ac3/test_ac4 or the phone-eval test fails. Revert before reporting.
- Full suite: `python -m pytest -q` and `PATH=/nonexistent python -m pytest -q`; quote both summary lines.
- Review evidence (Tech Lead, not pytest): `/usr/bin/time -p python -m sportscut cut <job input> --out /tmp/r010-t063` -> goal count, clips, reasons and wall time logged in DECISIONS.md.
