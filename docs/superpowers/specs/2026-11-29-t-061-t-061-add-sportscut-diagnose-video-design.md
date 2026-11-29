# T-061: T-061: Add `sportscut diagnose VIDEO --json [--frames DIR]` that lists the goal-rule features of every audio candidate

Request R-010. Request design: `docs/superpowers/specs/2026-11-28-r-010-t-i-test-upload-video-b-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t-061-t-061-add-sportscut-diagnose-video.md`.

## Product Owner request

Tôi đã test upload video bóng đá của chúng tôi lên trong source, hiện tại phần cắt các đoạn highlight vẫn không chính xác nhất là phần bàn thắng. Kiểm tra và fix bug nếu có

## Goal

Files: sportscut/diagnose.py (new), sportscut/cli.py, tests/test_diagnose.py, plus the tester's tests/test_t061_acceptance.py. Budget: < 300 changed lines outside docs/superpowers. Behaviour: run the same detection as pipeline.run with top=None. Decode the audio once and the top band once, reusing the T-056 media cache. For EVERY audio candidate, not only the top 10, print one JSON object with: start, end and peak_t (seconds and mm:ss); peak_z; roar_run_s (the longest run of residual >= scoreboard.ROAR_DB, in seconds) and max_residual_db; voice_share over that run; board ('none' | 'implausible' | 'plausible'); the final event and confidence; goal_reject ('roar_run<ROAR_SEC', 'voice_share<VOICE_SHARE', 'no_peak>=ROAR_DB', or null if tagged goal). At the top level, also print duration_s, the board status, and residual_db_median and residual_db_p95 over the whole match. With --frames DIR, write 3 JPEGs per candidate at width 480 (peak-5 s, peak, peak+30 s), named <mmss>_<offset>.jpg, using ffmpeg -ss seeks only (never decode the full video again). The reject-reason function must reuse the constants and helpers in scoreboard.py (_roar_bounds, roar, voice_share) and must not copy the thresholds. Tests on tests/fixtures/eval_phone: the labelled goal's candidate has event 'goal' and goal_reject null; a wind or short-cheer candidate has the correct reject reason; --frames writes 3 files per candidate. cut gets no new options and its results do not change. The broadcast and phone evals must print exactly the 'after T-059' JSON lines in DECISIONS.md, and the PR quotes both. Add a T-061 spec and INDEX/DECISIONS lines (append-only). Verify: `python -m pytest -q`, `python -m sportscut eval tests/fixtures/eval --json`, and the eval_phone eval.

## Acceptance criteria

- AC1: `python -m sportscut diagnose VIDEO --json` exits 0 and prints exactly one JSON line. The top-level object has these keys: video, duration_s, duration (mm:ss), board (one of none|implausible|plausible), residual_db_median, residual_db_p95, thresholds {ROAR_DB, ROAR_SEC, VOICE_SHARE} equal to the live scoreboard module values, and candidates. Without --json, the same object is printed indented.
- AC2: `candidates` has one object per `detect.find_highlights(video, top=None)` segment (same count, same start/end, sorted by start). Each object has start, end, start_mmss, end_mmss, peak_t, peak_mmss, peak_z (= Segment.score), roar_run_s, max_residual_db, voice_share, board, event, confidence, clip_start, clip_end and goal_reject. peak_t and roar_run_s equal `scoreboard.roar(residual, start, end)`, and voice_share equals `scoreboard.voice_share(samples, left, right)` over `scoreboard._roar_bounds`.
- AC3: On the built tests/fixtures/eval_phone pitch_a and pitch_b, every candidate whose [start, end) overlaps a goal label has event 'goal', confidence 0.4 and goal_reject null.
- AC4: On the same fixtures, the candidate whose peak_t lies inside the case's gust span has event 'other' and goal_reject 'voice_share<VOICE_SHARE'. Every candidate whose peak_t lies inside a chance cheer span has goal_reject 'roar_run<ROAR_SEC'.
- AC5: `goal_reject` follows the spec order and returns: None for event 'goal'; 'no_peak>=ROAR_DB' when max_residual_db is None or < ROAR_DB; 'roar_run<ROAR_SEC'; for a plausible board, 'event:controversy' or 'no_board_change'; 'voice_share<VOICE_SHARE'; otherwise 'event:<event>'. Monkeypatching scoreboard.ROAR_SEC, ROAR_DB or VOICE_SHARE changes its result. diagnose.py does not assign those names and does not `from`-import them from the scoreboard module.
- AC6: `board_status` returns 'none' when find_box returns None, 'implausible' when plausible_board is False, and 'plausible' when it is True, using scoreboard.find_box, score_changes and plausible_board.
- AC7: `--frames DIR` creates DIR and writes exactly 3 JPEGs per candidate, named <mmss without colon>_-5.jpg, _+0.jpg and _+30.jpg after peak_t. Each is 480 px wide. Each candidate object lists the 3 names in that order. Every ffmpeg call for a frame has '-ss' before '-i' and '-frames:v 1', and seek times are clamped to [0, duration-0.5].
- AC8: With media._audio_cache and media._band_cache reset, one `diagnose(video, frames_dir=...)` call decodes the full audio exactly once (one ffmpeg call with f32le) and the top band exactly once (one call with the band filter), counted with the T-056 Spy pattern.
- AC9: `pipeline.tag_events(video, find_highlights(video, top=None))` equals the evaluate.py chain (tag_saves(tag_incidents(tag_goals(...)))) on a phone fixture, and `pipeline.run` uses tag_events. The existing pipeline and T-056 tests pass unchanged.
- AC10: A missing file or a video without audio makes `sportscut diagnose` exit 1, with stderr starting 'sportscut diagnose: error:'.
- AC11: `python -m sportscut eval tests/fixtures/eval --json` prints exactly the JSON of the 'broadcast eval after T-059' DECISIONS line. The eval on the built tests/fixtures/eval_phone prints exactly the JSON of the 'phone eval after T-059' line. Both are appended to DECISIONS.md as 'after T-061' lines and quoted in the PR.
- AC12: `python -m pytest -q` passes. The cut subparser options are unchanged and the diff is < 300 changed lines outside docs/superpowers. Both are checked with git in review, with no git-diff pytest (T-052 rule).

## Out of scope

- Changing the goal rule, ROAR_DB, ROAR_SEC, VOICE_SHARE or any threshold (T-063)
- Labelling IMG_3314, writing data/eval/IMG_3314/labels.csv, or running diagnose on the real job (T-062, Tech Lead review evidence)
- New options on `cut`, or a --min-len/--max-len option on diagnose
- Refactoring evaluate.py to use pipeline.tag_events
- README documentation for diagnose (a team tool for R-010; the T-060 README pins stay untouched)
- Changing tests/fixtures/eval_phone or tests/fixtures/eval
- Exposing diagnose in the HTTP API or web UI
- Per-candidate features of saves, incidents or whistles

## Decisions

- T-061 (R-010): diagnose lists every find_highlights(top=None) candidate. Its event and confidence come from the final segment (pipeline.tag_events output) with the largest overlap with the candidate span widened by its roar run (ties: earliest start; no overlap: 'other', 0.0, own window). clip_start/clip_end show that segment.
- T-061 (R-010): pipeline.run's tag chain is extracted as pipeline.tag_events(video, candidates, min_len, max_len). It is a pure refactor: cut options and results are unchanged. pipeline.py is added to the task files for this. evaluate.py keeps its own chain (out of scope).
- T-061 (R-010): goal_reject order: goal -> null; 'no_peak>=ROAR_DB'; 'roar_run<ROAR_SEC'; plausible board -> 'event:controversy' or 'no_board_change'; 'voice_share<VOICE_SHARE'; fallback 'event:<event>'. Physical reasons come first because the save and incident taggers run after the goal rule.
- T-061 (R-010): diagnose.py reads thresholds only as scoreboard.ROAR_DB/ROAR_SEC/VOICE_SHARE attributes at call time and reuses scoreboard._roar_bounds, roar, voice_share, find_box, score_changes and plausible_board. No threshold is copied.
- T-061 (R-010): board status is 'none' (find_box None), 'implausible' (plausible_board False) or 'plausible'. It is printed at the top level and on each candidate.
- T-061 (R-010): JSON floats are rounded to 2 decimals (voice_share to 3); mm:ss is floor-based with minutes allowed above 59; residual_db_median/p95 are np.median and np.percentile(.., 95) over the whole match residual, or null when it is empty; 'thresholds' holds the live constants.
- T-061 (R-010): --frames writes <mmss without colon>_-5.jpg, _+0.jpg and _+30.jpg per candidate. Each is one ffmpeg input seek (-ss before -i, -frames:v 1, scale=480:-2), with seek times clamped to [0, duration-0.5]. Frames are never committed.
- T-061 (R-010): diagnose errors (missing file, no audio, ffmpeg failure) exit 1 with 'sportscut diagnose: error: <msg>'. min_len/max_len are fixed at the pipeline defaults 10/30.
- T-061 (R-010): Budget is < 300 changed lines outside docs/superpowers, with Developer tests <= 120 lines and Tester tests <= 150. Scope and the unchanged cut options are checked with git in review, not with a git-diff pytest (T-052 rule).
- T-061 (R-010): The broadcast and phone eval JSON after T-061 must equal the 'after T-059' DECISIONS lines exactly. They are appended as 'broadcast eval after T-061' and 'phone eval after T-061' and quoted in the PR.

## Existing specs this task changes

- `docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md`
- `docs/superpowers/specs/2026-11-23-t-004-add-a-pipeline-entry-point-and-design.md`
- `docs/superpowers/specs/2026-11-28-t-056-decode-the-audio-and-the-top-design.md`
- `docs/superpowers/specs/2026-11-28-t-059-accept-a-roar-only-goal-only-design.md`
- `docs/superpowers/specs/2026-11-29-t-060-run-the-merged-pipeline-on-the-design.md`
