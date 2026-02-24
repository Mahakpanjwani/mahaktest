# Timesheet Planner: Role Weights + 110 SP Sprint Cap

This PR adds:

- **Role-aware reporting** (Frontend, Backend, QA, BA, HTML, DBA)
- **110 SP sprint cap** (warning if tasks exceed or fall short)
- **Role Balance Report** (`dist/role_balance.md`) comparing actual SP by role vs configured targets
- Keeps existing outputs: `dump.csv`, `summary.csv`, `summary.md`

## How to run

```bash
python -m timesheet_planner.cli   --month 2026-02   --sprint FN2   --tasks examples/tasks.csv   --resources examples/resources.csv   --out dist   --seed 42   --role-weights examples/role_weights.yaml
```

### Notes
- 1 SP = 4 hours, 8 hours/day per resource, weekdays first, weekend overflow randomized (seed supported).
- `resources.csv` now includes a **role** column.
- Edit `examples/role_weights.yaml` if you need to tweak the role split.
- If you'd like strict enforcement (fail when >110 SP), I can add a `--strict-cap` flag.
