
from __future__ import annotations
import argparse
from datetime import date
import os
from .scheduler import (
    read_tasks_csv, read_resources_csv, schedule_tasks, summarize,
    write_dump_csv, write_summary_csv, write_summary_md,
    validate_sprint_cap_and_weights
)

def parse_args():
    p = argparse.ArgumentParser(description="Sprint timesheet planner (FN1/FN2)")
    p.add_argument('--month', required=True, help='YYYY-MM (e.g., 2026-02)')
    p.add_argument('--sprint', required=True, choices=['FN1','FN2','fn1','fn2'])
    p.add_argument('--tasks', required=True, help='Path to tasks.csv')
    p.add_argument('--resources', required=True, help='Path to resources.csv')
    p.add_argument('--out', default='dist', help='Output directory (default: dist)')
    p.add_argument('--seed', type=int, default=None, help='Random seed for weekend placement')
    p.add_argument('--role-weights', default='examples/role_weights.yaml', help='Path to role weights YAML (default: examples/role_weights.yaml)')
    return p.parse_args()

def main():
    args = parse_args()
    year, month = [int(x) for x in args.month.split('-')]
    os.makedirs(args.out, exist_ok=True)

    tasks = read_tasks_csv(args.tasks)
    resources = read_resources_csv(args.resources)

    # Validate sprint cap & role weights; emit report
    rb_path, warnings = validate_sprint_cap_and_weights(tasks, resources, args.sprint, args.role_weights, args.out, year, month)

    alloc = schedule_tasks(tasks, resources, year, month, args.sprint, seed=args.seed)
    res_sum = summarize(alloc, resources)

    dump_path = os.path.join(args.out, 'dump.csv')
    summary_path = os.path.join(args.out, 'summary.csv')
    md_path = os.path.join(args.out, 'summary.md')

    write_dump_csv(dump_path, alloc)
    write_summary_csv(summary_path, res_sum)
    write_summary_md(md_path, args.sprint, year, month, res_sum)

    print(f"Wrote: {dump_path}
Wrote: {summary_path}
Wrote: {md_path}
Wrote: {rb_path}")

if __name__ == '__main__':
    main()
