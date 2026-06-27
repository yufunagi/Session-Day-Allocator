"""ILP による参加日割当。"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pulp import LpBinary, LpInteger, LpMinimize, LpProblem, LpStatus, LpVariable, lpSum, value

from config import Config

EXCLUDE_WEIGHT = 1000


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


def allocate(
    cfg: Config, participants: list[Participant]
) -> tuple[list[Assignment], Counter[str]]:
    if not participants:
        return [], Counter()

    days = sorted({d for p in participants for d in p.available_days})
    ts_rank = {p.email: i for i, p in enumerate(participants)}

    prob = LpProblem("session_day_assign", LpMinimize)

    x = {
        (p.email, d): LpVariable(f"x_{i}_{j}", cat=LpBinary)
        for i, p in enumerate(participants)
        for j, d in enumerate(days)
        if d in p.available_days
    }
    e = {p.email: LpVariable(f"e_{i}", cat=LpBinary) for i, p in enumerate(participants)}
    b = {d: LpVariable(f"b_{j}", cat=LpBinary) for j, d in enumerate(days)}
    count = {d: LpVariable(f"c_{j}", lowBound=0, cat=LpInteger) for j, d in enumerate(days)}

    for p in participants:
        prob += (
            lpSum(x[p.email, d] for d in days if (p.email, d) in x) + e[p.email] == 1,
            f"one_or_exclude_{p.email}",
        )

    for d in days:
        prob += (
            count[d] == lpSum(x[p.email, d] for p in participants if (p.email, d) in x),
            f"count_{d}",
        )
        prob += count[d] >= cfg.small_min * b[d] + cfg.large_min * (1 - b[d]), f"min_{d}"
        prob += count[d] <= cfg.small_max * b[d] + cfg.large_max * (1 - b[d]), f"max_{d}"

    headroom = lpSum(
        cfg.large_max - (cfg.large_max - cfg.small_max) * b[d] - count[d] for d in days
    )
    prob += EXCLUDE_WEIGHT * lpSum(e[p.email] for p in participants) + headroom

    status = prob.solve()
    if LpStatus[status] != "Optimal":
        raise RuntimeError(f"ILP 求解失敗: {LpStatus[status]}")

    optimal_excludes = round(sum(value(e[p.email]) for p in participants))
    if optimal_excludes > 0:
        prob2 = LpProblem("session_day_assign_tiebreak", LpMinimize)
        x2 = {
            (p.email, d): LpVariable(f"x2_{i}_{j}", cat=LpBinary)
            for i, p in enumerate(participants)
            for j, d in enumerate(days)
            if d in p.available_days
        }
        e2 = {p.email: LpVariable(f"e2_{i}", cat=LpBinary) for i, p in enumerate(participants)}
        b2 = {d: LpVariable(f"b2_{j}", cat=LpBinary) for j, d in enumerate(days)}
        count2 = {
            d: LpVariable(f"c2_{j}", lowBound=0, cat=LpInteger) for j, d in enumerate(days)
        }

        for p in participants:
            prob2 += (
                lpSum(x2[p.email, d] for d in days if (p.email, d) in x2) + e2[p.email] == 1,
                f"one_or_exclude_{p.email}",
            )
        for d in days:
            prob2 += (
                count2[d]
                == lpSum(x2[p.email, d] for p in participants if (p.email, d) in x2),
                f"count_{d}",
            )
            prob2 += (
                count2[d] >= cfg.small_min * b2[d] + cfg.large_min * (1 - b2[d]),
                f"min_{d}",
            )
            prob2 += (
                count2[d] <= cfg.small_max * b2[d] + cfg.large_max * (1 - b2[d]),
                f"max_{d}",
            )
        prob2 += lpSum(e2[p.email] for p in participants) == optimal_excludes, "exclude_count"
        prob2 += (
            lpSum(
                cfg.large_max - (cfg.large_max - cfg.small_max) * b2[d] - count2[d]
                for d in days
            )
            - lpSum(ts_rank[p.email] * e2[p.email] for p in participants)
        )

        status2 = prob2.solve()
        if LpStatus[status2] != "Optimal":
            raise RuntimeError(f"ILP tie-break 求解失敗: {LpStatus[status2]}")
        x, e, b, count = x2, e2, b2, count2

    day_counts: Counter[str] = Counter()
    assignments: list[Assignment] = []
    priority_rank = 0

    for p in participants:
        if value(e[p.email]) > 0.5:
            assignments.append(
                Assignment(
                    email=p.email,
                    timestamp=p.timestamp,
                    available_days=p.available_days,
                    assigned_day=None,
                    priority_rank=None,
                    status="除外",
                    reason="人数枠制約により参加可能日へ割当不可",
                    note=p.note,
                )
            )
            continue

        assigned_day = next(
            d for d in days if (p.email, d) in x and value(x[p.email, d]) > 0.5
        )
        priority_rank += 1
        if p.flexibility == 1:
            status_label, reason = "確定", "単日参加者（ILP）"
        else:
            status_label, reason = "割当", "ILP（除外最小・指導密度）"
        assignments.append(
            Assignment(
                email=p.email,
                timestamp=p.timestamp,
                available_days=p.available_days,
                assigned_day=assigned_day,
                priority_rank=priority_rank,
                status=status_label,
                reason=reason,
                note=p.note,
            )
        )
        day_counts[assigned_day] += 1

    assignments.sort(key=lambda a: a.timestamp)
    return assignments, day_counts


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
