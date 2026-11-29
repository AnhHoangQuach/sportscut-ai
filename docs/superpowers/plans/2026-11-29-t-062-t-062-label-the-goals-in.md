# Plan T-062: T-062: Label the goals in IMG_3314 from diagnose frames, build data/eval/IMG_3314 and record a baseline real eval

Design: `docs/superpowers/specs/2026-11-29-t-062-t-062-label-the-goals-in-design.md`.

## Implementation plan

# T-062: Label the goals in IMG_3314 from diagnose frames, build data/eval/IMG_3314 and record a baseline real eval

Request R-010. Follows T-061, which merged `sportscut diagnose` (sportscut/diagnose.py; CLI `diagnose VIDEO --json --frames DIR`). Comes before T-063, which retunes the goal rule using the numbers recorded here.

## Context

- T-060 ran the merged pipeline on the PO's real match IMG_3314 (38:36, 2316.74 s, a 4.1 GB extension-less file at `sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e/input`; job.json says `source_name: IMG_3314.MOV`). It found 0 goal clips. All 10 clips were 'other' with audio peak z=5.4..7.1.
- The Tech Lead decided (DECISIONS 2026-11-29 R-010, questions round 1) that the team labels this match itself from frames and audio. The PO is not asked. Labels made by the team from frames count as real labels but stay provisional.
- This task is **review evidence**. It adds no production code, no pytest tests and no scripts to the repo. The only file committed is an append to `docs/superpowers/DECISIONS.md`. Labels and frames stay in git-ignored folders (`data/` and `sportscut-data/` are in .gitignore; frames go to /tmp).

## What the eval needs (grounded in sportscut/evaluate.py)

- `evaluate_dir` walks each sub-folder of `data/eval/`. A sub-folder needs exactly one `labels.csv` (or labels.json) and exactly one non-hidden file with the suffix .mp4/.mkv/.mov. `is_file()` follows symlinks, so a symlink named `IMG_3314.mov` that points to the extension-less input works.
- labels.csv rows are `mm:ss,mm:ss,type`, matching `^(\d+):([0-5]\d)(\.\d+)?$`, so minutes may go above 59. The header `start,end,type` is skipped. Lines starting with `#` are comments.
- A prediction matches a label when temporal IoU >= 0.3 or the segment contains the label. `goal_coverage` counts goal labels that lie fully (inclusive) inside a segment tagged 'goal'.
- The eval chain is `audio_cues.tag_saves(incidents.tag_incidents(scoreboard.tag_goals(find_highlights(top=None))))`. It is evaluate.py's own chain, not `pipeline.tag_events` (T-061 decision), and this task leaves it unchanged.

## Where things live (worktree vs main checkout)

The task runs in a git worktree, which may not contain the ignored folders. Use the main checkout for all data:

```bash
MAIN=$(cd "$(git rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
JOB="$MAIN/sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e"
CASE="$MAIN/data/eval/IMG_3314"
```

Run the commands from the worktree (`python -m sportscut ...` uses the worktree code, which equals main after T-061). Pass absolute data paths. T-063 will read `$MAIN/data/eval`.

## Steps

1. **Snapshot the job folder (read-only proof).** Run `stat -f '%m %z %N' "$JOB/input" "$JOB/job.json" "$JOB/clips" "$JOB"/clips/* > /tmp/r010-stat-before.txt`.
2. **Diagnose.** Run `/usr/bin/time -p python -m sportscut diagnose "$JOB/input" --json --frames /tmp/r010-diag > /tmp/r010-diag.json`. If it exits non-zero, write one DECISIONS line `T-062 (R-010): diagnose failed: <stderr summary>` and stop. That is a technical blocker for the Tech Lead, not the PO. Otherwise record from the JSON: `duration`, `board`, `residual_db_median`, `residual_db_p95`, `thresholds`, the number of candidates, and the wall time.
3. **Coarse sweep for kickoffs.** On a pitch-side phone video, the kickoff that follows a goal is the most reliable visible sign. Sample one frame every 30 s over the whole match. Use one input seek per frame, never a full decode:
   `for t in $(seq 0 30 2310); do ffmpeg -nostdin -loglevel error -ss $t -i "$JOB/input" -frames:v 1 -vf scale=480:-2 -y /tmp/r010-sweep/$(printf '%04d' $t).jpg; done`
   That is 78 JPEGs. Read them, along with the 3 diagnose JPEGs per candidate (`<mmss>_-5.jpg`, `_+0.jpg`, `_+30.jpg`). Mark each frame showing players lined up in their own halves with the ball on the centre spot (a kickoff/restart).
4. **Pin each goal.** A restart is a goal kickoff unless it is the match start (about 00:00) or the restart after half-time (teams have switched ends, or a long break precedes it). For each goal kickoff at time K, sample frames every 2 s over [K-120, K] at width 960 into `/tmp/r010-goal-<K>/` (`ffmpeg -ss` input seeks again). Find the ball-in-net (or keeper picking the ball out) frame G and confirm the celebration and walk-back after it. A celebration plus walk-back with no visible kickoff (e.g. the camera panned away) also counts as a goal. Record the exact frame file names that show G, the celebration, and the kickoff.
5. **Pick 2-3 non-goal rows.** Pick 2 or 3 diagnose candidates whose frames clearly show something else: a shot saved by the keeper → `save`; a near miss or attack → `chance`; anything else watchable → `other`. Spans are the visible action, 8-16 s.
6. **Write the case folder.**
   ```bash
   mkdir -p "$CASE"
   ln -sfn "$JOB/input" "$CASE/IMG_3314.mov"
   ```
   Write `$CASE/labels.csv` with the header `start,end,type`, then one row per goal, then the 2-3 non-goal rows, all in time order. A goal row runs from **G-8 s to G+8 s** (16 s; whole seconds, floor/ceil to mm:ss). That covers the shot build-up through the start of the celebration, mirrors the synthetic phone labels (16-s goal spans), and fits inside the T-058 goal clip (roar onset - GOAL_BEFORE 12 s ... roar end + GOAL_AFTER 10 s). Then run `git -C "$MAIN" check-ignore -q "$CASE/labels.csv" && echo ignored` (must print `ignored`).
7. **Baseline eval.** List `$MAIN/data/eval` first. Then run `/usr/bin/time -p python -m sportscut eval "$MAIN/data/eval" --json > /tmp/r010-eval.json`. If other cases exist besides IMG_3314, quote the whole JSON and also the IMG_3314 `per_match` entry. Record `per_event.goal.precision/recall/f1`, `goal_coverage`, f1/precision/recall, and the wall time.
8. **Features table.** Using a throwaway script in /tmp (never committed), match each goal label to the diagnose candidate whose [start,end] overlaps [G-8, G+8]. If none overlaps, use the candidate with the nearest `peak_t` within 30 s; if none is that close, record `no candidate`. For each goal, record that candidate's `peak_mmss`, `peak_z`, `roar_run_s`, `max_residual_db`, `voice_share`, `board`, `event` and `goal_reject`. For all **other** candidates, record the count and min/median/max of `peak_z`, `roar_run_s`, `max_residual_db` and `voice_share`, plus the match `residual_db_median` and `residual_db_p95`.
9. **Footage facts.** From the frames and the audio features, record:
   - (a) crowd cheering, or only players/bench voices: a few figures on the touchline in frames, plus voice_share and max_residual_db at goals;
   - (b) scoreboard (diagnose `board` plus frames), a long whistle after goals (audible or not detectable; whistle detection is not re-run), or neither;
   - (c) fixed camera or one that follows play: compare the sweep frames' framing.
10. **No-goal path.** If no goal can be seen in any frame (step 3/4 sweep and the candidate frames), do not write goal rows and do not run the eval. Append one line `T-062 (R-010): no visible goal` with the footage facts and the compact diagnose candidate list (`peak_mmss peak_z roar_run_s max_residual_db voice_share goal_reject` per candidate). Then stop. Only in this case may the goal check ask the PO the single question: which listed candidate times are goals.
11. **Append to DECISIONS.md.** Use the existing style `- 2026-11-29 T-062 (R-010): ...`, append-only, at most 8 new lines:
    - L1 `footage facts:` (a), (b), (c).
    - L2 `goal labels:` per goal `G=mm:ss (kickoff mm:ss) frames: <files>`, and the non-goal rows with their frame files.
    - L3 `labels.csv:` the exact rows, `;`-separated.
    - L4 `goal features vs others:` the step-8 table, the residual median/p95, the thresholds, the candidate count and the diagnose wall time.
    - L5 `IMG_3314 real eval baseline: <exact JSON from /tmp/r010-eval.json, one line>` with the eval wall time before the colon.
    - L6 `labels are team-made from frames, provisional` (until the PO corrects them in the preview page).
    
    No new line may contain the substrings `eval after T-0`, `phone eval baseline` or `broadcast eval after`, because tests pin those prefixes.
12. **Verify.** Run `stat ... > /tmp/r010-stat-after.txt && diff /tmp/r010-stat-before.txt /tmp/r010-stat-after.txt` (no output). Then check: `git status --porcelain` lists only `docs/superpowers/DECISIONS.md`; `git diff docs/superpowers/DECISIONS.md | grep '^-[^-]'` prints nothing; `python -m pytest -q` passes (quote the summary line; the DECISIONS pins in test_t055/057/058/059/061 must still hold).

## Assumptions

- 38:36 may be one half or a whole match with a short break. Restarts after the opening kickoff and after half-time are not goals.
- On a phone video at 480 px the net may be unreadable. The 960-px, 2-s pinning around a kickoff is the tie-breaker, and the kickoff plus walk-back sequence is accepted as proof of a goal even when the ball crossing the line is not visible. In that case G is the last frame before the celebration starts, and the line says `G inferred from celebration`.
- The worktree code equals main after T-061, so running from the worktree measures main.

## Test plan

- No new pytest tests or scripts. This is review evidence (T-055/T-057/T-059/T-060 rule).
- Review check 1: `git status --porcelain` and `git diff --numstat` show DECISIONS.md only, with additions <= 8 and deletions 0.
- Review check 2: the stat diff of the job folder is empty.
- Review check 3: `ls -l $MAIN/data/eval/IMG_3314` shows labels.csv and the symlink IMG_3314.mov -> job input. load_labels parses it. check-ignore confirms it is ignored.
- Review check 4: the Tech Lead opens the frame files named in the 'goal labels' line (Read the JPEGs) and confirms each shows the ball in the net, a celebration or the kickoff at the stated time.
- Review check 5: re-run `python -m sportscut eval $MAIN/data/eval --json` and compare it byte-for-byte with the baseline line.
- Review check 6: spot-check two feature-table values against /tmp/r010-diag.json with `python -c 'import json;...'`.
- Regression: `python -m pytest -q` passes; quote the summary line.

## Deviations

- No centre kickoff appears anywhere in this casual small-sided game: restarts after the goal are taken by the conceding keeper. So step 4's "[K-120, K] before a kickoff" pinning had no K. The developer added a 10-s cropped sweep (232 frames, /tmp/r010-sweep10), then pinned 2-s windows (960 px) around the loudest diagnose candidates and the sweep's suspicious frames. The windows are /tmp/r010-goal-<window end s>/, e.g. /tmp/r010-goal-0618 covers 558-618 s. Full-res crops of the near goal (`crop_<s>.jpg`, 0.25-1 s steps) were added to the same folders as evidence. The goal is labelled under the plan's "G inferred from celebration" rule.
- Viewing aid: the agent could only read images inside the worktree. So contact sheets were copied temporarily into the git-ignored `data/r010-view/` of the worktree and deleted before finishing. Nothing was committed or staged.
- Line count: the PM's 8 T-062 decision lines were already uncommitted in DECISIONS.md when the task started. The developer appended 6 result lines (L1-L4, L5 baseline, L6 provisional note), so `git diff --numstat` shows 14 added / 0 removed. The task's own additions stay within the 8-line cap. `git status` also lists the PM's INDEX.md, spec and plan files, which were present before the task started.
