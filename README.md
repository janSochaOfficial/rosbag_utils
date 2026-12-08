# rosbag_util

Tools for finding and analysing ROS 2 bags:

- **`rosbag_search`**: indexes every bag under a folder and lets you filter them in a
  terminal UI by topics, duration, size and date. Exports the matching bag paths to a file.
- **`rosbag_motion`**: motion summary of bags computed from `/odom` (travel, offset, speed,
  acceleration, rotation). Prints a report and optionally writes a CSV.
- **`rosbag_recap`**: writes a `recap.json` and a short readable `recap.md` into each bag
  folder: the path from `/odom` as timed segments (straight lines, curves with turn radius,
  turns on the spot, stops) and every visualization marker with when it was shown and its
  content (text, position, colour). It can also run a launch file (e.g. a detector) on a
  replay of the bag and recap the markers it publishes.
- **`rosbag_images`**: browses the images of a bag in the terminal with
  [chafa](https://hpjansson.org/chafa/), jumping forward / backward by a set time step.

They work together: search for the bags you want, export the list, then analyse it.

## Quick setup

1. Install the system packages:

   ```bash
   sudo apt install git python3 python3-venv python3-pip python3-yaml python3-numpy chafa
   ```

2. Run the installer:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/janSochaOfficial/rosbag_utils/main/scripts/install.sh | bash
   ```

   It asks where to put the project: `~/.local/rosbag_util` (recommended) or `./rosbag_util`,
   clones it there and runs `scripts/setup.sh`. If the commands are already installed it only
   tells you where.

3. Open a new terminal (or `source` your shell rc file) and try it:

   ```bash
   rosbag_search ~/bags                       # filter, press Ctrl+E → filtered_bags.txt
   source /opt/ros/jazzy/setup.zsh            # motion / recap / images need ROS 2
   rosbag_motion --bag-list filtered_bags.txt --csv motion.csv --sort travel
   rosbag_recap --bag-list filtered_bags.txt  # writes <bag>/recap.json + recap.md
   rosbag_images ~/bags/some_bag
   ```

### Already cloned?

Run the setup script directly, from any folder:

```bash
scripts/setup.sh
```

It creates a virtual environment in `.venv`, installs the dependencies and adds `rosbag_search`,
`rosbag_motion`, `rosbag_recap` and `rosbag_images` to `~/.local/bin` as symlinks. If `~/.local/bin` is missing or
not in your `PATH`, it asks before creating it or adding it to your shell rc file. Run it again
after `git pull` to pick up new dependencies or programs.

### Update

```bash
~/.local/rosbag_util/scripts/update.sh          # or <project>/scripts/update.sh
~/.local/rosbag_util/scripts/update.sh --check  # only report, exit code 10 if an update exists
```

It fetches `origin`, lists the new commits, fast-forwards to them (your own edits, e.g. to
`config/*.yaml`, are stashed and put back) and runs `scripts/setup.sh` for new dependencies.
Every `rosbag_*` command also prints a one-line notice when `origin` has newer commits; turn it
off with `update_check.enabled: false` in `config/general.yaml`.

### Uninstall

```bash
~/.local/rosbag_util/scripts/uninstall.sh   # or <project>/scripts/uninstall.sh
```

It removes the `rosbag_*` commands from `~/.local/bin`, then asks whether to remove the `PATH`
line setup added to your shell rc file and whether to delete the project folder (both default to
no). If you keep the folder, only `.venv` and `bin` are removed, and it asks about the `.cache`
folder. It warns first if the folder has uncommitted changes, unpushed commits or your own launch
files. Pass `--yes` to remove everything without questions.

## Requirements

| Tool | Needs |
|------|-------|
| `rosbag_search` | Python ≥ 3.10, PyYAML. No ROS installation needed. |
| `rosbag_motion` | Python ≥ 3.10, PyYAML, NumPy, a sourced ROS 2 environment (`rosbag2_py`, `nav_msgs`). Tested on Jazzy. |
| `rosbag_recap` | Same as `rosbag_motion`. |
| `rosbag_images` | Same as `rosbag_motion` (with `sensor_msgs` instead of `nav_msgs`), plus `chafa`. |

## Documentation

- [docs/quickstart.md](docs/quickstart.md): a five-minute walkthrough of all four tools, with screenshots.
- [docs/usage.md](docs/usage.md): options, keys and output of each tool, configuration, damaged bags.
- [docs/development.md](docs/development.md): lint / format rules, git hooks, project layout.
