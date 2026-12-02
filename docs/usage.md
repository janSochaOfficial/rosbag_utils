# Usage

Detailed documentation of each tool. Installation is described in the [README](../README.md).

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
| `--ignore-cache` | Read every bag again and write a fresh cache (see [Cache](#cache)) |
| `--no-cache` | Read every bag again and leave the cache untouched |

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
| `--ignore-cache` | Analyse every bag again and write a fresh cache (see [Cache](#cache)) |
| `--no-cache` | Analyse every bag again and leave the cache untouched |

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

Rendering runs in the background. While you look at a frame, the frames that the next
`prefetch_steps` presses of ← and → would show (at the current step size) are found and
rendered ahead of time, so stepping through the bag usually shows the next image at once.
If the current frame is not ready yet, a small `loading…` text is shown until it is. Changing
the step size, the topic or the terminal size starts the buffering again from the current frame.

chafa picks the output format from your terminal (kitty, sixel or text symbols). To force one,
set e.g. `chafa_arguments: ["--format", "symbols"]` in `config/bag_images.yaml`; this also helps over SSH.

## Configuration

Key bindings and parameters are in the **`config/`** folder, one file per program:

| File | Contents |
|------|----------|
| `config/bag_search.yaml` | keys, filter steps, date format, labels, layout, colours, export filename |
| `config/bag_motion.yaml` | odometry topic, resampling, smoothing, sort keys, CSV output |
| `config/bag_images.yaml` | keys, step presets, image width, chafa options, frame buffering |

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

## Cache

`bag_search` and `bag_motion` remember what they read in the project's `.cache/` folder
(git ignored), so running them again on the same bags is much faster:

| Folder | Contents |
|--------|----------|
| `.cache/bag_search/` | one file per scanned folder: duration, size, start time and topics of each bag, and the error of each unreadable bag |
| `.cache/bag_motion/` | one file per folder holding analysed bags: the statistics of each bag, per `--topic` / `--skip` / `bag_motion.yaml` setting |

Each file holds a checksum of the whole folder and one checksum per bag. If the folder
checksum still matches, everything in the file is used as is (`bag_search` then does not even
search the folder for bags). If it doesn't, because a bag was added, removed or changed, each
bag's own checksum is checked, so only the changed and new bags are read again.

The checksums cover the path, size and modification time of every file, not the file contents:
hashing gigabytes of bag data would be slower than reading the bags. Any normal change to a bag
(recording more, reindexing, replacing a file) changes them. If you ever edit a file in a way
that keeps its size and time, use `--ignore-cache`.

- `--ignore-cache` reads everything again and replaces the cache file(s) with fresh ones.
- `--no-cache` reads everything again and does not touch the cache.
- Deleting `.cache/` is always safe; it is rebuilt on the next run.

`bag_motion` only caches bags it analysed successfully, so a failed bag is retried each run.

## Damaged bags

Bags from an interrupted recording often have an empty or corrupted `metadata.yaml`.
`bag_search` skips them and lists them when you quit. If the storage file is intact,
ROS 2 can rebuild the metadata:

```bash
ros2 bag reindex PATH/TO/BAG -s mcap      # or -s sqlite3
```
