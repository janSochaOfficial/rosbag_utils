#!/usr/bin/env python3
"""Motion summary of one or more rosbag2 folders, computed from /odom.

    source /opt/ros/jazzy/setup.bash
    python3 bag_motion.py [BAG_DIR ...] [--bag-list FILE] [--csv OUT.csv]
                          [--topic /odom] [--skip SECONDS]
                          [--sort travel|accel|offset|rotation]

--bag-list reads bag paths from a text file, one per line (e.g. the file
exported with Ctrl+E in bag_search.py). Blank lines and lines starting with #
are ignored; relative paths are resolved against the list file's folder.
It can be given several times and combined with BAG_DIR arguments.

--csv writes one row per bag with every statistic (and an error column for
bags that could not be analysed).

--skip drops the first seconds of each bag (odometry heading often settles
there, which looks like a fast rotation).

For each bag it prints:
    duration, total travel, biggest offset from start, top speed,
    fastest acceleration and deceleration, fastest rotation (yaw rate).

/odom is resampled to RESAMPLE_HZ and smoothed before differentiating,
because GPS jitter and gaps of up to ~0.2 s between messages would otherwise
show up as huge spikes in acceleration and yaw rate.
"""

import argparse
import csv
import json
import math
import os
import sys

import numpy as np
import rosbag2_py
from nav_msgs.msg import Odometry
from rclpy.serialization import deserialize_message

# programs/ is run directly, so make the project folder (holding rosbag_util/) importable
PROJECT_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_DIRECTORY)

from rosbag_util.caching.cache_arguments import CacheMode, add_cache_arguments, cache_mode
from rosbag_util.caching.folder_cache import FolderCache
from rosbag_util.settings import (
    BAG_LIST_COMMENT_PREFIX,
    CSV_BAG_COLUMN,
    CSV_ERROR_COLUMN,
    CSV_FLOAT_DECIMALS,
    DEFAULT_ODOM_TOPIC,
    MAX_GAP_S,
    POSITION_SMOOTH_S,
    RATE_SMOOTH_S,
    RESAMPLE_HZ,
    SORT_KEYS,
)

CACHE_KIND = "bag_motion"
ANALYSIS_VERSION = 1  # bump when analyse() changes, so older cached results are not reused


def read_odom(bag_dir, topic):
    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=bag_dir, storage_id=""), rosbag2_py.ConverterOptions("", "")
    )
    topics = {t.name: t.type for t in reader.get_all_topics_and_types()}
    if topic not in topics:
        raise RuntimeError(f"{topic} not in bag (has: {', '.join(sorted(topics))})")
    reader.set_filter(rosbag2_py.StorageFilter(topics=[topic]))
    rows = []
    while reader.has_next():
        _, data, _ = reader.read_next()
        msg = deserialize_message(data, Odometry)
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        rows.append((stamp, p.x, p.y, yaw))
    if len(rows) < 3:
        raise RuntimeError(f"only {len(rows)} {topic} messages")
    rows = np.array(sorted(rows))
    # drop duplicate stamps
    keep = np.concatenate(([True], np.diff(rows[:, 0]) > 1e-6))
    return rows[keep]


def smooth(values, window_s):
    n = max(1, round(window_s * RESAMPLE_HZ))
    if n == 1 or len(values) < n:
        return values
    kernel = np.ones(n) / n
    padded = np.pad(values, (n // 2, n - 1 - n // 2), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def analyse(rows, skip_s=0.0):
    rows = rows[rows[:, 0] >= rows[0, 0] + skip_s]
    if len(rows) < 3:
        raise RuntimeError("nothing left after --skip")
    t_raw, x_raw, y_raw, yaw_raw = rows.T
    yaw_raw = np.unwrap(yaw_raw)
    gaps = np.diff(t_raw)

    t = np.arange(t_raw[0], t_raw[-1], 1.0 / RESAMPLE_HZ)
    x = smooth(np.interp(t, t_raw, x_raw), POSITION_SMOOTH_S)
    y = smooth(np.interp(t, t_raw, y_raw), POSITION_SMOOTH_S)
    yaw = smooth(np.interp(t, t_raw, yaw_raw), RATE_SMOOTH_S)
    dt = 1.0 / RESAMPLE_HZ

    step = np.hypot(np.diff(x), np.diff(y))
    offset = np.hypot(x - x[0], y - y[0])
    speed = smooth(np.hypot(np.gradient(x, dt), np.gradient(y, dt)), RATE_SMOOTH_S)
    accel = smooth(np.gradient(speed, dt), RATE_SMOOTH_S)
    yaw_rate = np.gradient(yaw, dt)

    i_off, i_v, i_acc, i_dec = (
        int(np.argmax(offset)),
        int(np.argmax(speed)),
        int(np.argmax(accel)),
        int(np.argmin(accel)),
    )
    i_rot = int(np.argmax(np.abs(yaw_rate)))

    def rel(i):
        return t[i] - t[0]

    return {
        "messages": len(t_raw),
        "duration_s": t_raw[-1] - t_raw[0],
        "max_gap_s": float(gaps.max()),
        "long_gaps": int((gaps > MAX_GAP_S).sum()),
        "travel_m": float(step.sum()),
        "offset_m": float(offset[i_off]),
        "offset_at": rel(i_off),
        "speed_ms": float(speed[i_v]),
        "speed_at": rel(i_v),
        "accel_ms2": float(accel[i_acc]),
        "accel_at": rel(i_acc),
        "decel_ms2": float(accel[i_dec]),
        "decel_at": rel(i_dec),
        "rot_dps": float(math.degrees(abs(yaw_rate[i_rot]))),
        "rot_at": rel(i_rot),
        "total_turn_deg": float(math.degrees(np.abs(np.diff(yaw)).sum())),
    }


def print_report(bag, r):
    print(f"\n{bag}")
    print(
        f"  duration            {r['duration_s']:8.1f} s    ({r['messages']} odom msgs, "
        f"max gap {r['max_gap_s']:.2f} s"
        + (f", {r['long_gaps']} gaps > {MAX_GAP_S:.0f} s" if r["long_gaps"] else "")
        + ")"
    )
    print(f"  total travel        {r['travel_m']:8.1f} m")
    print(f"  biggest offset      {r['offset_m']:8.1f} m    at t+{r['offset_at']:.1f} s")
    print(f"  top speed           {r['speed_ms']:8.2f} m/s  at t+{r['speed_at']:.1f} s")
    print(f"  fastest accel       {r['accel_ms2']:8.2f} m/s² at t+{r['accel_at']:.1f} s")
    print(f"  fastest decel       {r['decel_ms2']:8.2f} m/s² at t+{r['decel_at']:.1f} s")
    print(f"  fastest rotation    {r['rot_dps']:8.1f} °/s  at t+{r['rot_at']:.1f} s")
    print(f"  total turning       {r['total_turn_deg']:8.0f} °")


def read_bag_list(list_path):
    list_directory = os.path.dirname(os.path.abspath(list_path))
    with open(list_path, encoding="utf-8") as list_file:
        lines = [line.strip() for line in list_file]
    return [
        os.path.join(list_directory, os.path.expanduser(line))
        for line in lines
        if line and not line.startswith(BAG_LIST_COMMENT_PREFIX)
    ]


def collect_bag_paths(cli_bags, bag_list_paths):
    """CLI bags first, then each list file; duplicates dropped, order kept."""
    bag_paths = list(cli_bags)
    for list_path in bag_list_paths:
        bag_paths.extend(read_bag_list(list_path))
    return list(dict.fromkeys(os.path.normpath(path) for path in bag_paths))


def format_csv_value(value):
    return round(value, CSV_FLOAT_DECIMALS) if isinstance(value, float) else value


def write_csv(csv_path, results, failures):
    stat_columns = list(results[0][1]) if results else []
    with open(csv_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(
            csv_file, fieldnames=[CSV_BAG_COLUMN, *stat_columns, CSV_ERROR_COLUMN]
        )
        writer.writeheader()
        for bag, r in results:
            writer.writerow({CSV_BAG_COLUMN: bag, **{k: format_csv_value(v) for k, v in r.items()}})
        for bag, error in failures:
            writer.writerow({CSV_BAG_COLUMN: bag, CSV_ERROR_COLUMN: error})


def analysis_key(topic, skip_s):
    """Everything the statistics depend on besides the bag: results are cached per key."""
    return json.dumps(
        {
            "version": ANALYSIS_VERSION,
            "topic": topic,
            "skip_s": skip_s,
            "resample_hz": RESAMPLE_HZ,
            "position_smooth_s": POSITION_SMOOTH_S,
            "rate_smooth_s": RATE_SMOOTH_S,
            "max_gap_s": MAX_GAP_S,
        },
        sort_keys=True,
    )


class MotionCache:
    """One FolderCache per folder holding the analysed bags (bags are usually siblings)."""

    def __init__(self, mode):
        self.mode = mode
        self.folder_caches = {}

    def folder_cache(self, bag):
        folder = os.path.dirname(os.path.abspath(bag))
        if folder not in self.folder_caches:
            self.folder_caches[folder] = FolderCache(CACHE_KIND, folder, self.mode)
        return self.folder_caches[folder]

    def results(self, bag, key):
        cached = self.folder_cache(bag).cached(bag)
        return cached.get(key) if isinstance(cached, dict) else None

    def remember(self, bag, key, r):
        folder_cache = self.folder_cache(bag)
        entry = folder_cache.entries.get(os.path.abspath(bag), {}).get("data")
        # results for other keys stay only while the bag is unchanged (cached() verified it)
        if not isinstance(entry, dict) or os.path.abspath(bag) not in folder_cache.verified_paths:
            entry = {}
        folder_cache.remember(bag, {**entry, key: r})

    def save(self):
        for folder_cache in self.folder_caches.values():
            folder_cache.save()


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("bags", nargs="*", help="rosbag2 folders")
    ap.add_argument(
        "--bag-list",
        action="append",
        default=[],
        metavar="FILE",
        help="text file with one bag path per line (repeatable)",
    )
    ap.add_argument("--csv", metavar="FILE", help="write per-bag statistics to a CSV file")
    ap.add_argument("--topic", default=DEFAULT_ODOM_TOPIC)
    ap.add_argument(
        "--skip",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help="ignore the first SECONDS of each bag",
    )
    ap.add_argument("--sort", choices=SORT_KEYS, help="also print a ranking table")
    add_cache_arguments(ap)
    args = ap.parse_args()

    try:
        bags = collect_bag_paths(args.bags, args.bag_list)
    except OSError as e:
        ap.error(f"cannot read bag list: {e}")
    if not bags:
        ap.error("no bags given (pass BAG_DIR arguments and/or --bag-list FILE)")

    results = []
    failures = []
    mode = cache_mode(args)
    cache = MotionCache(mode)
    key = analysis_key(args.topic, args.skip)
    cached_count = 0
    for bag in bags:
        r = cache.results(bag, key)
        if r is not None:
            cached_count += 1
        else:
            try:
                r = analyse(read_odom(bag, args.topic), args.skip)
            except Exception as e:  # keep going over the other bags; failures are not cached
                print(f"\n{bag}\n  ERROR: {e}", file=sys.stderr)
                failures.append((bag, str(e)))
                continue
            cache.remember(bag, key, r)
        print_report(bag, r)
        results.append((bag, r))
    cache.save()
    if mode is CacheMode.USE:
        print(f"\n{cached_count}/{len(bags)} bags from cache", file=sys.stderr)

    if args.sort and results:
        key = SORT_KEYS[args.sort]
        results.sort(key=lambda br: br[1][key], reverse=True)
        print(f"\nranked by {args.sort}:")
        print(
            f"  {'travel m':>9} {'offset m':>9} {'accel m/s²':>11} {'rot °/s':>8} {'dur s':>7}  bag"
        )
        for bag, r in results:
            print(
                f"  {r['travel_m']:9.1f} {r['offset_m']:9.1f} {r['accel_ms2']:11.2f} "
                f"{r['rot_dps']:8.1f} {r['duration_s']:7.1f}  {bag}"
            )

    if args.csv:
        try:
            write_csv(args.csv, results, failures)
        except OSError as e:
            print(f"\nERROR: cannot write {args.csv}: {e}", file=sys.stderr)
            sys.exit(1)
        print(
            f"\nwrote {len(results)} bags ({len(failures)} failed) to {os.path.abspath(args.csv)}"
        )


if __name__ == "__main__":
    main()
