#!/usr/bin/env python3
"""イベント参加日割り当てスクリプト"""

from __future__ import annotations

import argparse
import csv
import html
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from config import Config
from algorithm_diagram import FLOWCHART_CSS, render_algorithm_flowchart


@dataclass
class DayStatus:
    day: str
    count: int
    band: str
    min_capacity: int
    max_capacity: int
    remaining_slots: int
    headroom: int
    fill_rate: float
    density_note: str


@dataclass
class Participant:
    email: str
    timestamp: datetime
    available_days: frozenset[str]
    note: str = ""

    @property
    def flexibility(self) -> int:
        return len(self.available_days)


@dataclass
class Assignment:
    email: str
    timestamp: datetime
    available_days: frozenset[str]
    assigned_day: str | None
    priority_rank: int | None
    status: str
    reason: str
    note: str = ""


def day_density_note(cfg: Config, count: int, band: str, max_cap: int) -> str:
    headroom = max_cap - count
    near = cfg.near_cap_large if band == "大枠" else cfg.near_cap_small
    if count >= near:
        return f"上限近接（空き{headroom}名）— 1人当たりの指導時間が制約されやすい"
    if headroom >= cfg.density_headroom_good:
        return f"余裕あり（空き{headroom}名）— 丁寧な指導がしやすい人数帯"
    return f"標準（空き{headroom}名）"


def load_participants(cfg: Config, csv_path: Path) -> list[Participant]:
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        return []

    by_email: dict[str, Participant] = {}
    for row in rows:
        if row.get(cfg.csv_col_invalid, "").strip() in cfg.invalid_values:
            continue

        email = row[cfg.csv_col_email].strip()
        ts = datetime.strptime(row[cfg.csv_col_timestamp].strip(), cfg.timestamp_format)
        days = frozenset(
            d.strip()
            for d in row[cfg.csv_col_days].split(cfg.days_separator)
            if d.strip()
        )
        note = row.get(cfg.csv_col_note, "").strip()

        existing = by_email.get(email)
        if existing is None or ts > existing.timestamp:
            by_email[email] = Participant(
                email=email, timestamp=ts, available_days=days, note=note
            )

    return sorted(by_email.values(), key=lambda p: p.timestamp)


def pick_day_for_multi(
    cfg: Config,
    participant: Participant,
    day_counts: Counter[str],
) -> str:
    """複数日参加者の割当日を選択する（指導密度を考慮）。"""
    candidates = list(participant.available_days)

    def score(day: str) -> tuple[int, int, int, int]:
        projected = day_counts[day] + 1
        if cfg.small_max < projected < cfg.large_min or projected > cfg.large_max:
            return (999, 999, 999, 999)

        _, _, max_cap, target = cfg.detect_band(projected)
        headroom = max_cap - projected
        below_min = 0 if day_counts[day] < cfg.small_min else 1
        target_dist = abs(projected - target)
        return (below_min, -headroom, target_dist, day_counts[day])

    return min(candidates, key=score)


def allocate(
    cfg: Config, participants: list[Participant]
) -> tuple[list[Assignment], Counter[str]]:
    all_days = sorted({d for p in participants for d in p.available_days})
    day_counts: Counter[str] = Counter({d: 0 for d in all_days})
    assignments: list[Assignment] = []
    priority_rank = 0

    singles = [p for p in participants if p.flexibility == 1]
    multis = [p for p in participants if p.flexibility > 1]
    excluded_emails: set[str] = set()

    # Phase 0: 指定日の単日参加者超過 → 最遅回答者を除外
    if cfg.overflow_check_day:
        overflow_singles = [
            p
            for p in singles
            if p.available_days == frozenset({cfg.overflow_check_day})
        ]
        if len(overflow_singles) > cfg.small_max:
            overflow = len(overflow_singles) - cfg.small_max
            to_exclude = sorted(overflow_singles, key=lambda p: p.timestamp)[-overflow:]
            for p in to_exclude:
                excluded_emails.add(p.email)
                assignments.append(
                    Assignment(
                        email=p.email,
                        timestamp=p.timestamp,
                        available_days=p.available_days,
                        assigned_day=None,
                        priority_rank=None,
                        status="除外",
                        reason=(
                            f"{cfg.overflow_check_day}単日参加者超過"
                            f"（{len(overflow_singles)}名→{cfg.small_max}名上限）"
                        ),
                        note=p.note,
                    )
                )

    # Phase 1: 単日参加者
    active_singles = [p for p in singles if p.email not in excluded_emails]
    for p in sorted(active_singles, key=lambda x: x.timestamp):
        priority_rank += 1
        day = next(iter(p.available_days))
        day_counts[day] += 1
        assignments.append(
            Assignment(
                email=p.email,
                timestamp=p.timestamp,
                available_days=p.available_days,
                assigned_day=day,
                priority_rank=priority_rank,
                status="確定",
                reason="単日参加者",
                note=p.note,
            )
        )

    # Phase 2: 複数日参加者
    active_multis = sorted(multis, key=lambda p: (p.flexibility, p.timestamp))
    for p in active_multis:
        day = pick_day_for_multi(cfg, p, day_counts)
        day_counts[day] += 1
        priority_rank += 1
        assignments.append(
            Assignment(
                email=p.email,
                timestamp=p.timestamp,
                available_days=p.available_days,
                assigned_day=day,
                priority_rank=priority_rank,
                status="割当",
                reason="複数日参加者（指導密度・容量バランス）",
                note=p.note,
            )
        )

    assignments.sort(key=lambda a: a.timestamp)
    return assignments, day_counts


def build_day_statuses(cfg: Config, day_counts: Counter[str]) -> list[DayStatus]:
    statuses: list[DayStatus] = []
    for day, count in sorted(day_counts.items()):
        band, min_cap, max_cap, _ = cfg.detect_band(count)
        remaining = max_cap - count
        fill_rate = count / max_cap if max_cap else 0.0
        statuses.append(
            DayStatus(
                day=day,
                count=count,
                band=band,
                min_capacity=min_cap,
                max_capacity=max_cap,
                remaining_slots=remaining,
                headroom=remaining,
                fill_rate=fill_rate,
                density_note=day_density_note(cfg, count, band, max_cap),
            )
        )
    return statuses


def validate(cfg: Config, day_counts: Counter[str]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    advisories: list[str] = []
    for day, count in sorted(day_counts.items()):
        if not cfg.is_valid_day_count(count):
            errors.append(
                f"警告: {day} の人数 {count} は有効枠（{cfg.capacity_range_label()}）外です"
            )
            continue
        band, _, max_cap, _ = cfg.detect_band(count)
        near = cfg.near_cap_large if band == "大枠" else cfg.near_cap_small
        if count >= near:
            advisories.append(
                f"注意: {day} は {count}名（上限{max_cap}名に近接）"
                f"— 指導密度が低下しやすい人数帯です"
            )
    return errors, advisories


def write_day_summary_csv(day_statuses: list[DayStatus], output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["日", "割当人数", "枠種別", "最小人数", "最大人数", "空き枠", "充足率", "指導密度"]
        )
        for s in day_statuses:
            writer.writerow(
                [
                    s.day,
                    s.count,
                    s.band,
                    s.min_capacity,
                    s.max_capacity,
                    s.remaining_slots,
                    f"{s.fill_rate:.0%}",
                    s.density_note,
                ]
            )


def write_result_csv(assignments: list[Assignment], output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "メールアドレス",
                "タイムスタンプ",
                "参加可能日",
                "割当日",
                "優先順位",
                "ステータス",
                "理由",
                "備考",
            ]
        )
        for a in assignments:
            writer.writerow(
                [
                    a.email,
                    a.timestamp.strftime("%Y/%m/%d %H:%M"),
                    ", ".join(sorted(a.available_days)),
                    a.assigned_day or "",
                    a.priority_rank if a.priority_rank is not None else "",
                    a.status,
                    a.reason,
                    a.note,
                ]
            )


def write_summary(
    cfg: Config,
    assignments: list[Assignment],
    day_statuses: list[DayStatus],
    errors: list[str],
    advisories: list[str],
    output_path: Path,
) -> None:
    lines: list[str] = []
    lines.append(f"=== {cfg.event_name} 受講日割り当てサマリ ===")
    lines.append("")
    lines.append(
        f"※ {cfg.small_max}名/{cfg.large_max}名に近い日は"
        "1人当たりの指導時間が制約されやすいため、"
    )
    lines.append("  割当時は上限から離れた日（空き枠が多い日）を優先しています。")
    lines.append("")

    lines.append("【日別割当・空き状況】")
    total_assigned = 0
    for s in day_statuses:
        ok = "OK" if cfg.is_valid_day_count(s.count) else "NG"
        lines.append(f"  {s.day}")
        lines.append(
            f"    割当: {s.count}名 / {s.band}（{s.min_capacity}〜{s.max_capacity}名）"
            f"  空き: {s.remaining_slots}名  充足率: {s.fill_rate:.0%}  [{ok}]"
        )
        lines.append(f"    指導密度: {s.density_note}")
        if (
            cfg.overflow_check_day
            and s.day == cfg.overflow_check_day
            and s.count == cfg.small_max
        ):
            lines.append(
                f"    ※ {cfg.overflow_check_day}のみ参加可能な方{cfg.small_max}名のため"
                "上限到達（単日参加者の都合で回避不可）"
            )
        total_assigned += s.count
    lines.append(f"  合計: {total_assigned}名")
    lines.append("")

    excluded = [a for a in assignments if a.status == "除外"]
    if excluded:
        lines.append("【除外者】")
        for a in excluded:
            lines.append(
                f"  {a.email} ({a.timestamp.strftime('%Y/%m/%d %H:%M')}) - {a.reason}"
            )
        lines.append("")

    assigned = [a for a in assignments if a.status in ("確定", "割当")]
    lines.append(f"【割当済み】 {len(assigned)}名")
    lines.append(f"【除外】 {len(excluded)}名")
    lines.append("")

    if errors:
        lines.append("【警告】")
        for w in errors:
            lines.append(f"  {w}")
        lines.append("")

    if advisories:
        lines.append("【注意（指導密度）】")
        for w in advisories:
            lines.append(f"  {w}")
        lines.append("")

    if not errors:
        lines.append("【検証】 全ての日が有効枠内です")

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _density_class(cfg: Config, s: DayStatus) -> str:
    near = cfg.near_cap_large if s.band == "大枠" else cfg.near_cap_small
    if s.count >= near:
        return "density-warn"
    if s.remaining_slots >= cfg.density_headroom_good:
        return "density-good"
    return "density-ok"


def _status_badge(status: str) -> str:
    mapping = {"確定": "badge-fixed", "割当": "badge-assigned", "除外": "badge-excluded"}
    return mapping.get(status, "badge-assigned")


def write_html_report(
    cfg: Config,
    assignments: list[Assignment],
    day_statuses: list[DayStatus],
    errors: list[str],
    advisories: list[str],
    output_path: Path,
    generated_at: datetime | None = None,
) -> None:
    generated_at = generated_at or datetime.now()
    assigned = [a for a in assignments if a.status in ("確定", "割当")]
    excluded = [a for a in assignments if a.status == "除外"]
    by_day: dict[str, list[Assignment]] = defaultdict(list)
    for a in assigned:
        if a.assigned_day:
            by_day[a.assigned_day].append(a)

    total = sum(s.count for s in day_statuses)

    def esc(text: str) -> str:
        return html.escape(text, quote=True)

    day_cards = []
    for s in day_statuses:
        note = ""
        if (
            cfg.overflow_check_day
            and s.day == cfg.overflow_check_day
            and s.count == cfg.small_max
        ):
            note = (
                f'<p class="day-note">※ {esc(cfg.overflow_check_day)}のみ参加可能な方'
                f"{cfg.small_max}名のため上限到達（単日参加者の都合で回避不可）</p>"
            )
        day_cards.append(
            f"""
            <article class="day-card {_density_class(cfg, s)}">
              <header>
                <h3>{esc(s.day)}</h3>
                <span class="band">{esc(s.band)}（{s.min_capacity}〜{s.max_capacity}名）</span>
              </header>
              <div class="metrics">
                <div class="metric"><span class="label">割当</span><span class="value">{s.count}名</span></div>
                <div class="metric"><span class="label">空き</span><span class="value">{s.remaining_slots}名</span></div>
                <div class="metric"><span class="label">充足率</span><span class="value">{s.fill_rate:.0%}</span></div>
              </div>
              <div class="progress"><div class="bar" style="width:{s.fill_rate:.0%}"></div></div>
              <p class="density">{esc(s.density_note)}</p>
              {note}
            </article>
            """
        )

    day_tables = []
    for s in day_statuses:
        members = sorted(by_day.get(s.day, []), key=lambda a: a.timestamp)
        rows = []
        for a in members:
            note_cell = (
                f'<td class="note">{esc(a.note)}</td>' if a.note else '<td class="note muted">—</td>'
            )
            rows.append(
                f"<tr>"
                f"<td>{a.priority_rank}</td>"
                f"<td>{esc(a.email)}</td>"
                f"<td>{a.timestamp.strftime('%Y/%m/%d %H:%M')}</td>"
                f"<td><span class='badge {_status_badge(a.status)}'>{esc(a.status)}</span></td>"
                f"{note_cell}"
                f"</tr>"
            )
        tbody = "\n".join(rows) if rows else '<tr><td colspan="5" class="muted">該当なし</td></tr>'
        day_tables.append(
            f"""
            <section class="day-section">
              <h3>{esc(s.day)} <span class="count">{s.count}名</span></h3>
              <table>
                <thead>
                  <tr><th>優先順位</th><th>メール</th><th>回答日時</th><th>ステータス</th><th>備考</th></tr>
                </thead>
                <tbody>{tbody}</tbody>
              </table>
            </section>
            """
        )

    excluded_block = ""
    if excluded:
        items = "".join(
            f"<li><strong>{esc(a.email)}</strong> "
            f"（{a.timestamp.strftime('%Y/%m/%d %H:%M')}）— {esc(a.reason)}</li>"
            for a in excluded
        )
        excluded_block = f"""
        <section class="block">
          <h2>除外者</h2>
          <ul class="excluded-list">{items}</ul>
        </section>
        """

    alerts = ""
    if errors or advisories:
        alert_items = "".join(f"<li class='alert-error'>{esc(e)}</li>" for e in errors)
        alert_items += "".join(f"<li class='alert-warn'>{esc(a)}</li>" for a in advisories)
        alerts = f"""
        <section class="block alerts">
          <h2>注意事項</h2>
          <ul>{alert_items}</ul>
        </section>
        """

    overflow_rule = ""
    if cfg.overflow_check_day:
        overflow_rule = (
            f"<li>{esc(cfg.overflow_check_day)}単日参加者が"
            f"{cfg.small_max}名を超える場合、最遅回答者を除外</li>"
        )

    algorithm_chart = render_algorithm_flowchart(cfg)

    doc = f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(cfg.event_name)} 受講日割り当てレポート</title>
  <style>
    :root {{
      --ink: #1a1a2e; --muted: #5c5c7a; --line: #e2e4ef; --bg: #f7f8fc;
      --paper: #ffffff; --accent: #2d4a7a; --good: #1b7a4e; --warn: #b45309; --bad: #b91c1c;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: "Segoe UI", "Hiragino Sans", "Yu Gothic UI", Meiryo, sans-serif;
      background: var(--bg); color: var(--ink); line-height: 1.6; padding: 2rem 1rem; }}
    .page {{ max-width: 960px; margin: 0 auto; background: var(--paper);
      border: 1px solid var(--line); border-radius: 12px; overflow: hidden;
      box-shadow: 0 8px 32px rgba(26,26,46,.08); }}
    header.hero {{ background: linear-gradient(135deg, #1a1a2e 0%, #2d4a7a 100%);
      color: #fff; padding: 2.5rem 2rem; }}
    header.hero h1 {{ font-size: 1.75rem; font-weight: 700; }}
    header.hero .subtitle {{ opacity: .85; margin-top: .4rem; font-size: .95rem; }}
    header.hero .meta {{ margin-top: 1rem; font-size: .85rem; opacity: .75; }}
    .content {{ padding: 2rem; }}
    .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 1rem; margin-bottom: 2rem; }}
    .stat {{ border: 1px solid var(--line); border-radius: 8px; padding: 1rem; text-align: center; }}
    .stat .num {{ font-size: 1.75rem; font-weight: 700; color: var(--accent); }}
    .stat .lbl {{ font-size: .8rem; color: var(--muted); margin-top: .2rem; }}
    .block {{ margin-bottom: 2.5rem; }}
    .block h2 {{ font-size: 1.1rem; color: var(--accent); border-bottom: 2px solid var(--line);
      padding-bottom: .4rem; margin-bottom: 1rem; }}
    .policy {{ background: #f0f4fa; border-left: 4px solid var(--accent);
      padding: 1rem 1.2rem; border-radius: 0 8px 8px 0; font-size: .92rem; color: var(--muted); }}
    .policy ol {{ margin-left: 1.2rem; margin-top: .5rem; }}
    .day-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 1rem; }}
    .day-card {{ border: 1px solid var(--line); border-radius: 10px; padding: 1.2rem; }}
    .day-card.density-good {{ border-top: 4px solid var(--good); }}
    .day-card.density-ok {{ border-top: 4px solid var(--accent); }}
    .day-card.density-warn {{ border-top: 4px solid var(--warn); }}
    .day-card header {{ display: flex; justify-content: space-between; align-items: baseline; gap: .5rem; margin-bottom: .8rem; }}
    .day-card h3 {{ font-size: .95rem; }}
    .day-card .band {{ font-size: .75rem; color: var(--muted); }}
    .metrics {{ display: flex; gap: 1rem; margin-bottom: .6rem; }}
    .metric .label {{ display: block; font-size: .7rem; color: var(--muted); }}
    .metric .value {{ font-size: 1.1rem; font-weight: 600; }}
    .progress {{ height: 6px; background: var(--line); border-radius: 3px; overflow: hidden; margin-bottom: .6rem; }}
    .progress .bar {{ height: 100%; background: var(--accent); border-radius: 3px; }}
    .density-good .progress .bar {{ background: var(--good); }}
    .density-warn .progress .bar {{ background: var(--warn); }}
    .density {{ font-size: .82rem; color: var(--muted); }}
    .day-note {{ font-size: .78rem; color: var(--warn); margin-top: .5rem; }}
    .day-section {{ margin-bottom: 2rem; }}
    table {{ width: 100%; border-collapse: collapse; font-size: .85rem; }}
    th, td {{ border: 1px solid var(--line); padding: .45rem .6rem; text-align: left; }}
    th {{ background: #f0f4fa; font-weight: 600; color: var(--accent); }}
    tr:nth-child(even) td {{ background: #fafbfd; }}
    .muted {{ color: var(--muted); }}
    .badge {{ display: inline-block; padding: .1rem .45rem; border-radius: 4px; font-size: .75rem; font-weight: 600; }}
    .badge-fixed {{ background: #dbeafe; color: #1e40af; }}
    .badge-assigned {{ background: #dcfce7; color: #166534; }}
    .badge-excluded {{ background: #fee2e2; color: #991b1b; }}
    .excluded-list {{ margin-left: 1.2rem; }}
    .alert-error {{ color: var(--bad); }} .alert-warn {{ color: var(--warn); }}
    footer {{ text-align: center; padding: 1.2rem; font-size: .78rem; color: var(--muted); border-top: 1px solid var(--line); }}
    @media print {{ body {{ background: #fff; padding: 0; }} .page {{ box-shadow: none; border: none; }} }}
    {FLOWCHART_CSS}
  </style>
</head>
<body>
  <div class="page">
    <header class="hero">
      <h1>{esc(cfg.event_name)} 受講日割り当てレポート</h1>
      <p class="subtitle">{esc(cfg.report_subtitle)}</p>
      <p class="meta">生成日時: {generated_at.strftime("%Y年%m月%d日 %H:%M")}</p>
    </header>
    <div class="content">
      <div class="stats">
        <div class="stat"><div class="num">{total}</div><div class="lbl">割当済み</div></div>
        <div class="stat"><div class="num">{len(excluded)}</div><div class="lbl">除外</div></div>
        <div class="stat"><div class="num">{len(day_statuses)}</div><div class="lbl">開催日数</div></div>
        <div class="stat"><div class="num">{len(assigned) + len(excluded)}</div><div class="lbl">回答者数</div></div>
      </div>
      <section class="block">
        <h2>割当方針</h2>
        <div class="policy">
          <p>{cfg.small_max}名/{cfg.large_max}名に近い日は1人当たりの指導時間が制約されやすいため、上限から離れた日を優先して配分しています。</p>
          <ol>
            <li>参加可能日が1日のみの方を、回答順（タイムスタンプ）で先に確定割当</li>
            <li>複数日参加可能な方は、選択肢が少ない方から順に処理</li>
            <li>日の選定は空き枠の多い日・理想人数帯（{cfg.target_small}名付近）を優先</li>
            {overflow_rule}
          </ol>
        </div>
      </section>
      <section class="block">
        <h2>割当アルゴリズム</h2>
        {algorithm_chart}
      </section>
      <section class="block">
        <h2>日別サマリ・空き状況</h2>
        <div class="day-grid">{"".join(day_cards)}</div>
      </section>
      {excluded_block}
      {alerts}
      <section class="block">
        <h2>日別 参加者一覧</h2>
        {"".join(day_tables)}
      </section>
    </div>
    <footer>自動生成レポート — session-day-allocator</footer>
  </div>
</body>
</html>"""

    output_path.write_text(doc, encoding="utf-8")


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
        help=".env ファイルのパス（省略時はカレントディレクトリの .env）",
    )
    args = parser.parse_args()

    if not args.csv_file.exists():
        print(f"エラー: ファイルが見つかりません: {args.csv_file}", file=sys.stderr)
        return 1

    cfg = Config.from_env(args.env)
    output_dir = args.output_dir or args.csv_file.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    result_path = output_dir / cfg.output_result_csv
    summary_path = output_dir / cfg.output_summary_txt
    day_summary_path = output_dir / cfg.output_day_summary_csv
    html_path = output_dir / cfg.output_report_html

    participants = load_participants(cfg, args.csv_file)
    assignments, day_counts = allocate(cfg, participants)
    day_statuses = build_day_statuses(cfg, day_counts)
    errors, advisories = validate(cfg, day_counts)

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
