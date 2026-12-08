"""Tells the user when git origin has commits the installed checkout does not have yet.

Every command compares HEAD with its upstream branch (e.g. origin/main) as last fetched, which
only reads the local repository. Fetching origin itself runs detached in the background at most
once per update_check.fetch_interval_hours, so a command never waits for the network; an update
found by that fetch is reported from the next command on.
"""

import os
import subprocess
import sys
import time

from rosbag_util.settings import (
    CACHE_DIRECTORY,
    PROJECT_DIRECTORY,
    UPDATE_CHECK_ENABLED,
    UPDATE_FETCH_INTERVAL_HOURS,
)

REMOTE_NAME = "origin"
UPSTREAM_REFERENCE = "@{upstream}"
LOCAL_GIT_TIMEOUT_SECONDS = 2.0
SECONDS_PER_HOUR = 3600
FETCH_STAMP_PATH = os.path.join(CACHE_DIRECTORY, "update_check", "last_fetch")
UPDATE_SCRIPT_PATH = os.path.join(PROJECT_DIRECTORY, "scripts", "update.sh")
# never let a background fetch ask for a password or SSH passphrase
NON_INTERACTIVE_GIT_ENVIRONMENT = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_ASKPASS": "",
    "SSH_ASKPASS_REQUIRE": "never",
}
NON_INTERACTIVE_SSH_COMMAND = "ssh -o BatchMode=yes"


def run_git(*git_arguments: str) -> str | None:
    """Runs a quick local git command in the project; returns its output, or None on failure."""
    try:
        result = subprocess.run(
            ["git", "-C", PROJECT_DIRECTORY, *git_arguments],
            capture_output=True,
            text=True,
            timeout=LOCAL_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def fetch_is_due() -> bool:
    try:
        seconds_since_fetch = time.time() - os.path.getmtime(FETCH_STAMP_PATH)
    except OSError:
        return True  # never fetched
    return seconds_since_fetch >= UPDATE_FETCH_INTERVAL_HOURS * SECONDS_PER_HOUR


def touch_fetch_stamp() -> None:
    os.makedirs(os.path.dirname(FETCH_STAMP_PATH), exist_ok=True)
    with open(FETCH_STAMP_PATH, "a", encoding="utf-8"):
        pass
    os.utime(FETCH_STAMP_PATH)


def start_background_fetch() -> None:
    """Starts `git fetch origin` detached from this process and its terminal."""
    environment = {**os.environ, **NON_INTERACTIVE_GIT_ENVIRONMENT}
    environment.setdefault("GIT_SSH_COMMAND", NON_INTERACTIVE_SSH_COMMAND)
    try:
        # stamped first, so commands started meanwhile do not fetch as well
        touch_fetch_stamp()
        subprocess.Popen(
            ["git", "-C", PROJECT_DIRECTORY, "fetch", "--quiet", REMOTE_NAME],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
            start_new_session=True,
        )
    except OSError:
        pass  # no git or unwritable cache: skip quietly, this is only a hint


def count_commits_behind() -> int:
    behind_count = run_git("rev-list", "--count", f"HEAD..{UPSTREAM_REFERENCE}")
    return int(behind_count) if behind_count and behind_count.isdigit() else 0


def notify_if_update_available() -> None:
    """Prints a one-line notice on stderr when origin is ahead. Never fails the command."""
    if not UPDATE_CHECK_ENABLED or not sys.stderr.isatty():
        return
    if run_git("rev-parse", "--abbrev-ref", UPSTREAM_REFERENCE) is None:
        return  # not a git checkout, or the branch tracks no remote branch
    if fetch_is_due():
        start_background_fetch()
    behind_count = count_commits_behind()
    if behind_count == 0:
        return
    commit_word = "commit" if behind_count == 1 else "commits"
    print(
        f"rosbag_util: an update is available ({behind_count} new {commit_word} on {REMOTE_NAME})."
        f" Run: {UPDATE_SCRIPT_PATH}",
        file=sys.stderr,
    )
