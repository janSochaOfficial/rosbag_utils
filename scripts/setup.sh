#!/usr/bin/env bash
# Sets up rosbag_util for the current user:
#   1. creates a virtual environment in <project>/.venv and installs the dependencies,
#   2. writes a launcher for each programs/bag_*.py into <project>/bin (run with the venv's Python),
#   3. symlinks those launchers into ~/.local/bin as rosbag_<name> (no extension),
#   4. in a git checkout, enables the ruff pre-commit hook from .githooks.
#
# Usage: scripts/setup.sh  (from any folder)
set -euo pipefail

PROJECT_DIRECTORY="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
VENV_DIRECTORY="$PROJECT_DIRECTORY/.venv"
LAUNCHER_DIRECTORY="$PROJECT_DIRECTORY/bin"
USER_BIN_DIRECTORY="$HOME/.local/bin"
MINIMUM_PYTHON_VERSION="3.10"
PATH_EXPORT_LINE='export PATH="$HOME/.local/bin:$PATH"'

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

# Asks a yes/no question, default yes. Answers "no" when there is no terminal to ask on.
ask_yes_no() {
    local answer
    if [[ ! -t 0 ]]; then
        warn "not running in a terminal, assuming 'no' for: $1"
        return 1
    fi
    read -r -p "$1 [Y/n] " answer
    [[ -z "$answer" || "$answer" =~ ^[Yy] ]]
}

# ------------------------------------------------------------------------------ python checks
check_python() {
    if ! command -v python3 >/dev/null 2>&1; then
        fail "python3 was not found." \
            "Install it with:  sudo apt install python3 python3-venv python3-pip"
    fi

    if ! python3 -c "import sys; sys.exit(sys.version_info < (${MINIMUM_PYTHON_VERSION/./, }))"; then
        fail "python3 is $(python3 -V 2>&1 | cut -d' ' -f2), rosbag_util needs $MINIMUM_PYTHON_VERSION or newer."
    fi

    # Debian/Ubuntu ship venv and pip (ensurepip) as separate packages
    if ! python3 -c "import venv, ensurepip" >/dev/null 2>&1; then
        local python_minor
        python_minor="$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
        fail "python3 cannot create virtual environments with pip (venv / ensurepip missing)." \
            "Install it with:  sudo apt install python3-venv python3-pip" \
            "(or the versioned package: sudo apt install python${python_minor}-venv)"
    fi
}

# ------------------------------------------------------------------------------ venv
# Prints [project].dependencies of pyproject.toml, space separated. The project itself is not
# pip-installed: the programs are run from the project folder.
read_dependencies() {
    "$VENV_DIRECTORY/bin/python" - "$PROJECT_DIRECTORY/pyproject.toml" <<'PYTHON'
import re
import sys

with open(sys.argv[1], encoding="utf-8") as pyproject_file:
    text = pyproject_file.read()
try:
    import tomllib

    dependencies = tomllib.loads(text)["project"]["dependencies"]
except ImportError:  # Python 3.10 has no tomllib
    match = re.search(r"^dependencies\s*=\s*\[(.*?)\]", text, re.MULTILINE | re.DOTALL)
    dependencies = re.findall(r"[\"']([^\"']+)[\"']", match.group(1))
print(" ".join(dependencies))
PYTHON
}

create_venv() {
    if [[ -x "$VENV_DIRECTORY/bin/python" ]]; then
        info "Using existing virtual environment $VENV_DIRECTORY"
    else
        info "Creating virtual environment in $VENV_DIRECTORY"
        # system site packages stay visible so the venv sees the ROS 2 Python modules
        # (rosbag2_py, message packages) and the system NumPy they were built against
        python3 -m venv --system-site-packages "$VENV_DIRECTORY" ||
            fail "could not create the virtual environment in $VENV_DIRECTORY."
    fi

    if ! "$VENV_DIRECTORY/bin/python" -m pip --version >/dev/null 2>&1; then
        fail "pip is not available inside the virtual environment." \
            "Install it with:  sudo apt install python3-pip python3-venv" \
            "then remove $VENV_DIRECTORY and run this script again."
    fi

    local dependencies
    dependencies="$(read_dependencies)" ||
        fail "could not read the dependencies from $PROJECT_DIRECTORY/pyproject.toml."

    info "Installing dependencies: $dependencies"
    "$VENV_DIRECTORY/bin/python" -m pip install --quiet --upgrade pip ||
        warn "could not upgrade pip, continuing with the bundled version"
    # word splitting is intended: one argument per requirement
    # shellcheck disable=SC2086
    "$VENV_DIRECTORY/bin/python" -m pip install --quiet $dependencies ||
        fail "installing the dependencies failed (see the pip output above)."
    success "Dependencies installed"
}

# ------------------------------------------------------------------------------ ~/.local/bin
ensure_user_bin_directory() {
    if [[ -d "$USER_BIN_DIRECTORY" ]]; then
        return
    fi
    if ask_yes_no "$USER_BIN_DIRECTORY does not exist. Create it?"; then
        mkdir -p "$USER_BIN_DIRECTORY"
        success "Created $USER_BIN_DIRECTORY"
    else
        fail "$USER_BIN_DIRECTORY is needed for the rosbag_* commands." \
            "Create it yourself or re-run the script and answer 'y'."
    fi
}

shell_rc_file() {
    case "$(basename "${SHELL:-}")" in
        zsh) echo "${ZDOTDIR:-$HOME}/.zshrc" ;;
        bash) echo "$HOME/.bashrc" ;;
        *) echo "$HOME/.profile" ;;
    esac
}

ensure_user_bin_on_path() {
    case ":$PATH:" in
        *":$USER_BIN_DIRECTORY:"*) return ;;
    esac

    local rc_file
    rc_file="$(shell_rc_file)"
    if grep -qsF "$PATH_EXPORT_LINE" "$rc_file"; then
        warn "$USER_BIN_DIRECTORY is already added in $rc_file but this shell has not loaded it yet;"
        warn "open a new terminal or run:  source $rc_file"
        return
    fi

    if ask_yes_no "$USER_BIN_DIRECTORY is not in your PATH. Add it to $rc_file?"; then
        printf '\n# added by rosbag_util setup.sh\n%s\n' "$PATH_EXPORT_LINE" >>"$rc_file"
        success "Added $USER_BIN_DIRECTORY to PATH in $rc_file"
        warn "open a new terminal or run:  source $rc_file"
    else
        warn "the rosbag_* commands will only work with their full path: $USER_BIN_DIRECTORY/rosbag_*"
    fi
}

# ------------------------------------------------------------------------------ commands
write_launcher() {
    local program_path="$1" launcher_path="$2"
    cat >"$launcher_path" <<EOF
#!/usr/bin/env bash
# Generated by setup.sh: runs $(basename "$program_path") with the project's virtual environment.
exec "$VENV_DIRECTORY/bin/python" "$program_path" "\$@"
EOF
    chmod +x "$launcher_path"
}

install_commands() {
    mkdir -p "$LAUNCHER_DIRECTORY"
    local program_path program_name command_name launcher_path link_path
    for program_path in "$PROJECT_DIRECTORY"/programs/bag_*.py; do
        program_name="$(basename "$program_path" .py)"     # bag_search
        command_name="rosbag_${program_name#bag_}"          # rosbag_search
        launcher_path="$LAUNCHER_DIRECTORY/$command_name"
        link_path="$USER_BIN_DIRECTORY/$command_name"

        write_launcher "$program_path" "$launcher_path"

        if [[ -e "$link_path" && ! -L "$link_path" ]]; then
            warn "$link_path exists and is not a symlink, skipping $command_name"
            continue
        fi
        ln -sfn "$launcher_path" "$link_path"
        success "$command_name -> $launcher_path"
    done
}

# ------------------------------------------------------------------------------ git hooks
enable_git_hooks() {
    if ! git -C "$PROJECT_DIRECTORY" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        return # installed from an archive, not a git checkout
    fi
    git -C "$PROJECT_DIRECTORY" config core.hooksPath .githooks
    success "Enabled the git hooks in .githooks (ruff check before each commit)"
    if [[ ! -x "$VENV_DIRECTORY/bin/ruff" ]] && ! command -v ruff >/dev/null 2>&1; then
        warn "ruff is not installed, so commits that touch Python files will be refused."
        warn "install it with:  $VENV_DIRECTORY/bin/pip install ruff==0.17.6"
    fi
}

# ------------------------------------------------------------------------------ main
main() {
    check_python
    create_venv
    ensure_user_bin_directory
    install_commands
    ensure_user_bin_on_path
    enable_git_hooks
    echo
    success "${BOLD}rosbag_util installed.${RESET} Commands: $(cd "$LAUNCHER_DIRECTORY" && echo rosbag_*)"
    echo "    rosbag_motion, rosbag_recap and rosbag_images also need a sourced ROS 2 environment, e.g.:"
    echo "    source /opt/ros/jazzy/setup.zsh"
}

main "$@"
