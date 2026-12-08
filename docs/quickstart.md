# Quick start

From a folder full of bags to a motion report, a readable recap of each bag and a look at its
camera images, in about five minutes. Every option is described in [usage.md](usage.md).

The screenshots use a folder `~/bags` with 45 recordings; yours will show your own bags.

## 1. Install

```bash
sudo apt install git python3 python3-venv python3-pip python3-yaml python3-numpy chafa
curl -fsSL https://raw.githubusercontent.com/janSochaOfficial/rosbag_utils/main/scripts/install.sh | bash
```

The installer asks where to put the project (Enter takes the recommended
`~/.local/rosbag_util`), clones it, creates a virtual environment and links `rosbag_search`,
`rosbag_motion`, `rosbag_recap` and `rosbag_images` into `~/.local/bin`. On a fresh machine it
also offers to create `~/.local/bin` and add it to your `PATH`; answer `Y` to both.

![Installer output on a fresh Ubuntu 24.04: location question, clone, setup and the installed commands](images/quickstart/00_install.png)

Open a new terminal afterwards so the commands are found.

## 2. Find the bags you want: `rosbag_search`

```bash
rosbag_search ~/bags
```

Every bag below `~/bags` is indexed (the first run reads them all, later runs use a cache) and
listed with its date, duration, size and topic count. The top lines are the filters.

![rosbag_search showing all 45 bags](images/quickstart/01_search_overview.png)

### Require topics

Start typing a topic name: suggestions appear below the filters. Tab completes, ↑ / ↓ picks a
suggestion and Enter adds it as a **required** topic.

![Topic suggestions while typing /zed](images/quickstart/02_search_topic_suggestions.png)

Every topic you add narrows the list to bags that contain **all** of them. Use ← / → to move to
the duration, size and date filters and ↑ / ↓ to change their values.

![Only 3 of 45 bags have both required topics](images/quickstart/03_search_filtered.png)

### Export the list

Press **Ctrl+E**, type a file name and press Enter. The file gets one absolute bag path per
line. Esc quits.

![Exporting 3 bag paths to filtered_bags.txt](images/quickstart/04_search_export.png)

> No terminal UI needed? The same filters work as options:
> `rosbag_search ~/bags --no-tui --topic /odom --duration-min 30 > filtered_bags.txt`

## 3. Compare how the bags moved: `rosbag_motion`

The remaining tools need ROS 2, so source it first:

```bash
source /opt/ros/jazzy/setup.zsh     # or setup.bash
rosbag_motion --bag-list filtered_bags.txt --csv motion.csv --sort travel
```

For each bag it reads `/odom` and prints travel, top speed, acceleration and rotation, each
with the moment it happened (`t+` seconds from the bag start). `--sort` adds a ranking table
and `--csv` writes the same numbers to a spreadsheet-ready file.

![rosbag_motion report and ranking by travel](images/quickstart/05_motion_report.png)

## 4. Get a readable summary of each bag: `rosbag_recap`

```bash
rosbag_recap --bag-list filtered_bags.txt
```

Writes `recap.md` and `recap.json` into every bag folder. Bags whose recap is already up to
date are skipped (`--force` rewrites them).

![rosbag_recap writing recap files for 3 bags](images/quickstart/06_recap_run.png)

`recap.md` describes the path as timed segments, then lists every visualization marker with
when it was shown and what it contained. Here it is in a Markdown preview:

![A recap.md in a Markdown preview: motion segments and a marker table](images/quickstart/07_recap_rendered.png)

Topics marked *(generated)*, like `/map_detections` above, were not recorded in the bag: they
were published by a detector run on a replay of it. The note at the bottom names the topics
left out of `recap.md`; they are still in `recap.json`.

To recap markers your own node publishes (e.g. a detector you are testing), see
[Generated markers](usage.md#generated-markers).

## 5. Look at the camera: `rosbag_images`

```bash
rosbag_images ~/bags/percept_21112026_bag --start 30
```

Shows the bag's images right in the terminal. ← / → jump by the step (1 s), ↑ / ↓ change the
step, Tab switches image topic, q quits. The bottom line shows the topic, time, image size and
encoding.

![rosbag_images showing a camera frame in the terminal](images/quickstart/08_images_browser.png)

The picture quality depends on your terminal: kitty and sixel-capable terminals show full
resolution images, others use coloured text symbols as above.

## Next steps

- [usage.md](usage.md): every option, key and output column, the configuration files in
  `config/`, the cache and how damaged bags are handled.
- [development.md](development.md): lint rules, git hooks and the project layout.
