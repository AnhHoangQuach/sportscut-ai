# Plan T-061: T-061: Add `sportscut diagnose VIDEO --json [--frames DIR]` that lists the goal-rule features of every audio candidate

Design: `docs/superpowers/specs/2026-11-29-t-061-t-061-add-sportscut-diagnose-video-design.md`.

## Implementation plan

# T-061 (R-010): `sportscut diagnose VIDEO --json [--frames DIR]`

## Context
T-060 ran the merged pipeline on the PO's real match IMG_3314 (38:36). It found 0 goals: all 10 clips are 'other' (audio peak z=5.4..7.1). The goal rule in `sportscut/events/scoreboard.py` was tuned on synthetic data. The T-060 decision says it is retuned only once real labels exist. This task adds a read-only diagnostics command. It lists the goal-rule features of **every** audio candidate, so that T-062 (Tech Lead, review evidence) can label the real goals from frames and T-063 can tune against real numbers. This task does not change detection behaviour, and no existing spec text changes.

The code it builds on:
- `detect.find_highlights(video, top=None, min_len, max_len)` returns the audio candidates (`Segment.score` = z).
- `detect.loudness_residual(samples)` returns the per-second dB above the rolling baseline.
- `scoreboard.tag_goals` → `incidents.tag_incidents` → `audio_cues.tag_saves` is the chain `pipeline.run` uses before `select_segments`.
- `media.extract_audio` / `media.sample_top_band` are cached per file (T-056).
- `scoreboard._roar_bounds`, `scoreboard.roar` and `scoreboard.voice_share` are the goal-rule helpers. `ROAR_DB`, `ROAR_SEC` and `VOICE_SHARE` are its thresholds.
- `scoreboard.find_box`, `score_changes` and `plausible_board` are the board checks.

## Design

### 1. `sportscut/pipeline.py` (pure refactor)
Add:
```python
def tag_events(video, candidates: list[Segment], min_len: float = 10, max_len: float = 30) -> list[Segment]:
    """tag_goals -> tag_incidents -> tag_saves, exactly as run() applies them before select_segments."""
    tagged = tag_goals(video, candidates, min_len=min_len, max_len=max_len)
    return tag_saves(video, tag_incidents(video, tagged))
```
In `run()`, replace the three tag lines with `candidates = tag_events(video, candidates, min_len, max_len)`. Nothing else in `run` changes: not the order of checks, not the error wrapping, not the arguments.

### 2. `sportscut/diagnose.py` (new, about 110 lines)
Import the module itself: `from sportscut.events import scoreboard`. Read thresholds at call time as `scoreboard.ROAR_DB`, `scoreboard.ROAR_SEC` and `scoreboard.VOICE_SHARE`. Never assign or `from`-import them, so a monkeypatch of the module changes the behaviour.

```python
OFFSETS = ((-5, "-5"), (0, "+0"), (30, "+30"))
FRAME_W = 480

def mmss(seconds: float) -> str      # floor; f"{m:02d}:{s:02d}"; minutes may exceed 59 (T-060 rule)
def board_status(frames: np.ndarray) -> str
    # find_box None -> 'none'; else plausible_board(frames, box, score_changes(frames, box)) ? 'plausible' : 'implausible'
def features(residual: np.ndarray, samples: np.ndarray, start: float, end: float) -> dict
    # peak_t, run = scoreboard.roar(residual, start, end)
    # _p, left, right = scoreboard._roar_bounds(residual, start, end)
    # max_residual_db = float(residual[int(peak_t)]) if floor(start) < min(len(residual), ceil(end)) else None
    # voice_share = scoreboard.voice_share(samples, left, right)   (0.0 when left == right)
    # returns {peak_t, roar_run_s: run, max_residual_db, voice_share, left, right}
def goal_reject(feat: dict, board: str, event: str) -> str | None
def write_frames(video, peak_t: float, duration: float, out_dir: Path) -> list[str]
def diagnose(video, frames_dir=None, min_len: float = 10, max_len: float = 30) -> dict
```

**`goal_reject` order** (the first match wins):
1. `event == 'goal'` → `None`
2. `max_residual_db is None or max_residual_db < scoreboard.ROAR_DB` → `'no_peak>=ROAR_DB'`
3. `roar_run_s < scoreboard.ROAR_SEC` → `'roar_run<ROAR_SEC'`
4. `board == 'plausible'` → `'event:controversy'` if `event == 'controversy'`, else `'no_board_change'`
5. `voice_share < scoreboard.VOICE_SHARE` → `'voice_share<VOICE_SHARE'`
6. otherwise → `f'event:{event}'` (a safety net that should not be reached)

**`diagnose(video, ...)`**:
1. `media.require_ffmpeg()`. If `not media.has_audio(video)`, raise `ValueError(f"no audio stream in {video}")`.
2. `duration = media.probe_duration(video)`.
3. `samples = media.extract_audio(video)` and `residual = detect.loudness_residual(samples)` (the audio is cached).
4. `raw = detect.find_highlights(video, top=None, min_len=min_len, max_len=max_len)`.
5. `final = pipeline.tag_events(video, raw, min_len, max_len)`.
6. `board = board_status(media.sample_top_band(video))` (the band is cached).
7. For each raw candidate, sorted by start:
   - compute `feat = features(...)`;
   - set `span = (min(start, left), max(end, right))` if `right > left`, else `(start, end)`;
   - `match` = the final segment with the largest positive overlap with `span` (ties: the earliest start). If nothing overlaps, use event 'other', confidence 0.0 and the candidate's own start/end as the clip;
   - build the candidate object below. With `frames_dir`, add `"frames": write_frames(...)`.
8. Return the top-level object.

**`write_frames`**:
- `out_dir.mkdir(parents=True, exist_ok=True)`.
- For each `(offset, label)` in `OFFSETS`: `t = min(max(peak_t + offset, 0.0), max(duration - 0.5, 0.0))`, and the name is `f"{mmss(peak_t).replace(':', '')}_{label}.jpg"` (for example `0205_-5.jpg`, `0205_+0.jpg`, `0205_+30.jpg`).
- Run `subprocess.run([media.find_tool('ffmpeg'), '-v', 'error', '-nostdin', '-y', '-ss', f'{t:.3f}', '-i', str(video), '-frames:v', '1', '-vf', f'scale={FRAME_W}:-2', '-q:v', '3', str(dest)], capture_output=True, check=False)`.
- If the return code is non-zero, raise `media.MediaError(f"ffmpeg failed for {video}: {media._failure_detail(...)}")`.
- Return the 3 names in OFFSETS order.
- These are input seeks only: one frame per call, never a full decode.

### 3. JSON format
All floats are rounded to 2 decimals, except `voice_share`, which is rounded to 3.
```json
{"video": "<path as given>", "duration_s": 2316.7, "duration": "38:36", "board": "none",
 "residual_db_median": 0.0, "residual_db_p95": 3.1,
 "thresholds": {"ROAR_DB": 6.0, "ROAR_SEC": 6, "VOICE_SHARE": 0.5},
 "candidates": [
  {"start": 113.5, "end": 125.5, "start_mmss": "01:53", "end_mmss": "02:05",
   "peak_t": 121.5, "peak_mmss": "02:01", "peak_z": 9.3,
   "roar_run_s": 7, "max_residual_db": 12.1, "voice_share": 0.91, "board": "none",
   "event": "goal", "confidence": 0.4, "clip_start": 108.0, "clip_end": 130.0,
   "goal_reject": null, "frames": ["0201_-5.jpg", "0201_+0.jpg", "0201_+30.jpg"]}]}
```
- `residual_db_median` = `np.median(residual)` and `residual_db_p95` = `np.percentile(residual, 95)`. Both are `null` when the residual is empty.
- `thresholds` holds the live values of the scoreboard module attributes.
- `frames` is present only with `--frames`.

### 4. `sportscut/cli.py`
- Add the subparser: `diagnose_parser = subparsers.add_parser('diagnose', help='list the goal-rule features of every audio candidate')`, with the positional `video`, `--json` (store_true) and `--frames DIR` (default None, help 'also write 3 JPEGs (width 480) per candidate: peak-5 s, peak, peak+30 s').
- Dispatch block, placed before the final detect fallthrough: call `diagnose.diagnose(args.video, frames_dir=args.frames)` and print `json.dumps(report)` with `--json`, or `json.dumps(report, indent=2)` without it.
- On `(ValueError, OSError, MediaError)`, print `sportscut diagnose: error: <msg>` to stderr and return 1.
- No `cut_parser` line changes.

## Files
- `sportscut/diagnose.py` (new)
- `sportscut/pipeline.py` (`tag_events` refactor)
- `sportscut/cli.py`
- `tests/test_diagnose.py` (Developer, <= 120 lines)
- `tests/test_t061_acceptance.py` (Tester, <= 150 lines)
- `docs/superpowers/DECISIONS.md` (append the T-061 eval lines)

The budget is < 300 changed lines outside docs/superpowers.

## Steps (test first)
1. Unit tests in `tests/test_diagnose.py` for `mmss`, `goal_reject` (all branches, using small hand-made feature dicts) and `features` (a synthetic residual with a 3 s run at +8 dB, and one with no second >= 6 dB). Run them and watch them fail (ImportError). Write `mmss`, `features` and `goal_reject`, then run them again until they pass.
2. Test `board_status` by monkeypatching `scoreboard.find_box`, `score_changes` and `plausible_board` to return None, a box with False, and a box with True. It fails, then you write it, then it passes.
3. Test `pipeline.tag_events` equals the evaluate chain on one phone fixture video (a list of equal Segments). Watch it fail, then add `tag_events` and switch `run()` to use it. `python -m pytest -q tests/test_pipeline.py tests/test_t056_acceptance.py` must still pass.
4. Integration test (module fixture: `build_all(tmp)` from `tests/fixtures/eval_phone/build.py`):
   - `diagnose(pitch_a video)` returns as many candidates as `find_highlights(top=None)`;
   - every candidate whose [start, end) overlaps a goal label has event 'goal' and goal_reject None;
   - the candidate whose peak_t lies in the gust span has 'voice_share<VOICE_SHARE';
   - the chance candidates have 'roar_run<ROAR_SEC'.
   Watch it fail, write `diagnose`, then watch it pass.
5. `--frames` test: 3 files per candidate with the exact names, each 480 px wide (`media.probe_size`). Write `write_frames`.
6. CLI test: `main(['diagnose', video, '--json'])` prints one JSON line with the top-level keys. A missing file gives exit 1 and 'sportscut diagnose: error:'. Write the CLI block.
7. Run the full suite and both evals, then append to DECISIONS.md: `- 2026-11-29 T-061 (R-010): broadcast eval after T-061: <json>` and `- 2026-11-29 T-061 (R-010): phone eval after T-061: <json>`. Both must equal the T-059 lines, and the PR quotes both.

## Verify
```
python -m pytest -q
python tests/fixtures/eval/build.py && python -m sportscut eval tests/fixtures/eval --json      # == 'broadcast eval after T-059' JSON
python tests/fixtures/eval_phone/build.py && python -m sportscut eval tests/fixtures/eval_phone --json   # == 'phone eval after T-059' JSON
python -m sportscut diagnose tests/fixtures/eval_phone/pitch_a/video.mp4 --json --frames /tmp/t061-frames
```

## Assumptions
- The phone fixtures have no plausible board (T-057/T-059), so a roar-only goal there needs a voiced roar.
- A goal clip from T-058 can absorb a neighbouring candidate. That candidate then shows event 'goal' and goal_reject null, and `clip_start`/`clip_end` show the clip it ended up in.
- `min_len`/`max_len` stay at the pipeline defaults 10/30, with no CLI option for them.

## Test plan

- tests/test_diagnose.py (Developer, <= 120 lines): mmss(0)=='00:00', mmss(2316.7)=='38:36', mmss(6000)=='100:00'
- tests/test_diagnose.py: features() on a synthetic residual (zeros with seconds 20..22 at +8 dB) gives roar_run_s 3 and max_residual_db 8; a residual with no second >= 6 dB gives roar_run_s 0 and voice_share 0.0
- tests/test_diagnose.py: goal_reject branch table (goal -> None, low peak, short run, plausible board + other / controversy, low voice, fallback); with monkeypatch.setattr(scoreboard, 'ROAR_SEC', 2), a 3 s run is no longer 'roar_run<ROAR_SEC'
- tests/test_diagnose.py: board_status with find_box, score_changes and plausible_board monkeypatched -> none / implausible / plausible
- tests/test_diagnose.py (module fixture build_all(tmp) from tests/fixtures/eval_phone/build.py): pipeline.tag_events equals the evaluate chain; diagnose on pitch_a: candidate count == find_highlights(top=None), goal-label candidates are 'goal' with goal_reject None, the gust candidate is 'voice_share<VOICE_SHARE', chance candidates are 'roar_run<ROAR_SEC'
- tests/test_diagnose.py: --frames writes 3 named JPEGs per candidate, 480 wide (media.probe_size); CLI main(['diagnose', v, '--json']) prints one parseable line; a missing file -> exit 1 with the error prefix
- tests/test_t061_acceptance.py (Tester, <= 150 lines, written from the ACs): AC3/AC4 on both pitch_a and pitch_b, AC7 ffmpeg-arg spy (-ss before -i, -frames:v 1, clamped times), AC8 single audio/band decode with caches reset (T-056 Spy), AC5 thresholds monkeypatch plus an ast check that diagnose.py neither assigns nor from-imports ROAR_DB/ROAR_SEC/VOICE_SHARE, AC10 no-audio/missing file exit 1, AC11 eval JSON equality against the 'after T-059' DECISIONS lines (videos built into tmp dirs)
- Tester confirms the tests can fail, e.g. by temporarily flipping goal_reject's branch order or making write_frames write 2 files in a scratch copy, then reverting

## Deviations
- `write_frames` does not call `subprocess.run` itself. The T-036 decision ("`sportscut.media` is the only module that calls ffmpeg/ffprobe") and five existing tests (test_media, T-018, T-021, T-022, T-027) allow only `media.py` and `events/incidents.py` to import subprocess. So the frame grab is a new `media.grab_frame(path, t, width, dest)` with the exact ffmpeg args from the design (`-y -ss <t> -i <video> -frames:v 1 -vf scale=480:-2 -q:v 3`). A missing file raises `media file not found: ...`; an ffmpeg failure raises `ffmpeg failed for <video>: ...`. `media.py` and `tests/test_media.py` (one test) are added to the touched files. It is still one input seek per frame and goes through `subprocess.run`, so the AC7 spy sees the same args.
- The phone fixtures' fence is found by `find_box` but rejected by `plausible_board`, so `board` there is `'implausible'`, not `'none'`. This matches the assumption above ("no plausible board").
