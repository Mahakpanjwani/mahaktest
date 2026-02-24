
from __future__ import annotations
import csv
import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple
import calendar
import os

# -------------------- Simple YAML reader (very small subset) --------------------
# Avoid external deps. Supports the simple structure needed for role weights.
def read_simple_yaml(path: str) -> Dict:
    data: Dict = {}
    if not path or not os.path.exists(path):
        return data
    with open(path, 'r', encoding='utf-8') as f:
        lines = [ln.rstrip('
') for ln in f.readlines() if ln.strip() and not ln.strip().startswith('#')]
    stack = [(0, data)]
    for raw in lines:
        indent = len(raw) - len(raw.lstrip(' '))
        while stack and indent < stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if ':' in raw:
            key, val = raw.strip().split(':', 1)
            key = key.strip()
            val = val.strip()
            if val == '':
                newmap = {}
                parent[key] = newmap
                stack.append((indent + 2, newmap))
            else:
                try:
                    parent[key] = int(val)
                except ValueError:
                    parent[key] = val
    return data

# -------------------- Data Models --------------------

HOURS_PER_STORY_POINT = 4.0

@dataclass
class Task:
    issue_key: str
    summary: str
    story_points: float
    assignee: str
    sprint: Optional[str]  # 'FN1' | 'FN2' | None
    start_date: Optional[date]

    @property
    def hours(self) -> float:
        return float(self.story_points) * HOURS_PER_STORY_POINT

@dataclass
class Resource:
    name: str
    role: str = ''
    daily_hours: float = 8.0
    sprint_bandwidth_hours: Optional[float] = None
    leaves: List[date] = None

    def __post_init__(self):
        if self.leaves is None:
            self.leaves = []

@dataclass
class AllocationRow:
    date: date
    resource: str
    issue_key: str
    summary: str
    hours: float
    sprint: str
    weekend_overflow: bool

# -------------------- Date Utilities --------------------

def month_span(year: int, month: int) -> Tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)

def sprint_window(year: int, month: int, sprint: str) -> Tuple[date, date]:
    first, last = month_span(year, month)
    if sprint.upper() == 'FN1':
        return first, date(year, month, 15)
    elif sprint.upper() == 'FN2':
        return date(year, month, 16), last
    raise ValueError("sprint must be 'FN1' or 'FN2'")

def daterange(d1: date, d2: date):
    cur = d1
    while cur <= d2:
        yield cur
        cur = cur + timedelta(days=1)

def is_weekend(d: date) -> bool:
    return d.weekday() >= 5  # 5=Sat, 6=Sun

# -------------------- Role Weights / Sprint Cap --------------------

def summarize_role_weights(tasks: List[Task], resources: Dict[str, Resource], sprint: str) -> Dict[str, float]:
    totals: Dict[str, float] = {}
    for t in tasks:
        assigned_sprint = (t.sprint or sprint).upper()
        if assigned_sprint != sprint.upper():
            continue
        res = resources.get(t.assignee)
        role = (res.role if res else '').strip() or 'UNASSIGNED'
        totals[role] = totals.get(role, 0.0) + float(t.story_points)
    return totals


def validate_sprint_cap_and_weights(tasks: List[Task], resources: Dict[str, Resource], sprint: str, weights_path: Optional[str], out_dir: str, year: int, month: int):
    cfg = read_simple_yaml(weights_path) if weights_path else {}
    total_cap = cfg.get('total_sprint_story_points', 110)
    role_targets = (cfg.get('roles') or {})
    role_actuals = summarize_role_weights(tasks, resources, sprint)
    actual_total = sum(role_actuals.values())
    warnings = []
    if actual_total > total_cap + 1e-9:
        warnings.append(f"❗ Total story points in tasks = {actual_total}, which EXCEEDS sprint cap {total_cap}.")
    elif actual_total < total_cap - 1e-9:
        warnings.append(f"ℹ️ Total story points in tasks = {actual_total}, which is BELOW sprint cap {total_cap}.")

    lines = []
    lines.append(f"# Role Balance Report — Sprint {sprint.upper()} ({year}-{month:02d})
")
    lines.append(f"**Total SP from tasks**: {actual_total} | **Configured cap**: {total_cap}
")
    if role_targets:
        lines.append("## Per-Role Targets vs Actuals
")
        lines.append("Role | Target SP | Actual SP | Delta (Actual - Target)")
        lines.append("---|---:|---:|---:")
        roles_union = set(role_targets.keys()) | set(role_actuals.keys())
        for role in sorted(roles_union):
            tgt = float(role_targets.get(role, 0))
            act = float(role_actuals.get(role, 0))
            delta = act - tgt
            lines.append(f"{role} | {tgt:.2f} | {act:.2f} | {delta:+.2f}")
    else:
        lines.append("(No role targets configured)
")
        for role, sp in sorted(role_actuals.items()):
            lines.append(f"- {role}: {sp} SP")
    if warnings:
        lines.append("
## Warnings
")
        for w in warnings:
            lines.append(f"- {w}")
    os.makedirs(out_dir, exist_ok=True)
    report_path = os.path.join(out_dir, 'role_balance.md')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("
".join(lines) + "
")
    return report_path, warnings

# -------------------- Core Planner --------------------

def build_day_buckets(res: Resource, start: date, end: date) -> Tuple[List[date], Dict[date, float], List[date]]:
    weekdays = [d for d in daterange(start, end) if not is_weekend(d) and d not in set(res.leaves)]
    weekend_days = [d for d in daterange(start, end) if is_weekend(d)]
    capacity = {d: res.daily_hours for d in weekdays}
    return weekdays, capacity, weekend_days


def schedule_tasks(tasks: List[Task], resources: Dict[str, Resource], year: int, month: int, sprint: str, seed: Optional[int] = None):
    s_start, s_end = sprint_window(year, month, sprint)
    rng = random.Random(seed)

    # Group tasks by assignee
    by_res: Dict[str, List[Task]] = {}
    for t in tasks:
        assigned_sprint = (t.sprint or sprint).upper()
        if assigned_sprint != sprint.upper():
            continue
        by_res.setdefault(t.assignee, []).append(t)

    # Sort tasks deterministically (start date then issue key)
    for arr in by_res.values():
        arr.sort(key=lambda x: (x.start_date or s_start, x.issue_key))

    allocations: List[AllocationRow] = []

    for res_name, res_tasks in by_res.items():
        res = resources.get(res_name)
        if not res:
            raise ValueError(f"Task assignee '{res_name}' not present in resources.csv")

        weekdays, capacity, weekend_days = build_day_buckets(res, s_start, s_end)
        weekend_order = weekend_days[:]
        rng.shuffle(weekend_order)
        weekend_capacity = {d: res.daily_hours for d in weekend_order}

        for t in res_tasks:
            remaining = t.hours
            earliest = max(t.start_date or s_start, s_start)

            # Fill weekdays first
            for d in weekdays:
                if d < earliest:
                    continue
                if remaining <= 1e-9:
                    break
                cap = capacity.get(d, 0.0)
                if cap <= 1e-9:
                    continue
                used = min(remaining, cap)
                if used > 0:
                    capacity[d] -= used
                    remaining -= used
                    allocations.append(AllocationRow(
                        date=d,
                        resource=res.name,
                        issue_key=t.issue_key,
                        summary=t.summary,
                        hours=round(used, 2),
                        sprint=sprint.upper(),
                        weekend_overflow=False,
                    ))

            # Overflow to weekends if needed
            if remaining > 1e-9:
                for d in weekend_order:
                    if remaining <= 1e-9:
                        break
                    cap = weekend_capacity.get(d, 0.0)
                    if cap <= 1e-9:
                        continue
                    used = min(remaining, cap)
                    if used > 0:
                        weekend_capacity[d] -= used
                        remaining -= used
                        allocations.append(AllocationRow(
                            date=d,
                            resource=res.name,
                            issue_key=t.issue_key,
                            summary=t.summary,
                            hours=round(used, 2),
                            sprint=sprint.upper(),
                            weekend_overflow=True,
                        ))
            if remaining > 1e-6:
                # Flag unscheduled remainder
                allocations.append(AllocationRow(
                    date=s_end,
                    resource=res.name,
                    issue_key=t.issue_key,
                    summary=f"UNSCHEDULED REMAINDER ~{round(remaining,2)}h",
                    hours=0.0,
                    sprint=sprint.upper(),
                    weekend_overflow=True,
                ))

    return allocations

# -------------------- Summaries & I/O --------------------

def summarize(allocations: List[AllocationRow], resources: Dict[str, Resource]) -> List[Dict]:
    by_res: Dict[str, Dict] = {}
    for row in allocations:
        res = by_res.setdefault(row.resource, {
            'resource': row.resource,
            'hours_total': 0.0,
            'hours_weekend': 0.0,
            'hours_weekday': 0.0,
            'days_utilized': set(),
        })
        res['hours_total'] += row.hours
        if row.weekend_overflow:
            res['hours_weekend'] += row.hours
        else:
            res['hours_weekday'] += row.hours
        if row.hours > 0:
            res['days_utilized'].add(row.date)

    result = []
    for name, data in by_res.items():
        r = resources.get(name)
        cap = r.sprint_bandwidth_hours if (r and r.sprint_bandwidth_hours is not None) else None
        util = None
        if cap and cap > 0:
            util = round(100.0 * data['hours_total'] / cap, 2)
        result.append({
            'resource': name,
            'hours_total': round(data['hours_total'], 2),
            'hours_weekday': round(data['hours_weekday'], 2),
            'hours_weekend_overflow': round(data['hours_weekend'], 2),
            'distinct_days_used': len(data['days_utilized']),
            'bandwidth_hours_reported': cap if cap is not None else '',
            'utilization_pct_vs_bandwidth': util if util is not None else '',
        })
    result.sort(key=lambda x: x['resource'])
    return result


def read_tasks_csv(path: str) -> List[Task]:
    tasks: List[Task] = []
    with open(path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            sp_raw = row.get('story_points', '').strip()
            if not sp_raw:
                raise ValueError(f"Missing story_points for row: {row}")
            sp = float(sp_raw)
            sd = row.get('start_date', '').strip()
            sd_parsed = None
            if sd:
                y, m, d = [int(x) for x in sd.split('-')]
                sd_parsed = date(y, m, d)
            tasks.append(Task(
                issue_key=row.get('issue_key', '').strip(),
                summary=row.get('summary', '').strip(),
                story_points=sp,
                assignee=row.get('assignee', '').strip(),
                sprint=(row.get('sprint') or '').strip() or None,
                start_date=sd_parsed,
            ))
    return tasks


def read_resources_csv(path: str) -> Dict[str, Resource]:
    resources: Dict[str, Resource] = {}
    with open(path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            leaves_raw = (row.get('leaves') or '').strip()
            leaves = []
            if leaves_raw:
                for token in leaves_raw.split(';'):
                    token = token.strip()
                    if token:
                        y, m, d = [int(x) for x in token.split('-')]
                        leaves.append(date(y, m, d))
            role = (row.get('role') or '').strip()
            dh = row.get('daily_hours')
            daily_hours = float(dh) if dh and dh.strip() else 8.0
            s_b = row.get('sprint_bandwidth_hours')
            bandwidth = float(s_b) if s_b and s_b.strip() else None
            name = row.get('resource', '').strip()
            resources[name] = Resource(
                name=name,
                role=role,
                daily_hours=daily_hours,
                sprint_bandwidth_hours=bandwidth,
                leaves=leaves,
            )
    return resources


def write_dump_csv(path: str, rows: List[AllocationRow]):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(["date", "resource", "issue_key", "summary", "hours", "sprint", "weekend_overflow"])
        for r in rows:
            w.writerow([r.date.isoformat(), r.resource, r.issue_key, r.summary, f"{r.hours:.2f}", r.sprint, 'Y' if r.weekend_overflow else ''])


def write_summary_csv(path: str, rows: List[Dict]):
    if not rows:
        with open(path, 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(["resource","hours_total","hours_weekday","hours_weekend_overflow","distinct_days_used","bandwidth_hours_reported","utilization_pct_vs_bandwidth"])
        return
    headers = list(rows[0].keys())
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write_summary_md(path: str, sprint: str, year: int, month: int, resources_summary: List[Dict]):
    import calendar as cal
    title = f"Sprint {sprint.upper()} Summary — {cal.month_name[month]} {year}"
    lines = [f"# {title}", ""]
    for r in resources_summary:
        lines.append(f"## {r['resource']}")
        lines.append(f"- Total hours: **{r['hours_total']}** (Weekday: {r['hours_weekday']}, Weekend overflow: {r['hours_weekend_overflow']})")
        if r['bandwidth_hours_reported'] != '':
            util = r['utilization_pct_vs_bandwidth']
            lines.append(f"- Bandwidth (reported): {r['bandwidth_hours_reported']} h → Utilization: {util}%")
        lines.append(f"- Distinct days utilized: {r['distinct_days_used']}")
        lines.append("")
    with open(path, 'w', encoding='utf-8') as f:
        f.write("
".join(lines))
