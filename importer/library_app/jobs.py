"""
The Scan and Process Files buttons: each runs a `process_library.py` command with
`--status-lines` as a subprocess and keeps its output for the page to poll. Scan
finds new files in raw-files/; process (which here skips its own scan, the slow
part) does everything after review.

A subprocess rather than a call into pipeline/, so the CLI stays the only
implementation, a run can be stopped without taking the app down, and a crash
in a run can't take the server with it. One run at a time, of either kind (both
rewrite library.json); merge-on-save makes it safe to keep editing records while it
goes.

Each output line is either a status line (pipeline/progress.py), which replaces
`status`, or a log line, which is appended to `log`. The page polls with
`since` = the number of lines it has, so each poll carries only the new ones.
"""

import os
import signal
import subprocess
import sys
import threading
import time

import process_library as pl
from pipeline import progress

SCRIPT = os.path.join(pl.MANUALS_ROOT, "process_library.py")
MAX_LINES = 20000           # a run over the whole library logs a few thousand

# What each button runs, after `python process_library.py`.
KINDS = {
    "scan": ["scan", "--backup", "--status-lines"],
    "process": ["process", "--no-scan", "--status-lines"],
}


class JobRunning(Exception):
    pass


class ProcessJob:
    def __init__(self, commands=None):
        """`commands` maps each kind to the command it runs (tests swap in stand-ins)."""
        self.commands = commands or {kind: [sys.executable, "-u", SCRIPT, *args]
                                     for kind, args in KINDS.items()}
        self.kind = None
        self._lock = threading.Lock()
        self._proc = None
        self._reset()

    def _reset(self):
        self.log = []
        self.dropped = 0                # lines dropped off the front past MAX_LINES
        self.status = {}
        self.started = self.finished = None
        self.returncode = None
        self.stopping = False

    @property
    def running(self) -> bool:
        return self._proc is not None and self.returncode is None

    def start(self, kind: str = "process"):
        if kind not in self.commands:
            raise ValueError(f"unknown run {kind!r}: expected one of {', '.join(self.commands)}")
        with self._lock:
            if self.running:
                raise JobRunning(f"a {self.kind} run is already in progress")
            self._reset()
            self.kind = kind
            self.started = time.time()
            self._proc = subprocess.Popen(
                self.commands[kind], cwd=pl.MANUALS_ROOT, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                bufsize=1, errors="replace", env={**os.environ, "PYTHONUNBUFFERED": "1"})
        threading.Thread(target=self._read, args=(self._proc,), daemon=True).start()

    def _read(self, proc):
        for line in proc.stdout:
            self._add(line.rstrip("\n"))
        code = proc.wait()
        with self._lock:
            self.returncode = code
            self.finished = time.time()

    def _add(self, line: str):
        status = progress.parse(line)
        with self._lock:
            if status is not None:
                self.status = status
                return
            self.log.append(line)
            if len(self.log) > MAX_LINES:
                excess = len(self.log) - MAX_LINES
                del self.log[:excess]
                self.dropped += excess

    def stop(self) -> bool:
        """Ask the run to stop. SIGINT, like Ctrl+C: Python unwinds, so temp dirs
        are cleaned up and a compression child is killed with it. Every stage
        saves per row, so nothing finished is lost."""
        with self._lock:
            if not self.running:
                return False
            self.stopping = True
            self._proc.send_signal(signal.SIGINT)
            return True

    def view(self, since: int = 0) -> dict:
        """State for the page, with the log lines after `since` (a line count)."""
        with self._lock:
            start = max(since - self.dropped, 0)
            return {
                "kind": self.kind,
                "running": self.running,
                "stopping": self.stopping and self.running,
                "started": self.started,
                "finished": self.finished,
                "returncode": self.returncode,
                "status": dict(self.status),
                "log": self.log[start:],
                "lines": self.dropped + len(self.log),
            }
