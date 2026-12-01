# rosbag_util

Tools for finding and analysing ROS 2 bags:

- **`programs/bag_search.py`**: indexes every bag under a folder and lets you filter them in a
  terminal UI by topics, duration, size and date. Exports the matching bag paths to a file.
- **`programs/bag_motion.py`**: motion summary of bags computed from `/odom` (travel, offset, speed,
  acceleration, rotation). Prints a report and optionally writes a CSV.
- **`programs/bag_images.py`**: browses the images of a bag in the terminal with
  [chafa](https://hpjansson.org/chafa/), jumping forward / backward by a set time step.

They work together: search for the bags you want, export the list, then analyse it.

```bash
python3 programs/bag_search.py ~/bags                     # filter, press Ctrl+E → filtered_bags.txt
source /opt/ros/jazzy/setup.zsh
python3 programs/bag_motion.py --bag-list filtered_bags.txt --csv motion.csv --sort travel
```

## Install

```bash
./install.sh
```

Creates a virtual environment in `.venv`, installs the dependencies and adds `rosbag_search`,
`rosbag_motion` and `rosbag_images` to `~/.local/bin` as symlinks. If `~/.local/bin` is missing or
not in your `PATH`, the script asks before creating it or adding it to your shell rc file.

## Requirements

| Tool | Needs |
|------|-------|
| `bag_search.py` | Python ≥ 3.10, PyYAML. No ROS installation needed. |
| `bag_motion.py` | Python ≥ 3.10, PyYAML, NumPy, a sourced ROS 2 environment (`rosbag2_py`, `nav_msgs`). Tested on Jazzy. |
| `bag_images.py` | Same as `bag_motion.py` (with `sensor_msgs` instead of `nav_msgs`), plus `chafa` (`sudo apt install chafa`). |

```bash
sudo apt install python3-yaml python3-numpy
```

## bag_search.py

```bash
python3 programs/bag_search.py FOLDER
```

The scan goes through `FOLDER` and every folder below it:

- A folder containing `metadata.yaml` is one bag (sqlite3 or MCAP storage). Path, duration,
  start date and topics come from that file; size is the total size of the folder.
- A loose `.db3` file without `metadata.yaml` is read directly with SQLite.
- If a `metadata.yaml` is damaged, the `.db3` files in that folder are tried instead.
- Bags that cannot be read are skipped and listed when you quit.

### Filters

| Filter | Behaviour |
|--------|-----------|
| Topics | Type to see suggestions: topics that start with the text first, then ones that contain it. Each topic you add is required, so only bags with **all** of them are shown. |
| Duration min / max [s] | Start at the shortest and longest duration found. |
| Size max [MB] | Starts at the largest bag. |
| Date from / to | Start at the earliest and latest bag start time. Format `YYYY-MM-DD HH:MM:SS`. |

In a value field, the first key you type replaces the value. A value that can't be read
turns red and is ignored until you fix it.

### Keys (defaults)

| Key | Action |
|-----|--------|
| ← / → | Switch filter |
| ↑ / ↓ | Topics: move through suggestions. Other filters: increase / decrease the value (1 s, 1 MB, 1 day), stopping at the min and max found |
| Tab | Topics: complete as far as all matches agree, e.g. `/c` → `/camera/`. Press again to cycle through the matches, like zsh |
| Enter | Add the highlighted or typed topic |
| Backspace | Delete a character. On an empty topic box it removes the last required topic |
| Del | Remove the last required topic |
| Ctrl+U | Clear the topic text, or reset a value to its default |
| Ctrl+R | Reset all filters |
| PgUp / PgDn | Scroll the results |
| Ctrl+E | Export: type a filename, Enter writes one absolute bag path per line, Esc cancels |
| Esc | Quit |

Exported files are written relative to the folder you started the program from (`~` works).
An existing file with the same name is overwritten.

### Without the UI (`--no-tui`)

Every filter can also be passed as an option. With `--no-tui` the matching bags are printed
instead of opening the UI; without it, the options prefill the UI.

```bash
python3 programs/bag_search.py ~/bags --no-tui --topic /odom --topic /camera/image_raw \
    --duration-min 30 --date-from 2024-05-01 > filtered_bags.txt
python3 programs/bag_search.py ~/bags --no-tui --size-max 500 --table
python3 programs/bag_search.py ~/bags --topic /odom          # opens the UI with /odom required
```

| Option | Meaning |
|--------|---------|
| `--no-tui` | Print the matching bags and exit |
| `--topic TOPIC` | Required topic; repeat for several (a bag needs all of them). An unknown topic prints a warning |
| `--duration-min` / `--duration-max SECONDS` | Duration bounds |
| `--size-max MB` | Largest size |
| `--date-from` / `--date-to DATE` | Start time bounds, as `YYYY-MM-DD HH:MM:SS` (`date_format`) or ISO, e.g. `2024-05-01` (= midnight) |
| `--table` | Print date, duration, size, topic count and path instead of only paths (`--no-tui` only) |
| `--output FILE` | Write the paths to FILE, like Ctrl+E (`--no-tui` only) |

By default one absolute path per line goes to stdout, ready for `bag_motion.py --bag-list`.
The match count, warnings and skipped bags go to stderr, and the indexing progress is shown
only when stderr is a terminal. Exit code is 0 when some bag matches, 1 when none does
(or no bags were found), 2 for a bad argument or a file that can't be written.

### Remote bags

Either run it on the remote machine (`ssh -t user@host python3 ~/rosbag_util/programs/bag_search.py /data/bags`),
or mount the folder with `sshfs user@host:/data/bags ~/remote_bags -o ro` and scan that.
Running it remotely is much faster for large archives.

## bag_motion.py

```bash
source /opt/ros/jazzy/setup.zsh
python3 programs/bag_motion.py [BAG_DIR ...] [--bag-list FILE] [--csv OUT.csv]
                      [--topic /odom] [--skip SECONDS] [--sort travel|accel|offset|rotation]
```

| Option | Meaning |
|--------|---------|
| `BAG_DIR ...` | Bag folders to analyse |
| `--bag-list FILE` | Text file with one bag path per line, e.g. a `bag_search` export. Blank lines and `#` comments are ignored; relative paths are resolved against the list file's folder. Can be given several times; duplicates are analysed once. |
| `--csv FILE` | One row per bag with every statistic. Bags that failed get a row with only `bag` and `error` filled in. |
| `--topic` | Odometry topic (default `/odom`) |
| `--skip SECONDS` | Ignore the start of each bag, where odometry heading often settles and looks like fast rotation |
| `--sort` | Also print a ranking table; the CSV follows the same order |

Odometry is resampled to 10 Hz and smoothed before differentiating, so GPS jitter and gaps
between messages don't show up as spikes in acceleration or yaw rate.

CSV columns: `bag, messages, duration_s, max_gap_s, long_gaps, travel_m, offset_m, offset_at,
speed_ms, speed_at, accel_ms2, accel_at, decel_ms2, decel_at, rot_dps, rot_at, total_turn_deg, error`.
The `*_at` columns are seconds from the start of the bag.

## bag_images.py

```bash
source /opt/ros/jazzy/setup.zsh
python3 programs/bag_images.py BAG_DIR [--topic TOPIC] [--step SECONDS] [--start SECONDS] [--list-topics]
```

| Option | Meaning |
|--------|---------|
| `--topic` | Image topic to show first (default: the first image topic, sorted by name) |
| `--step SECONDS` | Time jumped by one ← / → press (default `default_step_seconds`, 1 s) |
| `--start SECONDS` | Start this far into the bag |
| `--list-topics` | Print the bag's image topics and exit |

| Key | Action |
|-----|--------|
| ← / → | Jump back / forward by the step and show the first image at or after that time. Holding a key adds the presses up into one jump |
| ↑ / ↓ | Next larger / smaller step from `step_presets_seconds` (0.1 s … 5 min) |
| Home / End | First / last image |
| Tab | Next image topic, at the same time in the bag |
| q / Esc | Quit |

The status line shows the topic, time from the start of the bag, image size and encoding,
and the step. A step shorter than the frame interval still moves one frame back or forward.

Supported messages: `sensor_msgs/msg/CompressedImage` (JPEG and PNG passed straight to chafa,
`compressedDepth` too) and `sensor_msgs/msg/Image` with `rgb8 bgr8 rgba8 bgra8 mono8 mono16
8UC1 8UC3 8UC4 16UC1 32FC1 yuv422/uyvy yuyv`; bayer images are shown undebayered in gray and
16-bit / float depth is stretched to the visible range. Raw images wider than `max_image_width`
are subsampled first, which keeps each step fast.

chafa picks the output format from your terminal (kitty, sixel or text symbols). To force one,
set e.g. `chafa_arguments: ["--format", "symbols"]` in `config/bag_images.yaml`; this also helps over SSH.

## Configuration

Key bindings and parameters are in the **`config/`** folder, one file per program:

| File | Contents |
|------|----------|
| `config/bag_search.yaml` | keys, filter steps, date format, labels, layout, colours, export filename |
| `config/bag_motion.yaml` | odometry topic, resampling, smoothing, sort keys, CSV output |
| `config/bag_images.yaml` | keys, step presets, image width, chafa options |

To use a different folder (it must hold all three files):

```bash
ROSBAG_UTIL_CONFIG_DIR=~/my_rosbag_util_config python3 programs/bag_search.py ~/bags
```

Key names: `left right up down tab enter backspace delete esc pageup pagedown home end f1`–`f12`,
`ctrl+<letter>`, or a single character (`bag_images` keys also accept `space`, but not `f1`–`f12`). Every action takes a list, e.g. `quit: [esc, q]`.
The help line at the bottom of the screen is plain text (`help_text`), so update it when you
rebind keys. Avoid `ctrl+s`, `ctrl+q`, `ctrl+c` and `ctrl+z`, which the terminal usually
handles itself.

A typo or missing entry stops the program with a message naming the setting, e.g.
`config/bag_motion.yaml: missing setting 'max_gap_s'`.

## Development

Linting and formatting use [ruff](https://docs.astral.sh/ruff/), configured in `pyproject.toml`:
100-character lines, double quotes, Python 3.10 target, and the rule sets E, W, F, I
(import order), B (bugbear), UP (pyupgrade), SIM, C4, N (naming) and RUF.

```bash
python3 -m venv .venv
.venv/bin/pip install ruff==0.17.6     # same version as the dev extra in pyproject.toml

.venv/bin/ruff check .                 # lint
.venv/bin/ruff check --fix .           # lint and apply safe fixes
.venv/bin/ruff format .                # format
.venv/bin/ruff format --check .        # check formatting without changing files (for CI)
```

### Git hooks

`.githooks/pre-commit` runs `ruff check` and `ruff format --check` on the staged Python files
and stops the commit if either fails. `install.sh` enables it; to do it by hand:

```bash
git config core.hooksPath .githooks
```

It uses `.venv/bin/ruff`, falling back to `ruff` on your `PATH`. Skip it once with
`git commit --no-verify`. It checks the files as they are in your working folder, so a file
staged with `git add -p` is checked including its unstaged changes.

## Files

```
rosbag_util/
├── programs/                  # the tools you run
│   ├── bag_search.py          # index a folder, open the filter UI
│   ├── bag_motion.py          # motion statistics from /odom
│   └── bag_images.py          # image browser using chafa
├── rosbag_util/               # shared package imported by the programs
│   ├── settings.py            # loads config/*.yaml into constants
│   ├── indexing/
│   │   ├── bag_indexer.py     # folder scan, metadata / sqlite reading
│   │   └── bag_record.py      # data kept for each bag
│   ├── filtering/
│   │   ├── bag_filter.py      # filter defaults and matching
│   │   ├── filter_arguments.py  # --topic, --duration-min, ... command line options
│   │   ├── filter_fields.py   # numeric and date fields
│   │   ├── topic_field.py     # topic box
│   │   └── topic_completion.py  # suggestion order and Tab completion
│   ├── tui/
│   │   ├── tui_app.py         # key handling
│   │   ├── tui_render.py      # drawing
│   │   └── export_prompt.py   # Ctrl+E filename prompt and file writing
│   └── images/
│       ├── bag_image_reader.py  # seeking through image topics by time
│       ├── image_encoding.py    # raw / compressed image → bytes for chafa
│       ├── image_browser.py     # main loop, chafa call, status line
│       └── terminal_keys.py     # raw terminal input → key names
├── .githooks/pre-commit       # ruff lint / format check before each commit
├── config/                    # key bindings and parameters, one file per program
│   ├── bag_search.yaml
│   ├── bag_motion.yaml
│   └── bag_images.yaml
└── pyproject.toml             # project metadata and ruff lint / format config
```

The programs add the project folder to Python's import path themselves, so they run from
any working directory without installing anything. That matters for `bag_motion.py` and `bag_images.py`,
which must run with the system Python that ROS is sourced into.

## Damaged bags

Bags from an interrupted recording often have an empty or corrupted `metadata.yaml`.
`bag_search` skips them and lists them when you quit. If the storage file is intact,
ROS 2 can rebuild the metadata:

```bash
ros2 bag reindex PATH/TO/BAG -s mcap      # or -s sqlite3
```
