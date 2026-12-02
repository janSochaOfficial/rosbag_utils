#!/usr/bin/env bash
# Installs rosbag_util for the current user:
#   1. checks whether the rosbag_* commands are already installed and stops if they are,
#   2. asks where to put the project: ~/.local/rosbag_util (recommended) or ./rosbag_util,
#   3. clones the repository there (or updates an existing clone),
#   4. runs scripts/setup.sh from the clone (venv, dependencies, ~/.local/bin commands).
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/janSochaOfficial/rosbag_utils/main/scripts/install.sh | bash
#   or, from a downloaded copy:  bash install.sh
#
# Environment overrides:
#   ROSBAG_UTIL_REPOSITORY  git URL to clone (default: the GitHub repository below)
#   ROSBAG_UTIL_BRANCH      branch to clone (default: main)
set -euo pipefail

REPOSITORY_URL="${ROSBAG_UTIL_REPOSITORY:-https://github.com/janSochaOfficial/rosbag_utils.git}"
REPOSITORY_BRANCH="${ROSBAG_UTIL_BRANCH:-main}"
CLONE_FOLDER_NAME="rosbag_util"
RECOMMENDED_PARENT_DIRECTORY="$HOME/.local"
USER_BIN_DIRECTORY="$HOME/.local/bin"
COMMAND_NAMES=(rosbag_search rosbag_motion rosbag_images)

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

# True when there is a terminal to ask questions on. With `curl ... | bash` stdin is the
# script itself, so questions are read from /dev/tty instead.
has_terminal() {
    { : </dev/tty; } 2>/dev/null
}

# ------------------------------------------------------------------------------ checks
# Prints the path of an installed rosbag_* command, or nothing.
find_command() {
    local command_name="$1"
    if command -v "$command_name" >/dev/null 2>&1; then
        command -v "$command_name"
    elif [[ -x "$USER_BIN_DIRECTORY/$command_name" ]]; then
        echo "$USER_BIN_DIRECTORY/$command_name"
    fi
}

# Stops with a message when every rosbag_* command is already installed.
check_already_installed() {
    local command_name command_path missing_count=0
    for command_name in "${COMMAND_NAMES[@]}"; do
        command_path="$(find_command "$command_name")"
        if [[ -z "$command_path" ]]; then
            missing_count=$((missing_count + 1))
        fi
    done

    if ((missing_count == ${#COMMAND_NAMES[@]})); then
        return # nothing installed yet
    fi
    if ((missing_count > 0)); then
        warn "some rosbag_* commands are installed but not all, installing again"
        return
    fi

    # launcher symlink -> <project>/bin/rosbag_search, so the project is two levels up
    local launcher_path project_directory
    launcher_path="$(readlink -f "$(find_command "${COMMAND_NAMES[0]}")")"
    project_directory="$(dirname "$(dirname "$launcher_path")")"
    success "rosbag_util is already installed: ${COMMAND_NAMES[*]}"
    echo "    project folder: $project_directory"
    echo "    to update it:   git -C $project_directory pull && $project_directory/scripts/setup.sh"
    exit 0
}

check_git() {
    if ! command -v git >/dev/null 2>&1; then
        fail "git was not found." "Install it with:  sudo apt install git"
    fi
}

# ------------------------------------------------------------------------------ location
# Prints the folder to clone into, after asking the user. Prompts go to stderr so they are not
# captured by the caller's $(...).
choose_install_directory() {
    local recommended="$RECOMMENDED_PARENT_DIRECTORY/$CLONE_FOLDER_NAME"
    local current="$PWD/$CLONE_FOLDER_NAME"

    if ! has_terminal; then
        warn "not running in a terminal, installing to the recommended folder $recommended"
        echo "$recommended"
        return
    fi

    {
        echo
        echo "Where should rosbag_util be installed?"
        echo "  1) $recommended   ${GREEN}(recommended)${RESET}"
        echo "  2) $current"
    } >&2

    local answer
    while true; do
        read -r -p "Choose [1/2, default 1]: " answer </dev/tty
        case "$answer" in
            "" | 1) echo "$recommended"; return ;;
            2) echo "$current"; return ;;
            *) echo "Please answer 1 or 2." >&2 ;;
        esac
    done
}

# ------------------------------------------------------------------------------ clone
clone_or_update() {
    local install_directory="$1"

    if [[ -d "$install_directory/.git" ]]; then
        info "Updating existing clone in $install_directory"
        git -C "$install_directory" pull --ff-only ||
            fail "could not update $install_directory." \
                "Resolve it by hand (git status) or remove the folder and run this script again."
        return
    fi

    if [[ -e "$install_directory" ]] && [[ -n "$(ls -A "$install_directory" 2>/dev/null)" ]]; then
        fail "$install_directory exists and is not a rosbag_util clone." \
            "Move it away or choose the other location."
    fi

    info "Cloning $REPOSITORY_URL into $install_directory"
    mkdir -p "$(dirname "$install_directory")"
    git clone --branch "$REPOSITORY_BRANCH" "$REPOSITORY_URL" "$install_directory" ||
        fail "cloning $REPOSITORY_URL failed (see the git output above)."
    success "Cloned into $install_directory"
}

run_setup() {
    local setup_script="$1/scripts/setup.sh"
    if [[ ! -f "$setup_script" ]]; then
        fail "$setup_script was not found in the clone."
    fi
    info "Running $setup_script"
    echo
    # give setup.sh the terminal for its yes/no questions, even under `curl ... | bash`
    if has_terminal; then
        bash "$setup_script" </dev/tty
    else
        bash "$setup_script"
    fi
}

# ------------------------------------------------------------------------------ main
main() {
    check_already_installed
    check_git
    local install_directory
    install_directory="$(choose_install_directory)"
    clone_or_update "$install_directory"
    run_setup "$install_directory"
}

main "$@"
