"""割当結果のレポート出力。"""

from __future__ import annotations

import csv
import html
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from algorithm_diagram import FLOWCHART_CSS, render_algorithm_flowchart
from allocator import Assignment
from config import Config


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


def day_density_note(cfg: Config, count: int, band: str, max_cap: int) -> str:
    headroom = max_cap - count
    near = cfg.near_cap_large if band == "大枠" else cfg.near_cap_small
    if count >= near:
        return f"上限近接（空き{headroom}名）— 1人当たりの指導時間が制約されやすい"
    if headroom >= cfg.density_headroom_good:
        return f"余裕あり（空き{headroom}名）— 丁寧な指導がしやすい人数帯"
    return f"標準（空き{headroom}名）"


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
    lines.append("※ ILP により除外人数を最小化し、上限から離れた日へ配分しています。")
    lines.append(
        f"  人数枠: 小枠 {cfg.small_min}〜{cfg.small_max}名 / 大枠 {cfg.large_min}〜{cfg.large_max}名"
    )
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
          <p>ILP（整数計画）で全日程に同一ルールを適用し、除外人数を最小化します。</p>
          <ol>
            <li>ハード制約: 各日 {cfg.small_min}〜{cfg.small_max}名（小枠）または {cfg.large_min}〜{cfg.large_max}名（大枠）</li>
            <li>目的1: 除外人数を最小化</li>
            <li>目的2: 各日の空き枠を最大化（指導密度確保）</li>
            <li>除外時 tie-break: タイムスタンプが遅い回答者を優先的に除外</li>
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
