# rosbag_util

Tools for finding and analysing ROS 2 bags:

- **`programs/bag_search.py`**: indexes every bag under a folder and lets you filter them in a
  terminal UI by topics, duration, size and date. Exports the matching bag paths to a file.
- **`programs/bag_motion.py`**: motion summary of bags computed from `/odom` (travel, offset, speed,
  acceleration, rotation). Prints a report and optionally writes a CSV.

They work together: search for the bags you want, export the list, then analyse it.

```bash
python3 programs/bag_search.py ~/bags                     # filter, press Ctrl+E → filtered_bags.txt
source /opt/ros/jazzy/setup.zsh
python3 programs/bag_motion.py --bag-list filtered_bags.txt --csv motion.csv --sort travel
```

## Requirements

| Tool | Needs |
|------|-------|
| `bag_search.py` | Python ≥ 3.10, PyYAML. No ROS installation needed. |
| `bag_motion.py` | Python ≥ 3.10, PyYAML, NumPy, a sourced ROS 2 environment (`rosbag2_py`, `nav_msgs`). Tested on Jazzy. |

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

## Configuration

Key bindings and parameters for both tools are in **`config.yaml`**: steps, date format,
labels, layout, colours, export filename, and the `bag_motion` resampling, smoothing and
sort keys. To use a different file:

```bash
ROSBAG_UTIL_CONFIG=~/my_rosbag_util.yaml python3 programs/bag_search.py ~/bags
```

Key names: `left right up down tab enter backspace delete esc pageup pagedown home end f1`–`f12`,
`ctrl+<letter>`, or a single character. Every action takes a list, e.g. `quit: [esc, q]`.
The help line at the bottom of the screen is plain text (`help_text`), so update it when you
rebind keys. Avoid `ctrl+s`, `ctrl+q`, `ctrl+c` and `ctrl+z`, which the terminal usually
handles itself.

A typo or missing entry stops the program with a message naming the setting, e.g.
`config.yaml: missing setting 'bag_motion.max_gap_s'`.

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

## Files

```
rosbag_util/
├── programs/                  # the tools you run
│   ├── bag_search.py          # index a folder, open the filter UI
│   └── bag_motion.py          # motion statistics from /odom
├── rosbag_util/               # shared package imported by the programs
│   ├── settings.py            # loads config.yaml into constants
│   ├── indexing/
│   │   ├── bag_indexer.py     # folder scan, metadata / sqlite reading
│   │   └── bag_record.py      # data kept for each bag
│   ├── filtering/
│   │   ├── bag_filter.py      # filter defaults and matching
│   │   ├── filter_fields.py   # numeric and date fields
│   │   ├── topic_field.py     # topic box
│   │   └── topic_completion.py  # suggestion order and Tab completion
│   └── tui/
│       ├── tui_app.py         # key handling
│       ├── tui_render.py      # drawing
│       └── export_prompt.py   # Ctrl+E filename prompt and file writing
├── config.yaml                # all key bindings and parameters
└── pyproject.toml             # project metadata and ruff lint / format config
```

The programs add the project folder to Python's import path themselves, so they run from
any working directory without installing anything. That matters for `bag_motion.py`,
which must run with the system Python that ROS is sourced into.

## Damaged bags

Bags from an interrupted recording often have an empty or corrupted `metadata.yaml`.
`bag_search` skips them and lists them when you quit. If the storage file is intact,
ROS 2 can rebuild the metadata:

```bash
ros2 bag reindex PATH/TO/BAG -s mcap      # or -s sqlite3
```
