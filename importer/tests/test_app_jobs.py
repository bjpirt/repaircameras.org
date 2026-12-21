"""library_app.jobs: the Process Files run — a subprocess whose status lines and
log the page polls."""

import sys
import time

import pytest

from conftest import fake_process_command
from library_app import jobs


def process_job(command):
    """A job whose process run is `command`."""
    return jobs.ProcessJob({"process": command})


def wait_done(job, timeout=10):
    end = time.time() + timeout
    while job.running and time.time() < end:
        time.sleep(0.02)
    assert not job.running
    return job.view()


def wait_for(predicate, job, timeout=10):
    end = time.time() + timeout
    while not predicate(job.view()) and time.time() < end:
        time.sleep(0.02)
    assert predicate(job.view())


def test_status_lines_are_kept_apart_from_the_log():
    job = process_job(fake_process_command())
    job.start()
    view = wait_done(job)
    assert view["log"] == ["upload: 1 uploaded"]
    assert view["status"]["text"] == "Finished"
    assert view["returncode"] == 0 and view["finished"] >= view["started"]


def test_since_returns_only_new_lines():
    job = process_job([sys.executable, "-c", "for i in range(5): print(i)"])
    job.start()
    wait_done(job)
    assert job.view(3) == {**job.view(3), "log": ["3", "4"], "lines": 5}
    assert job.view(5)["log"] == []


def test_one_run_at_a_time():
    job = process_job(fake_process_command("import time; time.sleep(5)"))
    job.start()
    with pytest.raises(jobs.JobRunning):
        job.start()
    job.stop()
    wait_done(job)


def test_stop_interrupts_like_ctrl_c():
    script = ("import time\n"
              "try:\n"
              "    print('started', flush=True); time.sleep(30)\n"
              "except KeyboardInterrupt:\n"
              "    print('cleaned up', flush=True); raise SystemExit(130)\n")
    job = process_job(fake_process_command(script))
    job.start()
    wait_for(lambda v: v["log"] == ["started"], job)
    assert job.stop()
    assert job.view()["stopping"]
    view = wait_done(job)
    assert view["log"][-1] == "cleaned up" and view["returncode"] == 130
    assert not view["stopping"] and not job.stop()


def test_a_new_run_starts_clean():
    job = process_job(fake_process_command())
    job.start()
    wait_done(job)
    job.commands["process"] = [sys.executable, "-c", "print('second')"]
    job.start()
    assert wait_done(job)["log"] == ["second"]


def test_long_logs_are_trimmed_but_counts_stay_right(monkeypatch):
    monkeypatch.setattr(jobs, "MAX_LINES", 10)
    job = process_job([sys.executable, "-c", "for i in range(25): print(i)"])
    job.start()
    view = wait_done(job)
    assert view["lines"] == 25 and view["log"] == [str(i) for i in range(15, 25)]
    assert job.view(20)["log"] == ["20", "21", "22", "23", "24"]


def test_default_commands_scan_and_process_separately():
    job = jobs.ProcessJob()
    assert job.commands["scan"][1:] == ["-u", jobs.SCRIPT, "scan", "--backup",
                                        "--status-lines"]
    # The Process button doesn't scan: that's the Scan button's job.
    assert job.commands["process"][1:] == ["-u", jobs.SCRIPT, "process", "--no-scan",
                                           "--status-lines"]
    assert jobs.SCRIPT.endswith("process_library.py")


def test_the_view_says_which_run():
    job = jobs.ProcessJob({"scan": [sys.executable, "-c", "print('s')"]})
    assert job.view()["kind"] is None
    job.start("scan")
    assert wait_done(job)["kind"] == "scan"


def test_unknown_kind_refused():
    job = process_job([sys.executable, "-c", "pass"])
    with pytest.raises(ValueError):
        job.start("scan")
    assert not job.running and job.view()["started"] is None
