"""cron_sweeper_resume selects only the two paused sweeper ids (issue #3372)."""
from scripts.cron_sweeper_resume import ids_to_resume, job_is_paused


def test_a_paused_sweeper_is_selected_and_an_enabled_one_is_not():
    jobs = [
        {"id": "db0a3e1a3d7c", "enabled": True, "state": "scheduled"},
        {"id": "71c5192ebdba", "enabled": False, "state": "paused"},
        {"id": "cc5d2bd4083a", "enabled": False, "state": "paused"},
    ]
    assert ids_to_resume(jobs) == ["71c5192ebdba"]
    assert job_is_paused({"state": "paused"}) is True
    assert job_is_paused({"enabled": True, "state": "scheduled"}) is False
    assert job_is_paused({}) is False
