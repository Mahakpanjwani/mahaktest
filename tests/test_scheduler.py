from timesheet_planner.scheduler import read_tasks_csv, read_resources_csv, schedule_tasks, summarize, validate_sprint_cap_and_weights

def test_basic_schedule_and_role_report():
    tasks = read_tasks_csv('examples/tasks.csv')
    resources = read_resources_csv('examples/resources.csv')
    rb_path, warnings = validate_sprint_cap_and_weights(tasks, resources, 'FN2', 'examples/role_weights.yaml', 'dist', 2026, 2)
    alloc = schedule_tasks(tasks, resources, 2026, 2, 'FN2', seed=0)
    assert len(alloc) > 0
    res = summarize(alloc, resources)
    assert any(r['resource'] == 'Shreya' for r in res)
