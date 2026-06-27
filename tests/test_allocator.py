"""allocator モジュールのテスト。"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest

from allocator import Participant, allocate, load_participants, validate
from config import Config


@pytest.fixture
def cfg() -> Config:
    return Config(
        event_name="テストイベント",
        report_subtitle="テスト",
        small_min=10,
        small_max=15,
        large_min=20,
        large_max=30,
        target_small=11,
        target_large=24,
        near_cap_small=14,
        near_cap_large=28,
        density_headroom_good=4,
        csv_col_timestamp="タイムスタンプ",
        csv_col_email="メールアドレス",
        csv_col_days="参加可能な枠をすべてチェックしてください",
        csv_col_note="備考",
        csv_col_invalid="解答無効化",
        timestamp_format="%Y/%m/%d %H:%M",
        days_separator=",",
        invalid_values=frozenset({"TRUE", "true", "1"}),
        output_result_csv="assignment_result.csv",
        output_summary_txt="assignment_summary.txt",
        output_day_summary_csv="assignment_day_summary.csv",
        output_report_html="assignment_report.html",
    )


def test_all_day_counts_in_valid_bands(cfg: Config) -> None:
    participants = [
        Participant(
            email=f"user{i:03d}@example.com",
            timestamp=datetime(2026, 6, 26, 18, 0, i % 60),
            available_days=frozenset({"8月19日（水曜日）", "8月20日（木曜日）"}),
        )
        for i in range(30)
    ]
    _, day_counts = allocate(cfg, participants)
    for day, count in day_counts.items():
        assert cfg.is_valid_day_count(count), f"{day}: {count} は有効枠外"


def test_single_day_sixteen_requires_exclusion(cfg: Config) -> None:
    day = "8月19日（水曜日）"
    participants = [
        Participant(
            email=f"only{i:02d}@example.com",
            timestamp=datetime(2026, 6, 26, 18, 0, i),
            available_days=frozenset({day}),
        )
        for i in range(16)
    ]
    assignments, day_counts = allocate(cfg, participants)
    excluded = [a for a in assignments if a.status == "除外"]
    assert len(excluded) >= 1
    assert day_counts.get(day, 0) <= cfg.small_max
    for count in day_counts.values():
        assert cfg.is_valid_day_count(count)


def test_sample_csv_loads_and_solves(cfg: Config) -> None:
    csv_path = Path(__file__).resolve().parent.parent / "examples" / "sample_responses.csv"
    participants = load_participants(cfg, csv_path)
    assert len(participants) == 57
    assignments, day_counts = allocate(cfg, participants)
    assert len(assignments) == 57
    errors, _ = validate(cfg, day_counts)
    assert errors == []


def test_validate_catches_invalid_count(cfg: Config) -> None:
    errors, _ = validate(cfg, Counter({"8月19日（水曜日）": 16}))
    assert len(errors) == 1
