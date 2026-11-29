# T-059: Accept a roar-only goal only when the sound is voices, not wind or mic handling

Request R-010. Request design: `docs/superpowers/specs/2026-11-28-r-010-t-i-test-upload-video-b-design.md`. Plan: `docs/superpowers/plans/2026-11-28-t-059-accept-a-roar-only-goal-only.md`.

## Product Owner request

Tôi đã test upload video bóng đá của chúng tôi lên trong source, hiện tại phần cắt các đoạn highlight vẫn không chính xác nhất là phần bàn thắng. Kiểm tra và fix bug nếu có

## Goal

Without a trusted scoreboard, any 6 s+ loud sound becomes a priority-5 goal. On phone footage that includes wind gusts and handling noise, which are low-frequency and broadband, so they become false goals. A roar-only goal ('sustained roar' path) now also needs at least 50% of its power inside 300-3000 Hz over the roar run. Reuse the Hann band-share maths from audio_cues and move the shared helper into a module both can import, so there is no scoreboard<->audio_cues import cycle. A segment that fails the check stays 'other'. This changes T-013's out-of-scope note about restricting the roar to the crowd band. Gate: on eval_phone the wind distractors are not goals, goal precision >= 0.8 and goal recall >= 0.9; the broadcast eval is identical. The PR quotes both JSONs. Assumption: the 300-3000 Hz / 50% threshold is tuned on the synthetic set only and must be retuned when the PO adds data/eval labels.

## Acceptance criteria

- AC1 `sportscut/events/spectrum.py` defines WINDOW == 1600, CHUNK == 600 and `band_share`. `audio_cues.band_share is spectrum.band_share`, `audio_cues.WINDOW == 1600`, `audio_cues.CHUNK == 600`, and audio_cues.py contains no `def band_share`. spectrum.py imports no `sportscut.events` module (AST check). In a fresh interpreter, `python -c "import sys, sportscut.events.scoreboard; assert 'sportscut.events.audio_cues' not in sys.modules"` exits 0. test_audio_cues, test_t014_acceptance and test_incidents pass unedited.
- AC2 `scoreboard.VOICE_LOW == 300.0`, `VOICE_HIGH == 3000.0`, `VOICE_SHARE == 0.5`. `scoreboard.voice_share(samples, left, right)` equals the mean of `spectrum.band_share(samples[left*16000:right*16000], 300, 3000)` (np.isclose). On 20 s of 16 kHz float32 audio: a 1000 Hz sine (amp 0.1) gives >= 0.99 over (5, 15), a 100 Hz sine gives <= 0.01, seeded white noise (std 0.1) gives a value in [0.25, 0.45], zeros give 0.0, and left >= right gives 0.0.
- AC3 With residual = np.zeros(60), residual[20:30] = 10.0, S = Segment(18, 30, 5.0, 'r') and changes=None: `match_goals([S], residual, None, 60, samples=a)` returns [Segment(18, 30, 5.0, 'r; sustained roar 10s', 'goal', 0.4)] when `a` is a 1000 Hz sine over seconds 20-30, and [S] unchanged (event 'other') when `a` is a 100 Hz sine or white noise there.
- AC4 With `scoreboard.voice_share` monkeypatched, a return of 0.5 tags the goal and 0.4999 leaves 'other'. It is called exactly once per qualified segment with (the same samples object, 20, 30). It is never called for a run < 6 s, for a non-'other' segment, or when `changes` is a list: board-matched and board-only outputs are equal with and without samples. `samples` is keyword-only with default None. samples=None gives the pre-T-059 output, and the existing match_goals/roar tests pass unedited.
- AC5 `tag_goals(video, segments, min_len, max_len)` calls extract_audio once and passes that same object to loudness_residual and as `match_goals(..., samples=<same object>)`. The call order probe_duration -> extract_audio -> board_changes is unchanged, and the result is `shape_goals(match_goals(...), residual, duration, min_len, max_len)`. This is checked with monkeypatched spies.
- AC6 On the built phone set, for each case, `scoreboard.voice_share(extract_audio(video), ceil(t0), floor(t0+d))` is >= 0.8 for every goal cheer and <= 0.2 for the gust.
- AC7 Phone gate: for each case, no 'goal' segment from `tag_goals(video, detect.find_highlights(video, top=None))` strictly overlaps the gust interval [g0, g0+d], and every goal label overlaps a 'goal' segment. `python -m sportscut eval <phone set> --json` has per_event.goal.precision >= 0.8 and per_event.goal.recall >= 0.9. f1, precision, recall, precision_at_5 and goal_coverage are each >= the README 'Kết quả sau T-058:' block.
- AC8 Broadcast gate: for every case in tests/fixtures/eval, the `tag_goals(video, detect.find_highlights(video, top=None))` output is equal when `scoreboard.voice_share` is monkeypatched to return 0.0. The live broadcast eval JSON is byte-identical to the base output quoted in the PR and equals the suffix of the DECISIONS line containing 'T-059 (R-010): broadcast eval after T-059'.
- AC9 The README phone section has the T-059 paragraph (it contains '300–3000 Hz', '50%' and 'data/eval/'), then a line exactly 'Kết quả sau T-059:', a blank line, and a ```json block equal to the live phone eval line. It comes after the 'Kết quả sau T-058:' block and before '## Theo dõi cầu thủ: xuất video tổng hợp (player)', and the earlier blocks are unchanged. DECISIONS.md has exactly one line containing 'T-059 (R-010): phone eval after T-059', and it ends with that JSON.
- AC10 The T-013 design spec has exactly one line starting 'Updated by T-059:' that mentions 'voice_share', '300-3000 Hz' and 'crowd frequency band'. It sits directly before the 'Updated by T-057:' line, and the last three lines are still 'Updated by T-057:', 'Updated by T-058:', 'Updated by T-055:'.
- AC11 `python -m pytest -q` passes. The only edits to existing tests are E1-E5 from the spec. `PATH=/nonexistent python -m pytest -q` shows no new failures compared with the base.

## Out of scope

- Applying the voice check to board-matched (0.9) or board-only (0.6) goals, or to saves/red cards/controversy
- Changing ROAR_DB, ROAR_SEC, loudness_residual, find_highlights candidates or their windows
- Any change to T-057 plausibility or T-058 shape_goals/_roar_bounds logic
- Telling booing from cheering, chant classification, or any ML/voice-activity model
- Moving _band_power, or changing incidents.py to import from spectrum
- Adding the voice share to the reason text, the manifest or the UI
- Editing the eval fixtures, builders or committed labels.json; retuning 300-3000 Hz / 0.5 on the PO's real video (no labels yet)
- Changes to pipeline.run, evaluate.py, ranking, export, the API/web layer or the vertical renderer
- Adding 'Updated by T-059' notes to the T-014/T-015 specs (band_share behaviour is unchanged; only its module moved)

## Decisions

- T-059 (R-010): T-059 restarts from main @ 65671d2, which contains T-057 (plausible_board) and T-058 (_roar_bounds, shape_goals). `_roar_bounds` is reused unchanged and tag_goals still ends with shape_goals.
- T-059 (R-010): `band_share`, `WINDOW` and `CHUNK` move verbatim to the new `sportscut/events/spectrum.py`, which imports only numpy and sportscut.media. audio_cues re-imports the three names, so audio_cues.band_share/WINDOW/CHUNK and incidents.py keep working. scoreboard imports from spectrum, so there is no scoreboard<->audio_cues cycle. `_band_power` stays in audio_cues.
- T-059 (R-010): `scoreboard.voice_share(samples, left, right)` is the mean of `band_share(samples[left*SAMPLE_RATE:right*SAMPLE_RATE], 300, 3000)` over the 0.1 s windows of the roar-run seconds [left, right) from `_roar_bounds`, and 0.0 when there are no windows.
- T-059 (R-010): VOICE_LOW = 300.0, VOICE_HIGH = 3000.0, VOICE_SHARE = 0.5, inclusive. They are tuned on the synthetic phone set only (cheer ~0.98, gust ~0.04, white noise ~0.34) and must be retuned when the PO adds labels in data/eval/.
- T-059 (R-010): `match_goals` gains a keyword-only `samples: np.ndarray | None = None`. The voice check runs only in the changes-is-None branch and only when samples is given. It goes through the module-global voice_share, at most once per qualified segment. A rejected segment is returned unchanged. samples=None keeps the old rule.
- T-059 (R-010): `tag_goals` decodes the audio once and passes the same array to loudness_residual and to match_goals(..., samples=samples). The signature and the probe_duration -> extract_audio -> board_changes order are unchanged (T-056 cache, T-057 contract).
- T-059 (R-010): This reverses T-013's out-of-scope note 'Restricting the roar to the crowd frequency band' for the roar-only path. The T-013 spec gets an 'Updated by T-059:' line inserted directly before its 'Updated by T-057:' line, so the pinned last three lines (T-057, T-058, T-055) and their tests stay untouched.
- T-059 (R-010): Gates: on the phone set no goal overlaps a wind gust, goal precision >= 0.8, goal recall >= 0.9, and f1/precision/recall/precision_at_5/goal_coverage are >= the 'Kết quả sau T-058:' block. The broadcast eval JSON is byte-identical to the base. A drop in phone per_event.other.precision (the gust is now an unlabeled 'other') is expected and is not a gate. If a gate fails, the Developer stops and reports instead of tuning.
- T-059 (R-010): Allowed existing-test edits, which follow the intended change: E1 the test_t055 live phone pin moves to the T-059 block; E2 the test_t058 ac10 T-058 block is checked against its DECISIONS line and must be followed only by the T-059 block; E3 the phone precision_at_5 pin in test_t057/test_t058 may change only to a higher live value; E4 the fake match_goals in test_t058/test_goal_windows gains **kwargs; E5 'sportscut/events/audio_cues.py' is removed from test_t015 test_ac16 FORBIDDEN (a per-task scope rule cannot freeze a file for later tasks, the same move as T-044 for media.py). Any other failing test means stop and report.
- T-059 (R-010): The phone result goes into README as 'Kết quả sau T-059:' after the T-058 block, and into DECISIONS as 'phone eval after T-059'. The broadcast JSON goes into DECISIONS as 'broadcast eval after T-059'.
- T-059 (R-010): The Tech Lead's re-run of `sportscut cut` on the PO's local job input (/tmp/r010-t059: goal-clip count, reasons, wall time vs the previous R-010 run) is review evidence logged in DECISIONS.md, never a pytest test.
- T-059 (R-010): Budget is < 300 changed lines outside docs/superpowers, Developer tests <= 120 lines and Tester tests <= 150. Scope is checked with git in review, with no new git-diff pytest (T-052 rule).
- Tech Lead (dev_blocked): 2026-11-28 T-059 (R-010) Tech Lead (dev_blocked, round 1): the Developer was right to stop. office/T-059 was cut at fedde1c (T-055), before T-057 (2c25c8e, #67) merged, and I confirmed it: main is not an ancestor of HEAD, plausible_board exists on main and not in the worktree. This is a base problem, not a code problem. I restart T-059 from the latest main after T-058 merges, because T-058 changes the same files (scoreboard.py, README phone section, DECISIONS, T-013 spec, test_t055/test_t057) and running them one after the other avoids a rebase conflict. The spec stays as written.

## Existing specs this task changes

- `docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md`
- `docs/superpowers/specs/2026-11-23-t-014-tag-saves-using-whistle-detection-and-design.md`
- `docs/superpowers/specs/2026-11-23-t-015-tag-red-cards-and-controversial-incidents-design.md`
- `docs/superpowers/specs/2026-11-28-t-055-add-a-phone-pitch-side-goal-design.md`
- `docs/superpowers/specs/2026-11-28-t-056-decode-the-audio-and-the-top-design.md`
- `docs/superpowers/specs/2026-11-28-t-057-ignore-a-top-band-scoreboard-that-design.md`
- `docs/superpowers/specs/2026-11-28-t-058-cut-each-goal-as-one-clip-design.md`
