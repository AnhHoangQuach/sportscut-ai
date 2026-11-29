"""Goal-rule features of every audio candidate (T-061, R-010): read-only diagnostics."""
import math
from pathlib import Path

import numpy as np

from sportscut import detect, media, pipeline
from sportscut.events import scoreboard

OFFSETS = ((-5, "-5"), (0, "+0"), (30, "+30"))
FRAME_W = 480


def mmss(seconds: float) -> str:
    total = math.floor(seconds)
    return f"{total // 60:02d}:{total % 60:02d}"


def board_status(frames: np.ndarray) -> str:
    box = scoreboard.find_box(frames)
    if box is None:
        return "none"
    plausible = scoreboard.plausible_board(frames, box, scoreboard.score_changes(frames, box))
    return "plausible" if plausible else "implausible"


def features(residual: np.ndarray, samples: np.ndarray, start: float, end: float) -> dict:
    peak_t, run = scoreboard.roar(residual, start, end)
    _peak, left, right = scoreboard._roar_bounds(residual, start, end)
    has_second = math.floor(max(start, 0)) < min(len(residual), math.ceil(end))
    max_db = float(residual[int(peak_t)]) if has_second else None
    return {"peak_t": peak_t, "roar_run_s": run, "max_residual_db": max_db,
            "voice_share": scoreboard.voice_share(samples, left, right), "left": left, "right": right}


def goal_reject(feat: dict, board: str, event: str) -> str | None:
    if event == "goal":
        return None
    if feat["max_residual_db"] is None or feat["max_residual_db"] < scoreboard.ROAR_DB:
        return "no_peak>=ROAR_DB"
    if feat["roar_run_s"] < scoreboard.ROAR_SEC:
        return "roar_run<ROAR_SEC"
    if board == "plausible":
        return "event:controversy" if event == "controversy" else "no_board_change"
    if feat["voice_share"] < scoreboard.VOICE_SHARE:
        return "voice_share<VOICE_SHARE"
    return f"event:{event}"


def write_frames(video, peak_t: float, duration: float, out_dir: Path) -> list[str]:
    """One input seek (-ss before -i) per frame; the video is never decoded in full."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = []
    for offset, label in OFFSETS:
        t = min(max(peak_t + offset, 0.0), max(duration - 0.5, 0.0))
        name = f"{mmss(peak_t).replace(':', '')}_{label}.jpg"
        media.grab_frame(video, t, FRAME_W, out_dir / name)
        names.append(name)
    return names


def _match(final: list, span: tuple[float, float]):
    best, best_overlap = None, 0.0
    for segment in sorted(final, key=lambda s: (s.start, s.end)):
        overlap = min(span[1], segment.end) - max(span[0], segment.start)
        if overlap > best_overlap:
            best, best_overlap = segment, overlap
    return best


def _r(value, digits=2):
    return None if value is None else round(float(value), digits)


def diagnose(video, frames_dir=None, min_len: float = 10, max_len: float = 30) -> dict:
    media.require_ffmpeg()
    if not media.has_audio(video):
        raise ValueError(f"no audio stream in {video}")
    duration = media.probe_duration(video)
    samples = media.extract_audio(video)
    residual = detect.loudness_residual(samples)
    raw = detect.find_highlights(video, top=None, min_len=min_len, max_len=max_len)
    final = pipeline.tag_events(video, raw, min_len, max_len)
    board = board_status(media.sample_top_band(video))
    candidates = []
    for seg in sorted(raw, key=lambda s: (s.start, s.end)):
        feat = features(residual, samples, seg.start, seg.end)
        left, right = feat["left"], feat["right"]
        span = (min(seg.start, left), max(seg.end, right)) if right > left else (seg.start, seg.end)
        match = _match(final, span)
        event, conf = (match.event, match.event_confidence) if match else ("other", 0.0)
        clip = (match.start, match.end) if match else (seg.start, seg.end)
        item = {
            "start": _r(seg.start), "end": _r(seg.end),
            "start_mmss": mmss(seg.start), "end_mmss": mmss(seg.end),
            "peak_t": _r(feat["peak_t"]), "peak_mmss": mmss(feat["peak_t"]), "peak_z": _r(seg.score),
            "roar_run_s": feat["roar_run_s"], "max_residual_db": _r(feat["max_residual_db"]),
            "voice_share": _r(feat["voice_share"], 3), "board": board,
            "event": event, "confidence": _r(conf), "clip_start": _r(clip[0]), "clip_end": _r(clip[1]),
            "goal_reject": goal_reject(feat, board, event),
        }
        if frames_dir is not None:
            item["frames"] = write_frames(video, feat["peak_t"], duration, Path(frames_dir))
        candidates.append(item)
    empty = residual.size == 0
    return {
        "video": str(video), "duration_s": _r(duration), "duration": mmss(duration), "board": board,
        "residual_db_median": None if empty else _r(np.median(residual)),
        "residual_db_p95": None if empty else _r(np.percentile(residual, 95)),
        "thresholds": {"ROAR_DB": scoreboard.ROAR_DB, "ROAR_SEC": scoreboard.ROAR_SEC,
                       "VOICE_SHARE": scoreboard.VOICE_SHARE},
        "candidates": candidates,
    }
