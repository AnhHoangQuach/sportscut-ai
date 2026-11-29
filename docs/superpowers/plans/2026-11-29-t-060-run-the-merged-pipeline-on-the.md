# Plan T-060: Run the merged pipeline on the PO's real match and record the goal clips, reasons and wall time (R-010 real-footage chec

Design: `docs/superpowers/specs/2026-11-29-t-060-run-the-merged-pipeline-on-the-design.md`.

## Implementation plan

# T-060: Run the merged pipeline on the PO's real match and record the goal clips, reasons and wall time (R-010 real-footage check)

## Context
R-010: the PO uploaded a phone-filmed match (job `370c35dc-0461-476b-ace9-86b279f9479e`, file `IMG_3314`, about 38.6 min, 4.1 GB, git-ignored under `sportscut-data/`). They reported that the goal clips were wrong. T-055 to T-059 changed several things: an eval with `top=None`, decoding once, the plausible-scoreboard check, one clip per goal, and the voice check. They were tuned only on the synthetic phone set. This task measures what current main does on the real file and compares it with the pre-T-056 baseline `fedde1c`. It records the result for the Tech Lead and lists the goal clips so the PO can check them against the match. This is **review evidence, not a pytest**. The T-055, T-056, T-057, T-058 and T-059 decisions all say that real-footage runs are logged in DECISIONS.md and never become tests. No production code changes.

## Files to change (only these two)
- `README.md`: append one block at the end of the section `### Kết quả đo video quay điện thoại (R-010)`. The block goes after the closing fence of the `Kết quả sau T-059:` JSON block and before `## Theo dõi cầu thủ: xuất video tổng hợp (player)`.
- `docs/superpowers/DECISIONS.md`: append one line (append-only).

Nothing else changes. No media is committed. Nothing under `sportscut-data/` is written.

## Steps

### 1. Snapshot the job folder (proves it stays read-only)
```bash
JOB=sportscut-data/jobs/370c35dc-0461-476b-ace9-86b279f9479e
stat -f '%m %z %N' $JOB/input $JOB/job.json $JOB/clips $JOB/clips/* > /tmp/r010-job-before.txt
```
(If `$JOB/clips/*` contains a subfolder, also list it with `ls -laR $JOB/clips >> /tmp/r010-job-before.txt`.)

### 2. Duration of the input
`ffprobe -v error -show_entries format=duration -of csv=p=0 $JOB/input` gives `duration_s`. Scale factor = `5400 / duration_s`. This equals `90/38.6` when `duration_s` is about 2316. Use the measured duration and write it down. If it differs from 38.6 min by more than 0.1 min, note that in the DECISIONS line.

### 3. 'After' run (current main, in the task worktree)
```bash
rm -rf /tmp/r010-after
/usr/bin/time -p python -m sportscut cut "$PWD/$JOB/input" /tmp/r010-after 2> /tmp/r010-after.time
```
The `real` line in the stderr file is the wall time. Use the default flags only, with no `--meta`, `--vertical` or `--voiceover`.

### 4. 'Before' run (fedde1c), without touching git state
Do not use `git checkout`, `git switch` or `git stash`. Export the tree read-only:
```bash
rm -rf /tmp/r010-base-src /tmp/r010-before && mkdir /tmp/r010-base-src
git archive fedde1c | tar -x -C /tmp/r010-base-src
cd /tmp/r010-base-src && /usr/bin/time -p env PYTHONPATH=/tmp/r010-base-src python -m sportscut cut "<absolute path to $JOB/input>" /tmp/r010-before 2> /tmp/r010-before.time; cd -
```
Check that the baseline code ran with `python -c 'import sportscut,sys;print(sportscut.__file__)'` from `/tmp/r010-base-src` with the same PYTHONPATH. It must print a path under `/tmp/r010-base-src`. If `git archive` or the run fails, do not work around it. Record `before: not run (<one-line reason>)` and continue.

### 5. Extract the fields (for each of after and before)
`highlights.json` is a JSON list of entries with `start`, `end`, `score`, `reason`, `file`, `event` and `event_confidence`. Use a throwaway snippet (do not commit it):
```bash
python - /tmp/r010-after/highlights.json <<'EOF'
import json, math, sys
segs = json.load(open(sys.argv[1]))
f = lambda t, up=False: '%02d:%02d' % divmod(math.ceil(t) if up else math.floor(t), 60)
goals = sorted((s for s in segs if s.get('event') == 'goal'), key=lambda s: s['start'])
print('segments', len(segs), 'goals', len(goals))
for s in goals:
    print(f(s['start']), f(s['end'], True), round(s['end'] - s['start'], 1), round(s['score'], 3), s.get('event_confidence'), s['reason'])
print('scoreboard_change', any('scoreboard change' in s['reason'] for s in goals))
print('overlap', any(a['start'] < b['end'] and b['start'] < a['end'] for i, a in enumerate(goals) for b in goals[i+1:]))
EOF
```
Format rules: start is floored to mm:ss and end is ceiled to mm:ss, so the printed window contains the clip. Minutes can exceed 59, for example `38:12`. Length is in seconds with 1 decimal. Overlap means `a.start < b.end and b.start < a.end`. Touching endpoints do not count as overlap.

### 6. Stop check (applies to the 'after' run only)
Stop and report to the Tech Lead, and do **not** tune any code or threshold, if any of these is true:
- (a) any goal reason contains `scoreboard change`
- (b) more than 6 goal segments
- (c) any two goal segments overlap
- (d) zero goal segments
- (e) the scaled 90-min wall time `real × 5400 / duration_s` is ≥ 600 s

On a stop, still append the DECISIONS line from step 7. End it with `STOP: <conditions hit>`. Do **not** add the README block, and report. The 'before' run is never a stop trigger.

### 7. DECISIONS.md (one appended line)
Format: `- 2026-11-29 T-060 (R-010): R-010 real-footage check (IMG_3314): duration <mm:ss>; after (main <short sha>): <N> segments, <G> goals [<start>–<end> <len>s score <s> conf <c> "<reason>"; ...], scoreboard change: <yes/no>, overlap: <yes/no>, wall <real>s, 90-min scaled <x>s; before (fedde1c): <same fields or 'not run (<reason>)'>; result: <PASS / STOP: ...>.`

The line must not contain the strings `phone eval after`, `broadcast eval after` or `phone eval baseline`, because existing tests look up DECISIONS lines by those strings.

### 8. README.md block (only when there is no stop)
Append at the end of the R-010 section. Constraints come from existing pins in test_t055, test_t058 and test_t059:
- The block must not contain the text `Kết quả sau T-0`, `Baseline đo trong T-055:` or a second `### Kết quả đo video quay điện thoại (R-010)`.
- It goes after the T-059 closing fence.
- Any code fence must come after that closing fence.

Content, in Vietnamese like the rest of the section:
1. The line `Kết quả trên video thật của PO (IMG_3314):`, then one sentence with the video length, the wall time and the scaled 90-min time.
2. A bullet list: one bullet per goal clip `mm:ss–mm:ss (<len> s, độ tin cậy <c>)`, plus the before count (`trước T-056/T-057: <G> clip bàn thắng`, or `chưa chạy`).
3. One sentence asking the PO to check each window against the match.
4. How to label real goals:
   - Make the folder `data/eval/<trận>/`, which is git-ignored.
   - Put exactly one video in it with a `.mp4`, `.mkv` or `.mov` extension. A symlink is fine, for example `ln -s ../../../sportscut-data/jobs/<job>/input data/eval/<trận>/video.mp4`. The job's `input` file has no extension, so the eval would skip it.
   - Add `labels.csv` with the header `start,end,type`. Each row is `mm:ss,mm:ss,goal`, or `mm:ss.s` for tenths. Other valid types are `save`, `red_card`, `controversy`, `chance`, `yellow_card`, `foul` and `other`.
   - A goal label should run from the build-up to the celebration.
   - Then run `python -m sportscut eval data/eval --json` and read `per_event.goal` and `goal_coverage`.

   Include a short ```csv example with the header and one goal row.

Keep the README block at 25 lines or fewer, and the whole diff under 60 changed lines.

### 9. Verify
```bash
stat -f '%m %z %N' $JOB/input $JOB/job.json $JOB/clips $JOB/clips/* | diff - /tmp/r010-job-before.txt   # no output
git status --porcelain            # only README.md and docs/superpowers/DECISIONS.md
python -m pytest -q               # quote the summary line
python tests/fixtures/eval/build.py && python -m sportscut eval tests/fixtures/eval --json > /tmp/bc.json
python tests/fixtures/eval_phone/build.py && python -m sportscut eval tests/fixtures/eval_phone --json > /tmp/ph.json
python - <<'EOF'
import json
d = open('docs/superpowers/DECISIONS.md', encoding='utf-8').read().splitlines()
for tag, f in (('T-059 (R-010): broadcast eval after T-059', '/tmp/bc.json'), ('T-059 (R-010): phone eval after T-059', '/tmp/ph.json')):
    (line,) = [l for l in d if tag in l]
    assert json.loads(line[line.index('{'):]) == json.load(open(f)), tag
print('eval unchanged')
EOF
```

## Assumptions
- 'Scaled to 90 min' uses the ffprobe duration rather than the hard-coded 38.6, which is about the same number. That keeps the arithmetic honest if the real length differs slightly.
- `git archive` into /tmp counts as the 'stash-free checkout'. It does not change HEAD, the branch, the index or the worktree.
- Clip windows are shown as floor(start)–ceil(end), so the PO's window always contains the clip.
- On a stop, the measurement itself is still worth keeping, so the DECISIONS line is written. The README block is not, so the PO does not get a clip list the Tech Lead hasn't accepted.

## Test plan

- No new pytest. Per the T-055/T-057/T-058/T-059 decisions, the real-footage run is review evidence and is never a pytest; the 4 GB input must not be referenced by tests.
- Tester: re-run the step-5 extraction snippet on /tmp/r010-after/highlights.json (and /tmp/r010-before when present), compare it field by field with the DECISIONS line and the README bullet list (AC3, AC4, AC6), and recompute the scaled time from the recorded real time and the ffprobe duration.
- Tester: check the stop rule by hand against the extracted fields. If any condition holds, the line must say STOP and README must be unchanged (AC5).
- Tester: run the stat diff against /tmp/r010-job-before.txt, `git status --porcelain` and `git diff --stat` (AC1, AC2).
- Tester: run `python -m pytest -q` and the step-9 eval comparison script, and quote both outputs (AC7, AC8).

## Deviations
- `sportscut cut` needs `--out` (`cut: error: the following arguments are required: --out`), so steps 3 and 4 used `cut <input> --out /tmp/r010-after` and `--out /tmp/r010-before`. There are still no other flags.
- The job folder is in the main checkout (`../../sportscut-ai/sportscut-data/jobs/...`), not in the task worktree. It was only read.
- The after run returned zero goal segments, so stop condition (d) applies. The DECISIONS line ends `STOP: (d) zero goal segments` and README.md is left unchanged (step 6).
