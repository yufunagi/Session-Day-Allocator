"""環境変数（.env）から設定を読み込む。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _env_int(key: str, default: int) -> int:
    return int(os.getenv(key, str(default)))


def _env_str(key: str, default: str) -> str:
    return os.getenv(key, default)


@dataclass(frozen=True)
class Config:
    # イベント表示名
    event_name: str
    report_subtitle: str

    # 人数枠
    small_min: int
    small_max: int
    large_min: int
    large_max: int

    # 理想人数（指導密度）
    target_small: int
    target_large: int

    # 上限近接警告閾値
    near_cap_small: int
    near_cap_large: int

    # 「余裕あり」判定の空き枠数
    density_headroom_good: int

    # 単日参加者超過チェック対象日（空文字なら Phase 0 をスキップ）
    overflow_check_day: str

    # CSV 列名（Googleフォーム等のヘッダに合わせて変更可）
    csv_col_timestamp: str
    csv_col_email: str
    csv_col_days: str
    csv_col_note: str
    csv_col_invalid: str

    # データ形式
    timestamp_format: str
    days_separator: str
    invalid_values: frozenset[str]

    # 出力ファイル名
    output_result_csv: str
    output_summary_txt: str
    output_day_summary_csv: str
    output_report_html: str

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> Config:
        if env_path is not None:
            load_dotenv(env_path)
        else:
            script_dir = Path(__file__).resolve().parent
            if (script_dir / ".env").exists():
                load_dotenv(script_dir / ".env")
            else:
                load_dotenv()

        invalid_raw = _env_str("INVALID_VALUES", "TRUE,true,1")
        invalid_values = frozenset(v.strip() for v in invalid_raw.split(",") if v.strip())

        return cls(
            event_name=_env_str("EVENT_NAME", "イベント"),
            report_subtitle=_env_str(
                "REPORT_SUBTITLE", "参加可能日フォーム回答に基づく自動割当結果"
            ),
            small_min=_env_int("SMALL_MIN", 10),
            small_max=_env_int("SMALL_MAX", 15),
            large_min=_env_int("LARGE_MIN", 20),
            large_max=_env_int("LARGE_MAX", 30),
            target_small=_env_int("TARGET_SMALL", 11),
            target_large=_env_int("TARGET_LARGE", 24),
            near_cap_small=_env_int("NEAR_CAP_SMALL", 14),
            near_cap_large=_env_int("NEAR_CAP_LARGE", 28),
            density_headroom_good=_env_int("DENSITY_HEADROOM_GOOD", 4),
            overflow_check_day=_env_str("OVERFLOW_CHECK_DAY", ""),
            csv_col_timestamp=_env_str("CSV_COL_TIMESTAMP", "タイムスタンプ"),
            csv_col_email=_env_str("CSV_COL_EMAIL", "メールアドレス"),
            csv_col_days=_env_str("CSV_COL_DAYS", "参加可能な枠をすべてチェックしてください"),
            csv_col_note=_env_str("CSV_COL_NOTE", "備考"),
            csv_col_invalid=_env_str("CSV_COL_INVALID", "解答無効化"),
            timestamp_format=_env_str("TIMESTAMP_FORMAT", "%Y/%m/%d %H:%M"),
            days_separator=_env_str("DAYS_SEPARATOR", ","),
            invalid_values=invalid_values,
            output_result_csv=_env_str("OUTPUT_RESULT_CSV", "assignment_result.csv"),
            output_summary_txt=_env_str("OUTPUT_SUMMARY_TXT", "assignment_summary.txt"),
            output_day_summary_csv=_env_str("OUTPUT_DAY_SUMMARY_CSV", "assignment_day_summary.csv"),
            output_report_html=_env_str("OUTPUT_REPORT_HTML", "assignment_report.html"),
        )

    def is_valid_day_count(self, n: int) -> bool:
        return (self.small_min <= n <= self.small_max) or (
            self.large_min <= n <= self.large_max
        )

    def detect_band(self, count: int) -> tuple[str, int, int, int]:
        if count <= self.small_max:
            return "小枠", self.small_min, self.small_max, self.target_small
        return "大枠", self.large_min, self.large_max, self.target_large

    def capacity_range_label(self) -> str:
        return f"{self.small_min}-{self.small_max} または {self.large_min}-{self.large_max}"
