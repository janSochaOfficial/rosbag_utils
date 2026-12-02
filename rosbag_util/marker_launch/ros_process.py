"""A ROS command run in its own process group with its output in a log file."""

import contextlib
import os
import re
import signal
import subprocess
import time

POLL_INTERVAL_S = 0.5
LOG_TAIL_LINES = 15


class RosProcessError(RuntimeError):
    pass


class RosProcess:
    def __init__(self, name, command, log_directory, environment):
        self.name = name
        self.log_path = os.path.join(log_directory, f"{name}.log")
        with open(self.log_path, "wb") as log_file:
            # own session: SIGINT reaches every child (launch nodes, detector processes)
            self.process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                env=environment,
                start_new_session=True,
            )

    def is_running(self):
        return self.process.poll() is None

    def log_tail(self):
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as log_file:
                lines = log_file.read().splitlines()
        except OSError:
            return ""
        return "\n".join(lines[-LOG_TAIL_LINES:])

    def fail(self, problem):
        raise RosProcessError(f"{self.name} {problem}, see {self.log_path}:\n{self.log_tail()}")

    def require_running(self):
        if not self.is_running():
            self.fail(f"exited early with code {self.process.returncode}")

    def wait_running(self, duration_s):
        """Waits duration_s, failing as soon as the process exits."""
        deadline = time.monotonic() + duration_s
        while time.monotonic() < deadline:
            self.require_running()
            time.sleep(POLL_INTERVAL_S)
        self.require_running()

    def wait_for_log_line(self, pattern, timeout_s):
        expression = re.compile(pattern)
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.require_running()
            with open(self.log_path, encoding="utf-8", errors="replace") as log_file:
                if any(expression.search(line) for line in log_file):
                    return
            time.sleep(POLL_INTERVAL_S)
        self.fail(f"printed no line matching '{pattern}' within {timeout_s:.0f} s")

    def wait_finished(self, timeout_s):
        try:
            return_code = self.process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            self.stop(timeout_s)
            self.fail(f"did not finish within {timeout_s:.0f} s")
        if return_code != 0:
            self.fail(f"failed with code {return_code}")

    def stop(self, timeout_s):
        """SIGINT to the whole group, then SIGTERM, then SIGKILL, each after timeout_s."""
        for stop_signal in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
            if not self.is_running():
                break
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.process.pid, stop_signal)
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.process.wait(timeout=timeout_s)
        # children can outlive the group leader; make sure none is left behind
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.process.pid, signal.SIGKILL)
