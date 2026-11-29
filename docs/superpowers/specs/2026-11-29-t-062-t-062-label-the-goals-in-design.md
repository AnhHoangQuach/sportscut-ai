# T-062: T-062: Label the goals in IMG_3314 from diagnose frames, build data/eval/IMG_3314 and record a baseline real eval

Request R-010. Request design: `docs/superpowers/specs/2026-11-28-r-010-t-i-test-upload-video-b-design.md`. Plan: `docs/superpowers/plans/2026-11-29-t-062-t-062-label-the-goals-in.md`.

## Product Owner request

Tôi đã test upload video bóng đá của chúng tôi lên trong source, hiện tại phần cắt các đoạn highlight vẫn không chính xác nhất là phần bàn thắng. Kiểm tra và fix bug nếu có

## Goal

Review evidence. No production code, no pytest. The Tech Lead runs `python -m sportscut diagnose sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input --json --frames /tmp/r010-diag` (the job folder is read-only). Read the JPEGs to find each goal: the ball in the net, players celebrating, players walking back to their halves, and a centre-circle kickoff 30-90 s later. If a goal falls between candidates, sample extra frames every 30 s in that stretch with ffmpeg into /tmp. Write data/eval/IMG_3314/labels.csv (header start,end,type; mm:ss; one goal row spans the build-up to the celebration; add 2-3 other/save rows). Next to it, add a symlink IMG_3314.mov that points to the extension-less input. Run `python -m sportscut eval data/eval --json`. Append to DECISIONS.md: the footage facts (crowd or players only; scoreboard, whistle or neither; fixed or following camera); each goal time with the frame files that show it; the diagnose feature values of the goal candidates vs the others (roar_run_s, max_residual_db, voice_share, peak_z, and the match residual median/p95); the baseline eval JSON (goal recall/precision, goal_coverage); and the note 'labels are team-made from frames, provisional'. If no goal can be seen in any frame, record 'no visible goal' and stop. Only then may the goal check ask the PO one question: which of the listed candidate times are goals, with the diagnose list attached. Never commit data/ or frames. Files: docs/superpowers/DECISIONS.md only (append-only).

## Acceptance criteria

- AC1: `git status --porcelain` in the task worktree lists only `docs/superpowers/DECISIONS.md`. `git diff docs/superpowers/DECISIONS.md` has no removed lines (append-only) and adds at most 8 lines, all starting with `- 2026-11-29 T-062 (R-010):`. No file under data/, sportscut-data/, /tmp frames or any media is tracked or staged.
- AC2: The job folder is unchanged. `diff /tmp/r010-stat-before.txt /tmp/r010-stat-after.txt` (stat -f '%m %z %N' of input, job.json, clips, clips/*) prints nothing.
- AC3: `$MAIN/data/eval/IMG_3314/` contains `labels.csv` and the symlink `IMG_3314.mov`, with `readlink` = the absolute job input path. labels.csv has the header `start,end,type`, at least one goal row of 16 s (G-8..G+8) per visible goal, and 2-3 non-goal rows (save/chance/other). `python -c "from sportscut.evaluate import load_labels; print(load_labels('$MAIN/data/eval/IMG_3314/labels.csv'))"` parses it without error. `git -C "$MAIN" check-ignore` reports it as ignored.
- AC4: A DECISIONS line 'footage facts:' states (a) crowd vs players/bench only, (b) scoreboard / long whistle / neither, (c) fixed vs following camera.
- AC5: A DECISIONS line 'goal labels:' gives each goal time G as mm:ss with its kickoff time (or 'G inferred from celebration') and the names of the frame files that show it. The frame files exist under /tmp/r010-diag, /tmp/r010-sweep or /tmp/r010-goal-*. A 'labels.csv:' line equals the file's data rows.
- AC6: A DECISIONS line 'goal features vs others:' gives, per goal label, the matched candidate's peak_mmss, peak_z, roar_run_s, max_residual_db, voice_share, board, event and goal_reject (or 'no candidate'). It also gives the count and min/median/max of the same four numbers over the other candidates, residual_db_median, residual_db_p95 and the live thresholds. All values equal those in /tmp/r010-diag.json.
- AC7: A DECISIONS line 'IMG_3314 real eval baseline:' ends with the exact single-line JSON printed by `python -m sportscut eval "$MAIN/data/eval" --json`, including per_event.goal and goal_coverage. Re-running the command prints identical JSON.
- AC8: A DECISIONS line contains 'labels are team-made from frames, provisional'. No new line contains 'eval after T-0', 'phone eval baseline' or 'broadcast eval after'.
- AC9: No-goal path. If no goal is visible, labels.csv has no goal rows (or is not written), no eval is run, and the single new line contains 'T-062 (R-010): no visible goal' plus the footage facts and the per-candidate diagnose list. Nothing else is appended.
- AC10: `python -m pytest -q` passes (summary line quoted), including test_t055, test_t057, test_t058, test_t059 and test_t061 acceptance pins on DECISIONS.md.

## Out of scope

- Changing any threshold, rule or code (ROAR_DB, ROAR_SEC, VOICE_SHARE, GOAL_BEFORE/AFTER, board limits). That is T-063.
- Making evaluate.py use pipeline.tag_events, or any eval/cut chain alignment.
- Committing labels.csv, the symlink, frames, diagnose JSON, the /tmp analysis script or any media.
- New CLI flags, scripts in the repo, pytest tests, or README changes.
- Updating INDEX.md entries of earlier tasks, the T-013 spec or the synthetic fixtures in tests/fixtures/eval_phone.
- Writing to the job folder (job.json, clips/) or re-running `sportscut cut` into it.
- Asking the PO anything unless the no-visible-goal path is hit (then only the goal check asks the one allowed question).
- Labelling every highlight of the match; only the goals plus 2-3 non-goal rows.

## Decisions

- T-062 (R-010): Labels and the symlink live in the main checkout at $MAIN/data/eval/IMG_3314 ($MAIN = parent of `git rev-parse --git-common-dir`), so T-063 worktrees read the same files. data/ stays git-ignored and is never committed.
- T-062 (R-010): The symlink IMG_3314.mov points to the absolute path of the extension-less job input. evaluate_dir accepts it because is_file() follows symlinks and the suffix is .mov.
- T-062 (R-010): A goal label spans G-8 s to G+8 s (16 s, whole seconds), where G is the ball-in-net frame time. This mirrors the synthetic phone goal labels (16 s) and fits inside a T-058 goal clip (roar onset - 12 s .. roar end + 10 s), so goal_coverage is reachable. Non-goal rows are 8-16 s spans of the visible action.
- T-062 (R-010): Goals are found by a full-match 30-s frame sweep for kickoffs (78 input seeks at width 480) plus the 3 diagnose frames per candidate. Each goal is then pinned with 2-s frames at width 960 over [kickoff-120 s, kickoff]. The opening kickoff and the half-time restart are not goals. A celebration plus walk-back is enough when the ball crossing the line is not visible ('G inferred from celebration').
- T-062 (R-010): A goal label is matched to the diagnose candidate whose span overlaps it, else the nearest peak_t within 30 s, else 'no candidate'. A 'no candidate' goal means the audio candidate stage (find_highlights) missed it. T-063 must treat that as a candidate-recall problem, not a goal-rule threshold.
- T-062 (R-010): The baseline is named 'IMG_3314 real eval baseline' and later real-eval lines must use a different marker. No T-062 line uses the pinned substrings 'eval after T-0', 'phone eval baseline' or 'broadcast eval after'.
- T-062 (R-010): Labels are team-made from frames and provisional until the PO corrects them in the preview page. T-063 may tune against them (Tech Lead decision R-010 round 1).
- T-062 (R-010): If diagnose fails on the real file, the task stops with a 'diagnose failed' DECISIONS line. That is a technical blocker for the Tech Lead, not a PO question.

## Existing specs this task changes

- (none)
