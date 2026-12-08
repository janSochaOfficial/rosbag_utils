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
- A folder containing a `.bagsearch-ignore` file is skipped with everything below it. The
  file's content does not matter (`touch old_bags/.bagsearch-ignore`). Such folders also don't
  count in a bag's size or in the [cache](#cache) checksums. `FOLDER` itself is always scanned,
  even if it has one.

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

## bag_recap.py

```bash
source /opt/ros/jazzy/setup.zsh
python3 programs/bag_recap.py [BAG_DIR ...] [--bag-list FILE] [--topic /odom] [--skip SECONDS]
                              [--force] [--segments] [--markdown-only] [--markdown-topic TOPIC ...]
                              [--markers-launch FILE [--launch-arg NAME:=VALUE ...]
                               [--launch-ready REGEX] [--keep-generated-markers]]
```

Writes a recap of each bag into the bag folder: `<bag>/recap.json` with every detail
(`output_filename`) and `<bag>/recap.md`, a short readable version (`markdown_filename`).
It has two sections: `motion` (the odometry path) and `markers` (every visualization marker).
All times in both are **seconds from the bag's recording start** (`time_origin_stamp`), so a
marker and a motion segment at the same `*_s` happened at the same moment.

| Option | Meaning |
|--------|---------|
| `BAG_DIR ...` / `--bag-list FILE` | Bags to recap, exactly as in `bag_motion.py` |
| `--topic` | Odometry topic (default `/odom`) |
| `--skip SECONDS` | Ignore the first seconds of the odometry. Times still count from the bag start |
| `--force` | Rewrite recaps that are already up to date |
| `--segments` | Print every motion segment, not only the counts |
| `--markdown-topic TOPIC` | Marker topic to show in `recap.md` (repeatable), instead of `markdown_topics`. `recap.json` keeps every topic |
| `--markdown-only` | Only render `recap.md` again from the existing `recap.json`, with the current `markdown_*` settings. Reads no bag, runs no launch file and leaves `recap.json` unchanged |
| `--markers-launch FILE` | Run a launch file on a replay of each bag and recap the markers it publishes too, see [Generated markers](#generated-markers) |
| `--launch-arg NAME:=VALUE` | Argument for that launch file (repeatable) |
| `--launch-ready REGEX` | Start playing once a line of the launch output matches REGEX, instead of after `startup_wait_s` |
| `--keep-generated-markers` | Keep the recorded markers in `<bag>/markers_bag/` (deleted by default) |

A recap is up to date when it was written by the same recap version from the same bag files
(checksum as in [Cache](#cache)) with the same settings, had no errors and `recap.md` exists;
such bags are skipped. Exit code is 1 when any bag failed or had a section error.

### Document

```json
{
  "format_version": 6,
  "generator": "rosbag_recap",
  "generated_at": "2026-12-02T19:42:47+00:00",
  "bag": "/abs/path/bag",
  "source_checksum": "…",
  "time_origin_stamp": 1794752527.543,
  "bag_duration_s": 60.553,
  "settings": { "odom_topic": "/odom", "skip_s": 0.0, "...": "..." },
  "summary": {
    "motion": { "start_s": 0.0, "end_s": 60.5, "distance_m": 69.7, "total_turn_deg": 1355,
                "segment_counts": { "straight": 1, "curve": 6 },
                "durations_by_type_s": { "...": "..." } },
    "markers": { "topic_count": 1, "appearances": 18,
                 "topics": { "/odom_markers": { "markers_received": 795, "appearances": 18,
                                                "distinct_markers": 18,
                                                "types": { "sphere": 1, "text_view_facing": 17 } } } }
  },
  "motion": [
    { "type": "curve", "start_s": 12.9, "end_s": 21.2, "duration_s": 8.3,
      "direction": "left",
      "radius_m": 5.9, "speed_ms": 0.96, "distance_m": 7.9, "turn_deg": 77.1,
      "start": { "x": 9.9, "y": 0.0, "yaw_deg": 0.4 }, "end": { "x": 15.0, "y": 5.0, "yaw_deg": 77.5 } }
  ],
  "markers": [
    { "topic": "/odom_markers", "ns": "milestone", "id": 1, "type": "text_view_facing",
      "frame": "odom", "start_s": 3.92, "end_s": 8.92, "duration_s": 5.0,
      "ended_by": "lifetime", "updates": 1, "color": "#ffff00ff", "color_name": "yellow",
      "scale": { "x": 0.0, "y": 0.0, "z": 0.6 },
      "position": { "first": { "x": -13.855, "y": -11.485, "z": 1.0 },
                    "last": { "x": -13.855, "y": -11.485, "z": 1.0 } },
      "text": "5 m", "text_changes": 1, "texts": [ { "time_s": 3.92, "text": "5 m" } ] }
  ]
}
```

The document is made of sections. Each one adds an array under its name and an entry in
`summary`; a section that fails is listed in `errors` instead, and the others are still written.

### `motion`

The odometry path, resampled to `resample_hz`, split into consecutive segments that together
cover the whole track. Times come from the odometry header stamps; poses are in the odometry
frame. If the header stamps are on another clock than the recording (more than a minute apart,
e.g. sim time), they are shifted so the first message lines up with the bag start.

| `type` | When | Extra fields |
|--------|------|--------------|
| `straight` | moving on a turn radius above `straight_min_radius_m` | `speed_ms`, `distance_m` |
| `curve` | moving on a smaller radius | `direction`, `radius_m`, `speed_ms`, `distance_m`, `turn_deg` |
| `static_turn` | slower than `moving_speed_ms` and turning at least `turning_rate_dps` | `direction`, `turn_deg`, `angular_speed_dps` |
| `stop` | slower than `moving_speed_ms`, not turning | none |

Every segment also has `start_s`, `end_s`, `duration_s` and `start` / `end` poses (`x`, `y`,
`yaw_deg`, the odometry heading). `speed_ms` is the average (distance / duration).

Curves and straights are told apart by the shape of the path: how fast the direction of travel
turns, not the odometry yaw, because the odometry frame may point at an angle to the direction
the vehicle drives (a rotated sensor, or a vehicle that can move sideways). For them `turn_deg`
is the total change of the direction of travel, `radius_m` is distance / that turn and
`direction` is the way the path bends (`left` = counter-clockwise, `turn_deg` positive).
For static turns, `turn_deg` and `direction` are the rotation of the odometry heading.
With `detect_reverse: true`, curves and straights also get `reverse`: true when the vehicle
moves against its odometry heading (more than 90° off it). It is off by default because it is
only meaningful when the odometry frame points forward; with a rotated sensor it marks normal
driving as reverse.

The direction of travel only counts while moving, so stopping and driving off in reverse is not
a 180° turn. Each resampled instant is labelled first; then pieces shorter than `min_segment_s`
are merged into their longer neighbour (shortest first), and each merged segment is labelled
again from its totals, e.g. a "curve" that turns 5° over 100 m becomes a straight line and a
static turn by less than `min_static_turn_deg` becomes a stop. A curve whose path turns less
than `min_curve_turn_deg` in total is reported as a straight line. Speeds and yaw rate are
smoothed over `rate_smooth_s`, so a boundary between driving and turning on the spot can land a
few tenths of a second off, moving a few degrees of the turn into the neighbouring segment.

### `markers`

Every `visualization_msgs/msg/Marker` and `MarkerArray` topic in the bag (or only
`markers.topics`, minus `markers.exclude_topics`). Messages are timed by when they were recorded.

Each item is one **appearance**: the time one marker (topic, `ns`, `id`) was visible without
interruption, following RViz's rules. ADD / MODIFY shows or updates it; DELETE removes it;
DELETEALL removes every marker of the topic (only of its namespace when one is given); a marker
with a `lifetime` disappears when it is not updated for that long. `ended_by` says which ended it:
`delete`, `lifetime` or `bag_end`.

Many publishers clear their markers and send them again on every update. A marker shown again
within `rejoin_gap_s` (1 s) of being removed therefore continues the same appearance, so a
landmark that is re-sent twice a second is one item, not a hundred.

The content is the marker as last shown: `type`, `frame`, `color` (`#rrggbbaa`) and
`color_name` (the closest of the 16 `markers.color_names`, alpha ignored), `scale`,
`position.first` / `position.last` (its pose, or the centre of its points for list types, in
its frame), `points` (how many, for list types), and for text markers the last `text`, how many
times it changed (`text_changes`) and the first `max_text_changes` changes with their times
(`texts`). Marker ids are often reused for different objects (e.g. one id per cluster of the
current scan), so the position of such a marker can jump within one appearance.

### recap.md

A summary at the top: recording start and length, odometry time range, distance and average
speed, total rotation, segment counts, time spent per type and number of marker appearances.
Then:

- **Motion**: a table of what the vehicle did and when, with no coordinates:

  ```markdown
  | # | Time [s] | Duration [s] | Motion |
  |--:|---------:|-------------:|--------|
  | 2 | 3.1 - 24.4 | 21.3 | Curve left 267° on a 5.4 m radius, 25.0 m at 1.18 m/s |
  | 3 | 24.4 - 36.4 | 12.0 | Straight 14.4 m at 1.20 m/s |
  | 4 | 36.4 - 39.3 | 2.9 | Turn on the spot right 78° at 27.0 °/s |
  | 5 | 39.3 - 41.5 | 2.2 | Stop for 2.2 s |
  ```

- **Markers**: per topic a count line and a table of its appearances. The content is the text
  for text markers (one line, cut at `markdown_max_text_length`), otherwise the last position,
  frame and colour, named with its hex value in brackets. At most `markdown_max_rows_per_topic`
  rows per topic; the JSON has them all. Which topics are shown is set by `markdown_topics`
  (empty by default = all, or `--markdown-topic` for one run) minus `markdown_exclude_topics`;
  the hidden ones are named in a note at the end and stay in `recap.json`. The `markdown_*`
  settings are not part of the recap settings: after changing them, apply them with
  `--markdown-only`, which takes a fraction of a second even for recaps made with
  `--markers-launch`:

  ```bash
  python3 programs/bag_recap.py --markdown-only --markdown-topic /map_detections BAG_DIR
  ```

  ```yaml
  markdown_topics: []                                          # show only these (empty = all)
  markdown_exclude_topics: ["/debug/cluster_markers", "/debug/scan_points"]  # minus these
  ```

  ```markdown
  | Time [s] | Marker | Type | Updates | Content |
  |---------:|--------|------|--------:|---------|
  | 0.3 - 60.6 | position #0 | sphere | 778 | at (-0.07, 3.82, 0.00) in odom, blue (#0000ffff) |
  | 3.9 - 8.9 | milestone #1 | text_view_facing | 1 | 5 m |
  ```

`--segments` prints the motion descriptions in the terminal.

### Generated markers

`--markers-launch` recaps markers that are not in the bag yet, e.g. those of a detector you
want to try on recorded sensor data. For each bag it:

1. starts the launch file with `use_sim_time` set on every node it launches (and
   `use_sim_time:=true` passed as a launch argument, for processes that take it themselves),
   then waits `startup_wait_s` seconds, or until a log line matches `--launch-ready`;
2. records every `visualization_msgs` Marker / MarkerArray topic with sim time into
   `<bag>/markers_bag/`;
3. plays the bag with `--clock` at `play_rate`, leaving out the bag's own marker topics and
   `/clock`, then stops everything (SIGINT, then SIGTERM / SIGKILL after `stop_timeout_s`);
4. writes the recap from the bag's markers plus the generated ones. The recording uses the
   replay's clock, which is the bag's time, so generated markers line up with the motion.
   A generated topic replaces a bag topic of the same name; its `recap.md` heading says
   `(generated)` and `summary.markers.generated_topics` lists them;
5. deletes `markers_bag/` unless `--keep-generated-markers` is given (then the launch,
   record and play logs are in `markers_bag/logs/`). A kept `markers_bag/` gets a
   `.bagsearch-ignore` file, so it does not make the bag look changed and `bag_search` does
   not list it as a bag of its own; delete that file if you want it found.

Source the workspace the launch file needs before running. Everything runs in DDS domain
`ros_domain_id` with discovery limited to this machine, so a replay cannot reach a robot and a
running ROS system does not disturb it. The launch file (path and checksum) and its arguments
are part of the recap settings: the same command skips up-to-date bags without replaying them,
editing the launch file replays them again (files it includes are not checked, so use `--force`
after editing those), and a run without `--markers-launch` rewrites the recap with the bag's
own markers only. A replay takes
as long as the bag (at `play_rate` 1), and detectors that drop frames can give slightly
different counts each run. If a process fails, the error names its log file.

`examples/odom_markers.launch.py` is a generic example that needs only ROS 2: it runs
`examples/odom_markers_node.py`, which follows `/odom` and publishes `/odom_markers`, a sphere
at the current position and a text marker for every `milestone_m` metres travelled:

```bash
python3 programs/bag_recap.py BAG_DIR \
    --markers-launch examples/odom_markers.launch.py \
    --launch-ready "odom_markers ready" --launch-arg milestone_m:=5.0
```

Keep your own launch files in the **`launch/`** folder: git ignores everything in it except its
README, so launch files with robot-specific topics, models and paths stay on your machine.
Copy the example there as a starting point.

### Combining bags

Marker topics are often recorded or produced separately from the sensor data (e.g. by
replaying a bag through a processing pipeline). To recap both together, merge them into one bag
first; messages keep their recording times, so they line up:

```bash
cat > merge.yaml <<'YAML'
output_bags:
  - uri: full_bag
    storage_id: mcap
    all_topics: true
YAML
ros2 bag convert -i sensor_bag mcap -i markers_bag mcap -o merge.yaml
python3 programs/bag_recap.py full_bag
```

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
| `config/bag_recap.yaml` | recap file name, JSON formatting, resampling, segment thresholds, marker options, `--markers-launch` replay (domain id, waits, play rate) |
| `config/bag_images.yaml` | keys, step presets, image width, chafa options, frame buffering |
| `config/general.yaml` | shared by every command: the update check |

To use a different folder (it must hold all five files):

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

## Update check

Every command compares the installed checkout with its upstream branch on `origin` and prints
one line on stderr when there are new commits, e.g.
`rosbag_util: an update is available (3 new commits on origin). Run: …/scripts/update.sh`.

- The comparison only reads the local repository. `git fetch origin` runs detached in the
  background at most once per `update_check.fetch_interval_hours` (default 24, `0` = every start),
  so commands never wait for the network and a new update shows up from the next command on.
- The background fetch never asks for a password or SSH passphrase; if it would need one, it
  fails silently and nothing is reported.
- Nothing is printed when stderr is not a terminal (pipes, scripts), outside a git checkout, or
  on a branch without an upstream.
- `update_check.enabled: false` in `config/general.yaml` turns it off completely.

Apply the update with `scripts/update.sh` (see the [README](../README.md#update)).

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
that keeps its size and time, use `--ignore-cache`. The recap files `bag_recap` writes into a bag
folder (`recap.json`, `recap.md`) are left out of the checksums, so writing them does not make
the bag look changed. So is every folder with a `.bagsearch-ignore` file, such as a
`markers_bag/` kept by `bag_recap --markers-launch`.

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
