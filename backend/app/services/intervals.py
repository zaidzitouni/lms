"""Arithmetic on watched video segments.

A learner's viewing of a video is a set of time intervals: they watch 0-40 s,
skip to 120 s, watch to 150 s, rewind to 30 s and watch to 60 s. Stored as
merged intervals, that is ``[[0, 60], [120, 150]]``: 90 distinct seconds
watched, whatever the order and the repetitions.

Intervals are half-open, ``[start, end)``, in whole seconds: ``[0, 60]``
covers seconds 0 to 59, so adjacent intervals ``[0, 10]`` and ``[10, 20]``
merge exactly, and the length of ``[a, b]`` is ``b - a``.

Pure functions, without database or framework, so every case is easy to test.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

Interval = tuple[int, int]

#: Segments shorter than this (in seconds) are noise: a click on the
#: timeline, a player starting and stopping at once.
MIN_SEGMENT_SECONDS = 0.5


def normalize(segments: Iterable[Sequence[float]], *, duration: int | None) -> list[Interval]:
    """Clamp raw segments from the player to the video and round them.

    Starts are rounded down and ends up, so a second partly watched counts
    as watched; segments outside the video are cut, empty or reversed ones
    dropped.
    """
    result: list[Interval] = []
    for segment in segments:
        start, end = float(segment[0]), float(segment[1])
        if not (math.isfinite(start) and math.isfinite(end)):
            continue
        start = max(0.0, start)
        if duration is not None:
            end = min(end, float(duration))
        if end - start < MIN_SEGMENT_SECONDS:
            continue
        result.append((math.floor(start), math.ceil(end)))
    return result


def merge(intervals: Iterable[Sequence[int]]) -> list[Interval]:
    """Union of intervals, as a sorted list of disjoint intervals."""
    ordered = sorted((int(a), int(b)) for a, b in intervals if b > a)
    merged: list[Interval] = []
    for start, end in ordered:
        if merged and start <= merged[-1][1]:
            previous_start, previous_end = merged[-1]
            merged[-1] = (previous_start, max(previous_end, end))
        else:
            merged.append((start, end))
    return merged


def total(intervals: Iterable[Sequence[int]]) -> int:
    """Seconds covered by already merged intervals."""
    return sum(end - start for start, end in intervals)


def coverage_percent(watched_seconds: int, duration: int | None) -> int | None:
    """Share of the video watched, rounded down (100 = every second)."""
    if not duration:
        return None
    return min(100, watched_seconds * 100 // duration)


def histogram(
    per_learner: Iterable[Sequence[Sequence[int]]], *, duration: int, buckets: int
) -> list[int]:
    """How many learners watched each part of the video (a "heat map").

    The video is cut into ``buckets`` equal parts; a learner counts in a part
    if they watched any second of it. Counting learners rather than views
    keeps one learner rewinding ten times from looking like ten viewers.
    """
    if duration <= 0 or buckets <= 0:
        return []
    size = duration / buckets
    counts = [0] * buckets
    for intervals in per_learner:
        seen = [False] * buckets
        for start, end in intervals:
            first = min(buckets - 1, int(start // size))
            last = min(buckets - 1, int(max(start, end - 1) // size))
            for index in range(first, last + 1):
                seen[index] = True
        for index, watched in enumerate(seen):
            counts[index] += watched
    return counts
