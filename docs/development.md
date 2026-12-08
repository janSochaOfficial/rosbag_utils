# Development

## Linting and formatting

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

## Git hooks

`.githooks/pre-commit` runs `ruff check` and `ruff format --check` on the staged Python files
and stops the commit if either fails. `scripts/setup.sh` enables it; to do it by hand:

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
│   ├── bag_recap.py           # recap.json + recap.md in each bag folder (motion segments, …)
│   └── bag_images.py          # image browser using chafa
├── rosbag_util/               # shared package imported by the programs
│   ├── settings.py            # loads config/*.yaml into constants
│   ├── bags/
│   │   ├── bag_list.py        # BAG_DIR arguments and --bag-list files → bag paths
│   │   ├── ignore_file.py     # .bagsearch-ignore: folders skipped by scans and checksums
│   │   └── bag_timing.py      # recording start and duration from the metadata
│   ├── odometry/
│   │   ├── odom_reader.py     # nav_msgs/Odometry → (stamp, x, y, yaw) rows
│   │   └── resampling.py      # even-rate resampling and moving average
│   ├── marker_launch/         # bag_recap.py --markers-launch
│   │   ├── launch_spec.py     # the options: launch file, arguments, ready regex, keep
│   │   ├── marker_generation.py  # launch + record + play, the markers bag in the bag folder
│   │   ├── ros_process.py     # process group with a log file, waiting and stopping
│   │   └── sim_time_wrapper.launch.py  # includes the launch file with use_sim_time set
│   ├── recap/
│   │   ├── recap_builder.py   # section registry, document, up-to-date check, writing
│   │   ├── recap_context.py   # input and result types shared by all sections
│   │   ├── recap_report.py    # terminal output
│   │   ├── recap_markdown.py  # recap.md: summary + one part per section
│   │   ├── markdown_rewrite.py  # --markdown-only: recap.md again from recap.json
│   │   ├── motion_description.py  # segment → "Curve left 72° on a 6.3 m radius, …"
│   │   ├── markers_section.py # the "markers" section: appearances and per-topic summary
│   │   ├── markers_markdown.py  # the Markers part of recap.md
│   │   ├── marker_reader.py   # Marker / MarkerArray messages of the selected topics
│   │   ├── marker_tracker.py  # ADD / DELETE / DELETEALL / lifetime → appearances
│   │   ├── marker_geometry.py # type names, colour, position of a marker
│   │   ├── motion_section.py  # the "motion" section: segments and summary
│   │   ├── motion_track.py    # resampled path with speed and yaw rate
│   │   ├── motion_classification.py  # stop / static turn / curve / straight labels
│   │   └── motion_runs.py     # runs of equal labels, merging short ones
│   ├── indexing/
│   │   ├── bag_indexer.py     # folder scan, metadata / sqlite reading
│   │   └── bag_record.py      # data kept for each bag
│   ├── caching/
│   │   ├── fingerprint.py     # checksums of folders and bags (path, size, mtime of each file)
│   │   ├── folder_cache.py    # one .cache/<program>/<folder>.json file per scanned folder
│   │   └── cache_arguments.py # --ignore-cache / --no-cache
│   ├── updates/
│   │   └── update_check.py    # "update available" notice, background git fetch of origin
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
│       ├── frame_buffer.py      # background rendering and prefetching of neighbouring frames
│       └── terminal_keys.py     # raw terminal input → key names
├── scripts/
│   ├── install.sh             # clone the repository and run setup.sh (curl | bash entry point)
│   ├── setup.sh               # venv, dependencies, ~/.local/bin commands, git hooks
│   ├── update.sh              # fast-forward to origin and run setup.sh again
│   └── uninstall.sh           # undo setup.sh, optionally delete the project folder
├── examples/
│   ├── odom_markers.launch.py  # --markers-launch example
│   └── odom_markers_node.py   # its node: position and distance milestone markers from /odom
├── launch/                    # your own --markers-launch files, ignored by git (README only)
├── docs/
│   ├── usage.md               # detailed documentation of each tool
│   └── development.md         # this file: lint / format rules, hooks, project layout
├── .githooks/pre-commit       # ruff lint / format check before each commit
├── .cache/                    # git ignored: bag_search / bag_motion caches, safe to delete
├── config/                    # key bindings and parameters, one file per program
│   ├── general.yaml           # shared by every command: update check
│   ├── bag_search.yaml
│   ├── bag_motion.yaml
│   ├── bag_recap.yaml
│   └── bag_images.yaml
└── pyproject.toml             # project metadata and ruff lint / format config
```

The programs add the project folder to Python's import path themselves, so they run from
any working directory without installing anything. That matters for `bag_motion.py`, `bag_recap.py` and `bag_images.py`,
which must run with the system Python that ROS is sourced into.

### Adding a recap section

A section is a function that takes a `RecapContext` and returns a `SectionResult(items, summary)`.
Register it in `SECTION_BUILDERS` in `rosbag_util/recap/recap_builder.py`, add the settings it
depends on to `recap_settings()` (so old recaps are regenerated when they change) and bump
`RECAP_FORMAT_VERSION` when its algorithm changes. Its items land in the document under the
section's name, e.g. `"markers": [...]`, and its summary under `summary.markers`. To show it in
`recap.md`, add a function that turns the document into markdown lines to `SECTION_RENDERERS`
in `rosbag_util/recap/recap_markdown.py`.
