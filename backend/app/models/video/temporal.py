"""Experimental measurements over time in a video. They describe the file and never feed a verdict or the fusion.

To add a check, write a function that takes a Scan and returns (result text, times in seconds), and list it in CHECKS.
"""

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import av
import numpy as np

log = logging.getLogger("uvicorn.error")

VERSION = "temporal-experiments/1"
MAX_FRAMES = 1800
MAX_SCAN_SECONDS = 20  # of computing time
MAX_TIMES = 50
# Picked by hand and never measured on labelled video.
CUT_CHANGE = 25  # mean brightness change per pixel, 0 to 255
CUT_RATIO = 4  # times the usual change around it
FLASH_FRAMES = 2


@dataclass
class Scan:
    times: np.ndarray  # seconds, one per frame
    frames: np.ndarray  # small gray copies
    audio: tuple[float | None, float | None] | None  # start and length in seconds; None without a sound track
    video: tuple[float | None, float | None]
    complete: bool

    def __post_init__(self):
        self.change = np.abs(np.diff(self.frames.astype(np.int16), axis=0)).mean(axis=(1, 2))  # change[i]: frame i to i + 1
        self.cuts = [i + 1 for i, c in enumerate(self.change) if c >= CUT_CHANGE and c >= CUT_RATIO * self._usual(i)]

    def _usual(self, i: int) -> float:
        around = np.r_[self.change[max(0, i - 8) : i], self.change[i + 1 : i + 9]]
        return float(np.median(around)) if len(around) else 0.0


def _span(stream) -> tuple[float | None, float | None]:
    return tuple(None if v is None else float(v * stream.time_base) for v in (stream.start_time, stream.duration))


def scan(path: Path) -> Scan:
    started, times, small, complete = time.monotonic(), [], [], True
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        audio = _span(container.streams.audio[0]) if container.streams.audio else None
        video = _span(stream)
        rate = float(stream.average_rate or 25)
        for index, frame in enumerate(container.decode(stream)):
            if index >= MAX_FRAMES or time.monotonic() - started > MAX_SCAN_SECONDS:
                complete = False
                break
            times.append(index / rate if frame.time is None else frame.time)
            small.append(frame.reformat(64, 36, "gray").to_ndarray())
    if not small:
        raise ValueError("no readable video frames")
    return Scan(np.array(times) - times[0], np.stack(small), audio, video, complete)


def scene_changes(s: Scan) -> tuple[str, list[float]]:
    n = len(s.cuts)
    return f"{n} sudden {'change' if n == 1 else 'changes'} of picture found. Ordinary editing causes these.", [s.times[i] for i in s.cuts]


def brief_flashes(s: Scan) -> tuple[str, list[float]]:
    """A cut after which the earlier picture returns within FLASH_FRAMES frames."""
    found = []
    for i in s.cuts:
        for back in range(i + 1, min(i + FLASH_FRAMES, len(s.frames) - 1) + 1):
            if np.abs(s.frames[back].astype(np.int16) - s.frames[i - 1]).mean() < s.change[i - 1] / 3:
                found.append(s.times[i])
                break
    n = len(found)
    return f"{n} {'place' if n == 1 else 'places'} found where the picture jumps for one or two frames and then returns. Camera flashes and damaged video also cause this.", found


def track_timing(s: Scan) -> tuple[str, list[float]] | None:
    if s.audio is None or None in s.audio + s.video:
        return None
    start, length = s.audio[0] - s.video[0], s.audio[1] - s.video[1]
    return f"The sound track starts {start:+.2f} s from the picture, and the track lengths differ by {length:+.2f} s. This compares file timing only, not lips and speech.", []


CHECKS = (
    ("scene_changes", "Scene changes", scene_changes, ""),
    ("brief_flashes", "Sudden one-frame jumps", brief_flashes, ""),
    ("track_timing", "Sound and picture track timing", track_timing, "The video has no sound track, or the file does not state how long its tracks are."),
)
UNAVAILABLE = (
    ("lip_sync", "Lip sync", "Not available. It needs a model tested on labelled genuine and altered speech videos."),
    ("face_consistency", "Same face over time", "Not available. It needs a model tested on labelled face swaps. This app identifies nobody."),
)


def _row(key: str, name: str, status: str, result: str, times=()) -> dict:
    return {"key": key, "name": name, "status": status, "result": result, "times": [round(float(t), 2) for t in times[:MAX_TIMES]]}


def analyze(path: Path) -> dict:
    try:
        s = scan(path)
    except Exception:  # the frame findings are still useful without these
        log.exception("Video scan failed")
        s = None
    rows = []
    for key, name, check, unavailable in CHECKS:
        try:
            found = check(s) if s else None
            rows.append(_row(key, name, "experimental", *found) if found else
                        _row(key, name, "unavailable", unavailable) if s else _row(key, name, "failed", "The video could not be read from start to end."))
        except Exception:
            log.exception("Video check %s failed", key)
            rows.append(_row(key, name, "failed", "This check stopped with an error. See the server log."))
    rows += [_row(key, name, "unavailable", why) for key, name, why in UNAVAILABLE]
    return {"version": VERSION, "frames_examined": len(s.frames) if s else 0, "seconds_examined": round(float(s.times[-1]), 2) if s else 0.0,
            "whole_video": bool(s and s.complete), "checks": rows}
