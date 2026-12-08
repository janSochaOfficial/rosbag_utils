#!/usr/bin/env bash
# Updates rosbag_util to the newest version on git origin:
#   1. fetches origin and lists the commits the current branch's upstream has and HEAD lacks,
#   2. fast-forwards to them; your own edits (e.g. to config/*.yaml) are stashed and put back,
#   3. runs scripts/setup.sh to pick up new dependencies and commands.
#
# Usage: scripts/update.sh [--check]   (from any folder)
#   --check   only report whether an update is available (exit code 0 up to date, 10 available)
set -euo pipefail

PROJECT_DIRECTORY="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
REMOTE_NAME="origin"
UPSTREAM_REFERENCE="@{upstream}"
EXIT_CODE_UPDATE_AVAILABLE=10

CHECK_ONLY=false

# ------------------------------------------------------------------------------ output helpers
if [[ -t 1 ]]; then
    BOLD=$'\e[1m' RED=$'\e[31m' GREEN=$'\e[32m' YELLOW=$'\e[33m' RESET=$'\e[0m'
else
    BOLD="" RED="" GREEN="" YELLOW="" RESET=""
fi

info() { printf '%s==>%s %s\n' "$BOLD" "$RESET" "$*"; }
success() { printf '%s✔%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '%swarning:%s %s\n' "$YELLOW" "$RESET" "$*" >&2; }

fail() {
    printf '\n%serror:%s %s\n' "$RED$BOLD" "$RESET" "$1" >&2
    shift
    for hint_line in "$@"; do
        printf '       %s\n' "$hint_line" >&2
    done
    exit 1
}

project_git() { git -C "$PROJECT_DIRECTORY" "$@"; }

parse_arguments() {
    local argument
    for argument in "$@"; do
        case "$argument" in
            --check) CHECK_ONLY=true ;;
            -h | --help)
                sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'
                exit 0
                ;;
            *) fail "unknown argument: $argument" "Usage: scripts/update.sh [--check]" ;;
        esac
    done
}

# ------------------------------------------------------------------------------ checks
check_git_checkout() {
    if ! command -v git >/dev/null 2>&1; then
        fail "git was not found." "Install it with:  sudo apt install git"
    fi
    if ! project_git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        fail "$PROJECT_DIRECTORY is not a git checkout, so it cannot be updated from origin." \
            "Install it again with scripts/install.sh to get an updatable copy."
    fi
    if ! project_git rev-parse --abbrev-ref "$UPSTREAM_REFERENCE" >/dev/null 2>&1; then
        fail "branch '$(project_git branch --show-current)' does not track a branch on $REMOTE_NAME." \
            "Switch to main (git -C $PROJECT_DIRECTORY switch main) or set an upstream."
    fi
}

fetch_origin() {
    info "Fetching $REMOTE_NAME"
    project_git fetch --quiet "$REMOTE_NAME" ||
        fail "could not fetch $REMOTE_NAME (see the git output above)."
}

count_commits() {
    project_git rev-list --count "$1"
}

# ------------------------------------------------------------------------------ update
fast_forward() {
    # --autostash keeps local edits such as a customised config/*.yaml
    if ! project_git merge --ff-only --autostash --quiet "$UPSTREAM_REFERENCE"; then
        fail "the update could not be applied (see the git output above)." \
            "If your own changes conflict with it, git kept them in the stash:" \
            "  git -C $PROJECT_DIRECTORY status && git -C $PROJECT_DIRECTORY stash list"
    fi
}

run_setup() {
    info "Running scripts/setup.sh for new dependencies and commands"
    echo
    bash "$PROJECT_DIRECTORY/scripts/setup.sh"
}

# ------------------------------------------------------------------------------ main
main() {
    parse_arguments "$@"
    check_git_checkout
    fetch_origin

    local upstream_name behind_count ahead_count
    upstream_name="$(project_git rev-parse --abbrev-ref "$UPSTREAM_REFERENCE")"
    behind_count="$(count_commits "HEAD..$UPSTREAM_REFERENCE")"
    ahead_count="$(count_commits "$UPSTREAM_REFERENCE..HEAD")"

    if ((behind_count == 0)); then
        success "rosbag_util is up to date with $upstream_name"
        return 0
    fi

    info "$behind_count new commit(s) on $upstream_name:"
    project_git log --oneline --no-decorate "HEAD..$UPSTREAM_REFERENCE" | sed 's/^/    /'
    if [[ "$CHECK_ONLY" == true ]]; then
        echo "    to update:  $PROJECT_DIRECTORY/scripts/update.sh"
        return "$EXIT_CODE_UPDATE_AVAILABLE"
    fi
    if ((ahead_count > 0)); then
        fail "your branch also has $ahead_count commit(s) that are not on $upstream_name." \
            "Merge or rebase them yourself:  git -C $PROJECT_DIRECTORY pull --rebase"
    fi

    fast_forward
    success "Updated to $(project_git log -1 --format='%h %s')"
    run_setup
}

# exit right away: bash reads scripts while running them, and the update may replace this file
main "$@"
exit $?
