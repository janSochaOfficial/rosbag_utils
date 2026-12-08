#!/usr/bin/env bash
# Uninstalls rosbag_util for the current user, undoing what setup.sh did:
#   1. removes the rosbag_* symlinks in ~/.local/bin that point into this project,
#   2. asks whether to remove the PATH line setup.sh added to your shell rc file
#      (default no: other programs may use ~/.local/bin too),
#   3. asks whether to delete the whole project folder (default no). When it is kept, only the
#      files setup.sh generated (.venv, bin) and the git hooks setting are removed, and it asks
#      whether to delete the result cache (.cache) too.
#
# Usage: scripts/uninstall.sh [--yes]   (from any folder)
#   --yes, -y   answer yes to every question (removes everything, no prompts)
set -euo pipefail

PROJECT_DIRECTORY="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
VENV_DIRECTORY="$PROJECT_DIRECTORY/.venv"
LAUNCHER_DIRECTORY="$PROJECT_DIRECTORY/bin"
CACHE_DIRECTORY="$PROJECT_DIRECTORY/.cache"
USER_BIN_DIRECTORY="$HOME/.local/bin"
PATH_EXPORT_LINE='export PATH="$HOME/.local/bin:$PATH"'
PATH_COMMENT_LINE='# added by rosbag_util setup.sh'
GIT_HOOKS_PATH=".githooks"
PROJECT_NAME="rosbag_util"

ASSUME_YES=false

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

# Asks a yes/no question, default no. Answers yes with --yes, and no when there is no terminal.
ask_yes_no() {
    local answer
    if [[ "$ASSUME_YES" == true ]]; then
        return 0
    fi
    if [[ ! -t 0 ]]; then
        warn "not running in a terminal, assuming 'no' for: $1"
        return 1
    fi
    read -r -p "$1 [y/N] " answer
    [[ "$answer" =~ ^[Yy] ]]
}

parse_arguments() {
    local argument
    for argument in "$@"; do
        case "$argument" in
            -y | --yes) ASSUME_YES=true ;;
            -h | --help)
                sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'
                exit 0
                ;;
            *) fail "unknown argument: $argument" "Usage: scripts/uninstall.sh [--yes]" ;;
        esac
    done
}

# Refuses to run anywhere but a rosbag_util project folder, since it may delete that folder.
check_project_directory() {
    if ! grep -qs "^name = \"$PROJECT_NAME\"" "$PROJECT_DIRECTORY/pyproject.toml"; then
        fail "$PROJECT_DIRECTORY does not look like the $PROJECT_NAME project." \
            "Run the uninstall.sh that is inside the installed project's scripts folder."
    fi
}

# ------------------------------------------------------------------------------ commands
# Removes ~/.local/bin/rosbag_* only when it is a symlink into this project's bin folder.
remove_commands() {
    local link_path link_target removed_count=0
    for link_path in "$USER_BIN_DIRECTORY"/rosbag_*; do
        [[ -L "$link_path" ]] || continue
        link_target="$(readlink "$link_path")"
        if [[ "$link_target" != "$LAUNCHER_DIRECTORY/"* ]]; then
            warn "$link_path points to $link_target, not to this project, keeping it"
            continue
        fi
        rm -f "$link_path"
        success "Removed $link_path"
        removed_count=$((removed_count + 1))
    done
    if ((removed_count == 0)); then
        info "No rosbag_* commands of this project found in $USER_BIN_DIRECTORY"
    fi
}

# ------------------------------------------------------------------------------ PATH line
# Prints every shell rc file that contains the block setup.sh appended.
find_rc_files_with_path_line() {
    local rc_file
    for rc_file in "${ZDOTDIR:-$HOME}/.zshrc" "$HOME/.bashrc" "$HOME/.profile"; do
        if grep -qsxF "$PATH_COMMENT_LINE" "$rc_file"; then
            echo "$rc_file"
        fi
    done
}

# Deletes the comment line, the export line right after it and the blank line before it.
remove_path_block() {
    local rc_file="$1" cleaned_text
    cleaned_text="$(awk -v comment="$PATH_COMMENT_LINE" -v export_line="$PATH_EXPORT_LINE" '
        $0 == comment { skip_export = 1; held_blank = 0; next }
        skip_export && $0 == export_line { skip_export = 0; next }
        { skip_export = 0 }
        held_blank { print ""; held_blank = 0 }
        $0 == "" { held_blank = 1; next }
        { print }
        END { if (held_blank) print "" }
    ' "$rc_file")"
    # writing through the existing file keeps its permissions and any symlink to it
    printf '%s\n' "$cleaned_text" >"$rc_file"
}

remove_path_lines() {
    local rc_file
    while IFS= read -r rc_file; do
        [[ -n "$rc_file" ]] || continue
        if ask_yes_no "Remove the ~/.local/bin PATH line setup.sh added to $rc_file? (other programs may need it)"; then
            remove_path_block "$rc_file"
            success "Removed the PATH line from $rc_file"
        else
            info "Kept the PATH line in $rc_file"
        fi
    done < <(find_rc_files_with_path_line)
}

# ------------------------------------------------------------------------------ project folder
# Warns about work that would be lost by deleting a git checkout.
warn_about_unsaved_git_work() {
    if ! git -C "$PROJECT_DIRECTORY" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        return
    fi
    if [[ -n "$(git -C "$PROJECT_DIRECTORY" status --porcelain 2>/dev/null)" ]]; then
        warn "$PROJECT_DIRECTORY has uncommitted changes"
    fi
    if [[ -n "$(git -C "$PROJECT_DIRECTORY" log --branches --not --remotes --oneline 2>/dev/null)" ]]; then
        warn "$PROJECT_DIRECTORY has commits that are not pushed"
    fi
    if [[ -n "$(ls -A "$PROJECT_DIRECTORY/launch" 2>/dev/null | grep -vx README.md)" ]]; then
        warn "$PROJECT_DIRECTORY/launch has your own launch files (they are not in git)"
    fi
}

delete_project_directory() {
    rm -rf "$PROJECT_DIRECTORY"
    success "Deleted $PROJECT_DIRECTORY"
    case "$PWD/" in
        "$PROJECT_DIRECTORY/"*) warn "your shell is still in the deleted folder, run:  cd ~" ;;
    esac
}

# Keeps the sources but removes what setup.sh generated.
clean_project_directory() {
    rm -rf "$VENV_DIRECTORY" "$LAUNCHER_DIRECTORY"
    success "Removed $VENV_DIRECTORY and $LAUNCHER_DIRECTORY"

    if [[ "$(git -C "$PROJECT_DIRECTORY" config --local core.hooksPath 2>/dev/null)" == "$GIT_HOOKS_PATH" ]]; then
        git -C "$PROJECT_DIRECTORY" config --local --unset core.hooksPath
        success "Disabled the git hooks in $GIT_HOOKS_PATH"
    fi

    if [[ -d "$CACHE_DIRECTORY" ]] && ask_yes_no "Delete the result cache $CACHE_DIRECTORY too?"; then
        rm -rf "$CACHE_DIRECTORY"
        success "Removed $CACHE_DIRECTORY"
    fi
}

handle_project_directory() {
    echo
    warn_about_unsaved_git_work
    if ask_yes_no "Delete the whole project folder $PROJECT_DIRECTORY?"; then
        delete_project_directory
    else
        info "Keeping $PROJECT_DIRECTORY"
        clean_project_directory
        echo "    to install it again:  $PROJECT_DIRECTORY/scripts/setup.sh"
    fi
}

# ------------------------------------------------------------------------------ main
main() {
    parse_arguments "$@"
    check_project_directory
    info "Uninstalling rosbag_util from $PROJECT_DIRECTORY"
    remove_commands
    remove_path_lines
    handle_project_directory
    echo
    success "${BOLD}rosbag_util uninstalled.${RESET}"
}

main "$@"
