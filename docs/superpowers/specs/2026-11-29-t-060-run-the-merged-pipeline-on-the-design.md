# T-060: Run the merged pipeline on the PO's real match and record the goal clips, reasons and wall time (R-010 real-footage chec

Request R-010. Request design: `docs/superpowers/specs/2026-11-28-r-010-t-i-test-upload-video-b-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t-060-run-the-merged-pipeline-on-the.md`.

## Product Owner request

Tôi đã test upload video bóng đá của chúng tôi lên trong source, hiện tại phần cắt các đoạn highlight vẫn không chính xác nhất là phần bàn thắng. Kiểm tra và fix bug nếu có

## Goal

Measure first, on the real file. On current main, run `/usr/bin/time -p python -m sportscut cut sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input /tmp/r010-after` (read-only on the job folder: do not rewrite job.json or clips/, and commit no media). From /tmp/r010-after/highlights.json, record: total segment count; for each 'goal' segment its start/end/length (mm:ss), score, confidence and reason; whether any goal reason is 'scoreboard change'; whether any two goal segments overlap; and the real wall time plus that time scaled to 90 min (x 90/38.6). If `git stash`-free checkout is possible, also run the same command at fedde1c (pre-T-056/T-057, the 'before' baseline) into /tmp/r010-before and record the same fields. Write the results as one DECISIONS.md line 'R-010 real-footage check (IMG_3314)' and a short 'Kết quả trên video thật của PO (IMG_3314)' block at the end of the README section 'Kết quả đo video quay điện thoại (R-010)'. That block lists each goal clip as mm:ss–mm:ss so the PO can check it against the match, and says how to label real goals in data/eval/<match>/labels.csv for a real eval. Stop and report to the Tech Lead instead of tuning if any of these is true: a goal reason is 'scoreboard change'; more than 6 goal clips in 38.6 min; goal clips overlap; zero goal clips; or the scaled 90-min wall time is >= 10 min. Tests: none new (this is review evidence, per the T-055/T-057/T-059 decisions, never a pytest). Verify: `python -m pytest -q` still passes, and `python -m sportscut eval tests/fixtures/eval --json` and the eval_phone JSON are unchanged from the 'after T-059' lines in DECISIONS.md. Files: README.md, docs/superpowers/DECISIONS.md (append-only). Under 60 changed lines.

## Acceptance criteria

- AC1: `git diff --stat` on the task worktree lists only README.md and docs/superpowers/DECISIONS.md, with fewer than 60 changed lines in total, and `git diff docs/superpowers/DECISIONS.md` shows only added lines (append-only).
- AC2: The job folder sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e is unchanged. `stat -f '%m %z %N'` of input, job.json, clips and clips/* before and after the runs gives identical output, and no file under sportscut-data/ or any media file shows up in `git status --porcelain`.
- AC3: DECISIONS.md has exactly one new line containing 'T-060 (R-010): R-010 real-footage check (IMG_3314)'. For the after run (main) it records the input duration, the total segment count, each goal segment's mm:ss start/end, its length in seconds, score, event_confidence and reason, 'scoreboard change: yes/no', 'overlap: yes/no', the real wall time from `/usr/bin/time -p`, and the time scaled to 90 min (real x 5400 / duration_s). It records the same fields for fedde1c, or 'before (fedde1c): not run (<reason>)'. It ends with 'result: PASS' or 'STOP: <conditions>'. The line contains none of 'phone eval after', 'broadcast eval after' or 'phone eval baseline'.
- AC4: The numbers in the DECISIONS line match /tmp/r010-after/highlights.json (and /tmp/r010-before/highlights.json when run). Re-running the step-5 snippet on the file gives the same segment count, goal windows, scoreboard-change flag and overlap flag.
- AC5: Stop rule. If the after run has a goal reason containing 'scoreboard change', more than 6 goal segments, overlapping goal segments, zero goal segments, or a scaled wall time of 600 s or more, the line ends with 'STOP: ...' naming every condition hit, README.md is not changed, and no code or threshold is changed.
- AC6: When there is no stop, README.md has a block starting with 'Kết quả trên video thật của PO (IMG_3314):' inside the section '### Kết quả đo video quay điện thoại (R-010)'. It comes after the 'Kết quả sau T-059:' JSON block and before '## Theo dõi cầu thủ: xuất video tổng hợp (player)'. It lists every goal clip of the after run as 'mm:ss–mm:ss', matching the DECISIONS line, and gives the wall time and the scaled 90-min time. It explains how to label real goals: data/eval/<trận>/ with one .mp4/.mkv/.mov video (a symlink is allowed), labels.csv with the header 'start,end,type' and rows 'mm:ss,mm:ss,goal', and the command `python -m sportscut eval data/eval --json`. The block does not contain 'Kết quả sau T-0' or 'Baseline đo trong T-055:'.
- AC7: `python -m pytest -q` passes (quote the summary line), including the README/DECISIONS pins in test_t055, test_t057, test_t058 and test_t059.
- AC8: `python -m sportscut eval tests/fixtures/eval --json` and `python -m sportscut eval tests/fixtures/eval_phone --json` (after their build.py) print JSON equal to the 'broadcast eval after T-059' and 'phone eval after T-059' DECISIONS lines (step-9 check prints 'eval unchanged').

## Out of scope

- Tuning any threshold or rule (VOICE_SHARE, GOAL_BEFORE/AFTER, plausible_board limits, roar length) based on this run. If the result looks wrong, report it to the Tech Lead, who opens a new task.
- Labelling the PO's match or creating data/eval/ content. Only the PO knows when the real goals happened (business input).
- Committing highlights.json, clips, timing files or any media; adding /tmp outputs to the repo.
- Rewriting the job's job.json/clips via the HTTP API or `sportscut cut` into the job folder.
- Running with --meta, --vertical, --voiceover or the [vision]/[ocr] extras.
- New pytest tests, scripts or CLI flags for the real-footage check.
- Changing INDEX.md, specs of earlier tasks or the T-013 spec.

## Decisions

- T-060 (R-010): The real-footage check is review evidence logged in DECISIONS.md, never a pytest test (same rule as T-055/T-056/T-057/T-058/T-059). The job input under sportscut-data/ is only read. Outputs go to /tmp/r010-after and /tmp/r010-before.
- T-060 (R-010): The 'before' baseline at fedde1c is built with `git archive fedde1c | tar -x -C /tmp/r010-base-src` and run with PYTHONPATH set to that folder. No git checkout, switch or stash is used. If that fails, the line records 'not run (<reason>)' instead of a workaround.
- T-060 (R-010): The 90-min scaled wall time is real_s x 5400 / duration_s, using the ffprobe duration of the input. The budget is < 600 s (the AGENTS.md performance budget).
- T-060 (R-010): Stop conditions, checked on the main run only: a goal reason contains 'scoreboard change'; more than 6 goal segments in the match; any two goal segments overlap (a.start < b.end and b.start < a.end); zero goal segments; scaled time >= 600 s. On a stop the DECISIONS line is still written, ending 'STOP: ...', README is left unchanged, and nothing is tuned.
- T-060 (R-010): Clip windows shown to the PO are floor(start)–ceil(end) in mm:ss, with minutes allowed above 59.
- T-060 (R-010): The README real-footage block sits after the 'Kết quả sau T-059:' JSON block inside the R-010 section and must never contain 'Kết quả sau T-0' or 'Baseline đo trong T-055:'. That keeps the test_t055/test_t058/test_t059 pins valid, and later blocks in this section must follow the same rule.
- T-060 (R-010): Real labels go in data/eval/<match>/labels.csv (header start,end,type; mm:ss times) next to exactly one .mp4/.mkv/.mov video, which may be a symlink to the extension-less job input. VOICE_SHARE and the goal window are retuned only after such labels exist (the T-059 decision).

## Existing specs this task changes

- `docs/superpowers/specs/2026-11-28-t-055-add-a-phone-pitch-side-goal-design.md`
- `docs/superpowers/specs/2026-11-28-t-056-decode-the-audio-and-the-top-design.md`
- `docs/superpowers/specs/2026-11-28-t-057-ignore-a-top-band-scoreboard-that-design.md`
- `docs/superpowers/specs/2026-11-28-t-058-cut-each-goal-as-one-clip-design.md`
- `docs/superpowers/specs/2026-11-28-t-059-accept-a-roar-only-goal-only-design.md`
