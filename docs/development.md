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
│   └── bag_images.py          # image browser using chafa
├── rosbag_util/               # shared package imported by the programs
│   ├── settings.py            # loads config/*.yaml into constants
│   ├── indexing/
│   │   ├── bag_indexer.py     # folder scan, metadata / sqlite reading
│   │   └── bag_record.py      # data kept for each bag
│   ├── caching/
│   │   ├── fingerprint.py     # checksums of folders and bags (path, size, mtime of each file)
│   │   ├── folder_cache.py    # one .cache/<program>/<folder>.json file per scanned folder
│   │   └── cache_arguments.py # --ignore-cache / --no-cache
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
│   └── setup.sh               # venv, dependencies, ~/.local/bin commands, git hooks
├── docs/
│   ├── usage.md               # detailed documentation of each tool
│   └── development.md         # this file: lint / format rules, hooks, project layout
├── .githooks/pre-commit       # ruff lint / format check before each commit
├── .cache/                    # git ignored: bag_search / bag_motion caches, safe to delete
├── config/                    # key bindings and parameters, one file per program
│   ├── bag_search.yaml
│   ├── bag_motion.yaml
│   └── bag_images.yaml
└── pyproject.toml             # project metadata and ruff lint / format config
```

The programs add the project folder to Python's import path themselves, so they run from
any working directory without installing anything. That matters for `bag_motion.py` and `bag_images.py`,
which must run with the system Python that ROS is sourced into.
