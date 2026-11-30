# T-064: Start burst-goal clips early enough to include the build-up (IMG_3314 goal_coverage 0.0 -> 1.0)

Request R-010. Request design: `docs/superpowers/specs/2026-11-28-r-010-t-i-test-upload-video-b-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t-064-start-burst-goal-clips-early-enough.md`.

## Product Owner request

Tôi đã test upload video bóng đá của chúng tôi lên trong source, hiện tại phần cắt các đoạn highlight vẫn không chính xác nhất là phần bàn thắng. Kiểm tra và fix bug nếu có

## Goal

Measured gap: on $MAIN/data/eval/IMG_3314 the only goal clip is 09:35–09:57, but the label is 09:31–09:47 (G=09:39), so goal_coverage is 0.0 (DECISIONS line 'IMG_3314 real eval after T-063'). Root cause, from the T-062 diagnose numbers: the burst onset (left of _roar_bounds) is 587 s, 8 s after the ball goes in at 579 s. Players shout after the goal, not at it like a crowd does. shape_goals in sportscut/events/scoreboard.py puts every reshaped goal at [onset - GOAL_BEFORE(12), onset + GOAL_AFTER(10)]. Change: only for burst goals (event_confidence == CONF_BURST, the branch shape_goals already marks with `burst`), use a new constant GOAL_BURST_BEFORE = 20.0, so the window becomes [onset - 20, onset + 10]. The length is 30 s, which is the default max_len, and it still goes through place_window (clamped to media bounds and to min_len/max_len, keeping the before/after ratio when max_len is smaller). Put a comment on the constant quoting the 8 s lag measured on IMG_3314. Sustained-roar goals (0.4/0.9) and board-only goals (0.6) are unchanged. Merging overlapping goals and dropping covered non-goals work as before. TDD: first a failing unit test in tests/test_scoreboard.py (or the T-063 test file): a CONF_BURST goal with onset at 587 s in a 2316 s match is reshaped to start 567, end 597. Add a second test showing a sustained-roar goal still gets [onset-12, onset+10]. The Tester adds tests/test_t064_acceptance.py from these ACs. Gates: (1) on $MAIN/data/eval, IMG_3314 goal precision and recall stay 1.0 and goal_coverage = 1.0 (label 09:31–09:47 fully inside the goal clip); (2) the broadcast eval (tests/fixtures/eval) and the phone eval (tests/fixtures/eval_phone) print JSON byte-identical to the 'after T-063' DECISIONS lines, since the burst rule never fires when the match has a sustained roar; (3) the Tech Lead re-runs `python -m sportscut cut sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input /tmp/r010-t064` (job folder read-only) and logs the goal clip as mm:ss–mm:ss (expected 09:27–09:57), reason and wall time (90-min scaled < 600 s). Docs in the same PR: an 'Updated by T-064:' line at the end of the T-058 spec and in the T-063 spec, DECISIONS lines with new markers ('broadcast eval after T-064', 'phone eval after T-064', 'IMG_3314 real eval after T-064', 'R-010 real-footage cut after T-064 (IMG_3314)'), never quoting earlier pinned markers. Also update the README block 'Kết quả trên video thật của PO (IMG_3314):' with the new goal clip, following the T-060/T-063 README pin rules. Do not change sportscut/diagnose.py or tests/fixtures. Never commit data/ or media. Files: sportscut/events/scoreboard.py, tests/test_scoreboard.py (or tests/test_t063*.py), tests/test_t064_acceptance.py, README.md, docs/superpowers/specs (T-058, T-063, new T-064), DECISIONS.md and INDEX.md (append-only). Budget: < 120 changed lines outside docs/superpowers. Verify: `python -m pytest -q`, `python -m sportscut eval tests/fixtures/eval --json`, `python -m sportscut eval tests/fixtures/eval_phone --json`, `python -m sportscut eval $MAIN/data/eval --json`.

## Acceptance criteria

- AC1: scoreboard.GOAL_BURST_BEFORE == 20.0. Its source line contains the text '8 s' and 'IMG_3314'. GOAL_BEFORE == 12.0 and GOAL_AFTER == 10.0 are unchanged.
- AC2: shape_goals([Segment(582, 594, 7.1, 'audio peak z=7.1; voiced burst +8.3 dB', 'goal', 0.3)], r, 2316.74), with r = zeros(2317) and r[587] = 10.0, returns exactly [Segment(567.0, 597.0, 7.1, <same reason>, 'goal', 0.3)]. The window is 30 s.
- AC3: A sustained-roar goal (conf 0.4 and 0.9) whose residual run is [580, 588) with Segment(582, 594, ...) is reshaped to (568.0, 590.0), i.e. [onset-12, onset+10]. A 0.6 board-only goal and a 0.4 goal with a run < 6 s are returned unchanged. A CONF_BURST goal with no run >= ROAR_DB is returned unchanged.
- AC4: The burst window goes through place_window with the 2:1 before/after ratio. With max_len=15 the onset-587 burst goal becomes (577.0, 592.0). With onset 5 and duration 200 it becomes (0.0, 30.0). With onset 2310 and duration 2316.74 it ends at 2316.74 with length 30.
- AC5: Merging is unchanged. A burst goal reshaped to [567, 597] drops an 'other' segment at (570, 582) and keeps an 'other' at (600, 612). The output is sorted by time.
- AC6: `python -m sportscut eval` on the built tests/fixtures/eval and tests/fixtures/eval_phone sets prints JSON byte-identical to the DECISIONS lines 'broadcast eval after T-063' and 'phone eval after T-063'. The new 'broadcast eval after T-064' and 'phone eval after T-064' lines end with the same JSON.
- AC7: DECISIONS.md has exactly one line containing 'T-064 (R-010): IMG_3314 real eval after T-064'. Its JSON has per_event.goal precision == 1.0, recall == 1.0, goal_coverage == 1.0 and f1 >= 0.16, or the line contains 'STOP:'.
- AC8: DECISIONS.md has exactly one line containing 'T-064 (R-010): R-010 real-footage cut after T-064 (IMG_3314)'. Its only mm:ss–mm:ss clip is 09:27–09:57, it contains 'conf 0.3' and 'voiced burst', and its '90-min scaled <x> s' value is < 600.
- AC9: In the README phone section after the T-059 JSON block, there is exactly one paragraph starting 'Từ T-064,' that contains '20 s', '10 s' and '8 s'. The 'Từ T-063,' paragraph no longer contains '12 s trước tiếng hô'. The mm:ss–mm:ss ranges after the T-059 block equal those of the T-064 cut line (only 09:27–09:57). The IMG_3314 line contains 'goal_coverage 1,0'. There is no 'Kết quả sau T-0' and no 'Baseline đo trong T-055:' after the T-059 block. The README up to and including the T-059 JSON block is byte-identical to commit ac101cb.
- AC10: The last non-empty line of the T-058 spec starts with 'Updated by T-064:' and contains 'GOAL_BURST_BEFORE' and 'CONF_BURST'. There is still exactly one 'Updated by T-063:' line in it. The last non-empty line of the T-063 spec starts with 'Updated by T-064:' and contains 'GOAL_BURST_BEFORE' and '20'. The T-013 spec is unchanged.
- AC11: `python -m pytest -q` passes. sportscut/diagnose.py and tests/fixtures/** are unchanged versus the base. There are < 120 changed lines outside docs/superpowers. No data/ or media files are in the diff.

## Out of scope

- Changing GOAL_BEFORE, GOAL_AFTER, ROAR_DB, ROAR_SEC, BURST_DB, VOICE_SHARE or CONF_BURST
- Moving the onset itself (for example, searching backwards for the ball-in moment or adding a vision cue)
- Changing sportscut/diagnose.py or its thresholds dict
- Changing tests/fixtures/eval or tests/fixtures/eval_phone, or adding a synthetic players-shout-late fixture
- Changing the default min_len/max_len or adding CLI options to cut
- Relabelling IMG_3314 or adding more real matches
- Committing data/, frames or media

## Decisions

- T-064 (R-010): Only CONF_BURST goals (the existing `burst` flag in shape_goals: confidence == CONF_BURST and right > left) get [onset - GOAL_BURST_BEFORE, onset + GOAL_AFTER] with GOAL_BURST_BEFORE = 20.0. Roar goals (0.4/0.9 with a run >= ROAR_SEC) keep [onset - 12, onset + 10]. Board-only (0.6) and short-run goals are not reshaped.
- T-064 (R-010): The 20 s comes from IMG_3314: the burst onset is 587 s and the ball goes in at 579 s, an 8 s lag. 20 s covers the label start 571 s with a 4 s margin, and the window is 30 s, the default max_len. It rests on one provisional team-made label.
- T-064 (R-010): The window length and before are computed by one helper _goal_window(before, min_len, max_len), the same formula as T-058: length = min(max(before + GOAL_AFTER, min_len), max_len) with the before/after ratio kept. The result is then placed with place_window.
- T-064 (R-010): Three pins in tests/test_t063_acceptance.py are updated because this spec replaces the behaviour they pin; this does not weaken them. ac6 now expects the 80–110 burst window. ac11 compares the README with the newest 'R-010 real-footage cut after T-0' DECISIONS line. ac12 finds the T-063 line in the T-058 spec by prefix, because the 'Updated by T-064:' line now goes at the end as the Tech Lead asked. The content checks stay. tests/test_burst_goal.py's burst-window expectation changes the same way.
- T-064 (R-010): The README removes the stale 'Clip chạy từ 12 s trước tiếng hô đến 10 s sau đó.' sentence from the 'Từ T-063,' paragraph and adds a 'Từ T-064,' paragraph with no mm:ss range. The IMG_3314 line shows only the new clip 09:27–09:57 and goal_coverage 1,0. The T-060/T-063 README pin rules hold: no 'Kết quả sau T-0' heading, no T-055 baseline text, and the README up to the T-059 JSON block is byte-unchanged.
- T-064 (R-010): Gates. The synthetic broadcast and phone eval JSON must be byte-identical to the 'after T-063' lines. On $MAIN/data/eval, goal precision == 1.0, goal recall == 1.0, goal_coverage == 1.0 and f1 >= 0.16. The real cut must have exactly 1 goal at 09:27–09:57 with 90-min scaled < 600 s. If a gate fails, the Developer records 'STOP: <gate>' with the JSON and does not retune.
- T-064 (R-010): The Developer appends the DECISIONS markers 'broadcast eval after T-064', 'phone eval after T-064', 'IMG_3314 real eval after T-064' and 'R-010 real-footage cut after T-064 (IMG_3314)'. They never quote earlier pinned markers. The real eval and cut are review evidence and are never pytest (data/ is git-ignored).
- T-064 (R-010): The budget is < 120 changed lines outside docs/superpowers: scoreboard.py about 10, Developer tests about 30, T-063 pin edits about 4, Tester file <= 70, README <= 6. sportscut/diagnose.py and tests/fixtures are not touched.

## Existing specs this task changes

- `docs/superpowers/specs/2026-11-28-t-058-cut-each-goal-as-one-clip-design.md`
- `docs/superpowers/specs/2026-11-29-t-063-t-063-retune-the-roar-only-design.md`
