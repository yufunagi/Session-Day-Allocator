#!/usr/bin/env python3
"""イベント参加日割り当て CLI。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from allocator import allocate, load_participants, validate
from config import Config
from reports import (
    build_day_statuses,
    write_day_summary_csv,
    write_html_report,
    write_result_csv,
    write_summary,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="イベント参加日割り当て")
    parser.add_argument("csv_file", type=Path, help="フォーム回答CSVのパス")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="出力先ディレクトリ（省略時はCSVと同じディレクトリ）",
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=None,
        help=".env ファイルのパス（省略時はプロジェクトの .env）",
    )
    args = parser.parse_args()

    if not args.csv_file.exists():
        print(f"エラー: ファイルが見つかりません: {args.csv_file}", file=sys.stderr)
        return 1

    cfg = Config.from_env(args.env)
    output_dir = args.output_dir or args.csv_file.parent
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        participants = load_participants(cfg, args.csv_file)
        assignments, day_counts = allocate(cfg, participants)
    except RuntimeError as exc:
        print(f"エラー: {exc}", file=sys.stderr)
        return 1

    day_statuses = build_day_statuses(cfg, day_counts)
    errors, advisories = validate(cfg, day_counts)

    result_path = output_dir / cfg.output_result_csv
    summary_path = output_dir / cfg.output_summary_txt
    day_summary_path = output_dir / cfg.output_day_summary_csv
    html_path = output_dir / cfg.output_report_html

    write_result_csv(assignments, result_path)
    write_day_summary_csv(day_statuses, day_summary_path)
    write_summary(cfg, assignments, day_statuses, errors, advisories, summary_path)
    write_html_report(cfg, assignments, day_statuses, errors, advisories, html_path)

    print(f"割当結果:     {result_path}")
    print(f"日別サマリ:   {day_summary_path}")
    print(f"サマリ:       {summary_path}")
    print(f"HTMLレポート: {html_path}")
    for w in errors:
        print(w, file=sys.stderr)
    for w in advisories:
        print(w, file=sys.stderr)

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
