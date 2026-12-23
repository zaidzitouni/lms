"""Arithmetic of watched segments."""

from __future__ import annotations

import math

import pytest

from app.services import intervals


def test_normalize_clamps_rounds_and_drops_noise() -> None:
    raw: list[list[float]] = [
        [-3, 10.2],
        [50.4, 50.6],
        [95.5, 130],
        [20, 10],
        [math.nan, 5],
        [40, 40.3],
    ]
    assert intervals.normalize(raw, duration=100) == [(0, 11), (95, 100)]


def test_normalize_without_known_duration() -> None:
    assert intervals.normalize([[0, 1000.5]], duration=None) == [(0, 1001)]


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ([], []),
        ([(0, 10), (10, 20)], [(0, 20)]),  # adjacent half-open intervals join
        ([(30, 40), (0, 10), (5, 15)], [(0, 15), (30, 40)]),
        ([(0, 100), (20, 30)], [(0, 100)]),  # contained
        ([(5, 5), (7, 3)], []),  # empty or reversed
    ],
)
def test_merge(given: list[tuple[int, int]], expected: list[tuple[int, int]]) -> None:
    assert intervals.merge(given) == expected


def test_rewatching_does_not_count_twice() -> None:
    merged = intervals.merge([(0, 40), (120, 150), (30, 60)])
    assert merged == [(0, 60), (120, 150)]
    assert intervals.total(merged) == 90
    assert intervals.coverage_percent(90, 200) == 45
    assert intervals.coverage_percent(90, None) is None
    assert intervals.coverage_percent(300, 200) == 100


def test_histogram_counts_learners_not_views() -> None:
    learners = [
        [[0, 100]],  # watched everything
        [[0, 10], [0, 10], [90, 100]],  # beginning (twice) and end
        [[45, 55]],  # middle only
    ]
    counts = intervals.histogram(learners, duration=100, buckets=10)
    assert counts == [2, 1, 1, 1, 2, 2, 1, 1, 1, 2]
    assert intervals.histogram([], duration=100, buckets=4) == [0, 0, 0, 0]
