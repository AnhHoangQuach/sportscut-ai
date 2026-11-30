# T-063: T-063: Retune the roar-only goal rule against the real IMG_3314 labels

Request R-010. Request design: `docs/superpowers/specs/2026-11-28-r-010-t-i-test-upload-video-b-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t-063-t-063-retune-the-roar-only.md`.

## Product Owner request

Tôi đã test upload video bóng đá của chúng tôi lên trong source, hiện tại phần cắt các đoạn highlight vẫn không chính xác nhất là phần bàn thắng. Kiểm tra và fix bug nếu có

## Goal

The PM writes the spec from the T-062 numbers. Change the goal rule in sportscut/events/scoreboard.py using a cue the T-062 diagnose data shows separates the labelled goals from the other candidates: for example ROAR_DB relative to the match's own residual p95, a shorter ROAR_SEC, or a different VOICE_SHARE. Pick the cue from the data, not by feel, and quote the separating values in the spec. Target: on data/eval/IMG_3314, goal recall >= 0.9 and goal precision >= 0.8 (or the best reachable value, recorded in DECISIONS.md with the reason). The broadcast eval (tests/fixtures/eval) and the phone eval (tests/fixtures/eval_phone) must not fall below their 'after T-059' values (f1, per_event goal, goal_coverage), and the PR quotes all three JSONs. Update tests/fixtures/eval_phone only if the real footage proves the synthetic model wrong, and say so in the spec. TDD: a failing unit test for the new rule comes first. Update the T-013 spec, and the T-059 spec if VOICE_SHARE changes, in the same PR. Update the README block 'Kết quả trên video thật của PO (IMG_3314)' with the new goal clips as mm:ss–mm:ss, following the T-060 README pin rule. The Tech Lead re-runs `sportscut cut` on the job input into /tmp/r010-t063 and logs the goal-clip count, reasons and wall time (90-min scaled < 600 s). Budget: < 300 changed lines outside docs/superpowers.

## Acceptance criteria

- AC1 scoreboard.BURST_DB == 7.8 and scoreboard.CONF_BURST == 0.3. ROAR_DB == 6.0, ROAR_SEC == 6, VOICE_SHARE == 0.5, VOICE_LOW == 300.0, VOICE_HIGH == 3000.0, GOAL_BEFORE == 12.0 and GOAL_AFTER == 10.0 are unchanged. inspect.signature(match_goals) is unchanged (samples is keyword-only, default None).
- AC2 With residual = zeros(200), residual[100] = 10.0, S = Segment(95, 107, 6.0, 'p') and samples = 200 s of 16 kHz zeros with a 1000 Hz sine (amp 0.1) over seconds 100-101: `match_goals([S], residual, None, 200, samples=samples) == [Segment(95, 107, 6.0, 'p; voiced burst +10.0 dB', 'goal', 0.3)]`. With a 100 Hz sine there instead, the result is [S].
- AC3 The burst bar is p95-relative and inclusive. On zeros(200), residual[100] = 7.8 gives 'goal' and 7.79 gives 'other'. On np.full(200, 4.0), residual[100] = 11.7 gives 'other' and 11.9 gives 'goal' (voiced audio in every case). On np.full(2317, 4.87) with residual[600] = 13.14 and residual[1200] = 12.2, both voiced, the candidate Segment(595, 607, ...) is 'goal' and the candidate Segment(1195, 1207, ...) stays 'other' (the T-062 real values: +8.27 vs +7.33 dB).
- AC4 The burst rule never runs when the match has a sustained roar. On the AC2 residual plus residual[20:26] = 10.0, with segments [Segment(18, 30, 5.0, 'r'), S] and voiced audio over both, 'r' becomes Segment(18, 30, 5.0, 'r; sustained roar 6s', 'goal', 0.4) and S stays 'other'.
- AC5 With scoreboard.voice_share monkeypatched to fail, the AC2 inputs give results identical to the pre-T-063 rule for samples=None and for changes=[100.0] (with samples given). Otherwise voice_share is called exactly once per 'other' segment whose peak is >= ROAR_DB and >= p95 + BURST_DB, with (the same samples object, left, right) from _roar_bounds. It is never called for a quieter segment or a non-'other' segment. The input list is not mutated, and the output is sorted by (start, end) and has the same length as the input.
- AC6 `shape_goals([Segment(95, 107, 6.0, 'p; voiced burst +10.0 dB', 'goal', 0.3)], residual, 200)` with residual[100] = 10.0 returns `[Segment(88.0, 110.0, 6.0, 'p; voiced burst +10.0 dB', 'goal', 0.3)]`. A 0.4 goal with a 5 s run and a 0.6 board-only goal are still returned unchanged.
- AC7 On an ffmpeg-built 180 s black 160x120 video with a 16 kHz mono track: 300-3000 Hz ambient band noise; a voiced 300-3000 Hz shout at +16 dB over seconds [90, 92); a voiced shout at +6 dB over [40, 43); and a 30-300 Hz thump at +16 dB over [140, 142). `scoreboard.tag_goals(v, detect.find_highlights(v, top=None))` has exactly one 'goal' segment. Its confidence is 0.3, its reason contains 'voiced burst +', it contains seconds 90-92 and it starts at or before 80. No goal overlaps [40, 43] or [140, 142].
- AC8 Synthetic gates. `python -m sportscut eval tests/fixtures/eval --json` and `python -m sportscut eval tests/fixtures/eval_phone --json` (built into a temp dir) each print JSON equal to the JSON of the matching after-T-059 DECISIONS line and of the new 'T-063 (R-010): broadcast eval after T-063' / 'T-063 (R-010): phone eval after T-063' lines. DECISIONS.md has exactly one of each T-063 line, so f1, per_event goal and goal_coverage are unchanged. tests/fixtures/** is unchanged.
- AC9 Real gate (review evidence, recorded and not live-tested in CI). DECISIONS.md has exactly one line containing 'T-063 (R-010): IMG_3314 real eval after T-063'. Its trailing JSON has per_event.goal.precision >= 0.8, per_event.goal.recall >= 0.9 and f1 >= 0.16. Or, if a gate failed, the line ends with 'STOP: <gate>' and BURST_DB is still 7.8.
- AC10 DECISIONS.md has exactly one line containing 'T-063 (R-010): R-010 real-footage cut after T-063 (IMG_3314)'. It lists each goal clip as mm:ss–mm:ss, has its 90-min scaled time < 600 s, and has no two overlapping goal clips.
- AC11 README.md, inside '### Kết quả đo video quay điện thoại (R-010)', after the 'Kết quả sau T-059:' JSON block and before '## Theo dõi cầu thủ: xuất video tổng hợp (player)', has: a paragraph starting 'Từ T-063,' that contains '7,8 dB', 'p95', '300–3000 Hz' and 'tạm thời'; and exactly one line starting 'Kết quả trên video thật của PO (IMG_3314):'. The mm:ss–mm:ss clips in that block equal, in order, the clips of the AC10 DECISIONS line. The block contains 'labels.csv', 'start,end,type' and 'python -m sportscut eval data/eval --json'. The text after the T-059 block contains neither 'Kết quả sau T-0' nor 'Baseline đo trong T-055:'. Earlier README blocks are byte-unchanged.
- AC12 The T-013 design spec has exactly one line starting 'Updated by T-063:'. It contains 'BURST_DB 7.8', 'p95', 'CONF_BURST 0.3', 'voiced burst' and 'no sustained roar', and the next line starts with 'Updated by T-059:'. The test_t059 order pins still hold (T-059 directly before T-057; the last three lines are T-057, T-058, T-055). The last non-empty line of the T-058 design spec starts 'Updated by T-063:' and contains 'CONF_BURST' and 'shape_goals'.
- AC13 `python -m pytest -q` passes with no edits to existing tests. `PATH=/nonexistent python -m pytest -q` shows no new failures compared with the base. sportscut/diagnose.py, evaluate.py, detect.py and pipeline.py are unchanged (checked with git in review). The change is < 300 lines outside docs/superpowers.

## Out of scope

- Changing ROAR_DB, ROAR_SEC, VOICE_SHARE, VOICE_LOW/HIGH, GOAL_BEFORE/GOAL_AFTER or MIN_IOU
- Tuning the goal window or goal_coverage on IMG_3314 (one label; the shout comes 8 s after the ball goes in)
- Changing sportscut/diagnose.py (its thresholds dict and goal_reject reasons stay as in T-061; burst rejects still show the T-061 reason)
- Editing tests/fixtures/eval or tests/fixtures/eval_phone, or adding a synthetic no-crowd eval set
- Changing find_highlights candidates, loudness_residual, evaluate.py, pipeline.py, ranking, export, the API or the web layer
- Applying the burst rule when a board is trusted or when samples is None
- Whistle or kickoff detection, a voice-activity model, or any ML model
- Labelling more of IMG_3314 or verifying far-goal goals in the haze
- A README 'Kết quả sau T-063:' synthetic block (the T-060 pin rule forbids it; the synthetic results go to DECISIONS only)
- Updating the T-059 spec (VOICE_SHARE is unchanged)

## Decisions

- T-063 (R-010): The separating cue on IMG_3314 is peak residual over the match's own residual p95: goal +8.27 dB (13.14 - 4.87) against the best non-goal +7.33 dB (12.2 - 4.87). BURST_DB = 7.8 is the midpoint, a 0.47 dB margin each side. roar_run_s (goal 1 s, non-goals up to 3 s, none >= 6 s) and voice_share (goal 0.856, a non-goal 0.883) do not separate the goal. peak_z is the same signal divided by the match MAD scale.
- T-063 (R-010): The burst rule runs only in the changes-is-None branch of match_goals, only when samples is given, and only when no 'other' candidate in the match has a sustained run >= ROAR_SEC. In that case match_goals returns _burst_goals(segments, residual, samples). Otherwise the T-013/T-059 rule is untouched.
- T-063 (R-010): A burst goal needs residual[peak] >= ROAR_DB and residual[peak] - np.percentile(residual, 95) >= BURST_DB (inclusive), plus voice_share over the _roar_bounds run >= VOICE_SHARE. It gets event 'goal', confidence CONF_BURST = 0.3 and the reason suffix '; voiced burst +<margin:.1f> dB'. start, end and score are unchanged and nothing is added. voice_share is called at most once per loud 'other' candidate, through the module global.
- T-063 (R-010): shape_goals reshapes a goal when its run is >= ROAR_SEC, or when its confidence is CONF_BURST and right > left. A burst goal therefore gets the T-058 window [onset - 12, onset + 10]. 0.4 short-run goals and 0.6 board-only goals are still not reshaped.
- T-063 (R-010): tests/fixtures/eval_phone is not changed. The real footage adds a no-crowd case and does not prove the synthetic crowd model wrong. Its 2-3 s voiced chances would pass the burst bar, which is why the rule is gated on 'no sustained roar in the match'.
- T-063 (R-010): VOICE_SHARE stays 0.5 (real voices do not separate the goal, but the check still keeps wind out), so the T-059 spec is not updated. sportscut/diagnose.py is not changed because test_t061 pins its thresholds dict.
- T-063 (R-010): Gates. The synthetic broadcast and phone eval JSON must be byte-identical to the T-059/T-061 synthetic eval lines. On $MAIN/data/eval, goal precision >= 0.8, goal recall >= 0.9 and f1 >= 0.16 (the T-062 baseline). If a gate fails, the Developer records the JSON with 'STOP: <gate>' and reports, and does not retune. goal_coverage on IMG_3314 is reported but is not a gate.
- T-063 (R-010): The Developer appends four DECISIONS lines with the markers 'broadcast eval after T-063', 'phone eval after T-063', 'IMG_3314 real eval after T-063' and 'R-010 real-footage cut after T-063 (IMG_3314)'. These lines never quote earlier tasks' pinned markers.
- T-063 (R-010): The README gets a 'Từ T-063,' paragraph and the 'Kết quả trên video thật của PO (IMG_3314):' block after the T-059 JSON block. There is no 'Kết quả sau T-0…' heading and no T-055 baseline text in it (the T-060 pin rule). Its goal clips are floor(start)–ceil(end) in mm:ss and equal the DECISIONS cut line.
- T-063 (R-010): In the T-013 spec, the 'Updated by T-063:' line goes directly before 'Updated by T-059:', so the T-059/T-058/T-057/T-055 order pins hold. The T-058 spec gets an 'Updated by T-063:' line at its end.
- T-063 (R-010): The real eval and real cut are review evidence in DECISIONS.md and never a pytest test (data/ is git-ignored). The Tech Lead re-runs cut into /tmp/r010-t063 and logs the goal count, reasons and wall time (90-min scaled < 600 s).
- T-063 (R-010): The budget is < 300 changed lines outside docs/superpowers: Developer tests <= 100 lines, Tester tests <= 130, scoreboard.py about 30, README <= 15. Scope is checked with git in review.

## Existing specs this task changes

- `docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md`
- `docs/superpowers/specs/2026-11-28-t-058-cut-each-goal-as-one-clip-design.md`

Updated by T-064: the burst goal window is now [onset - GOAL_BURST_BEFORE (20 s), onset + 10] instead of the T-058 [onset - 12, onset + 10], because IMG_3314 players shout 8 s after the ball goes in.
