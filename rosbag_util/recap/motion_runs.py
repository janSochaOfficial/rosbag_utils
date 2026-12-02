"""Runs of equally labelled samples, with too-short runs merged into their neighbours.

Run i covers the samples from its start_index up to the next run's start_index, so consecutive
runs share their boundary instant and together cover the whole track without gaps.
"""

from dataclasses import dataclass

from rosbag_util.recap.motion_classification import MotionLabel


@dataclass
class Run:
    label: MotionLabel
    start_index: int
    end_index: int  # boundary sample shared with the next run

    @property
    def sample_count(self):
        return self.end_index - self.start_index


def runs_from_labels(labels):
    runs = []
    for index, label in enumerate(labels):
        if runs and runs[-1].label == label:
            continue
        if runs:
            runs[-1].end_index = index
        runs.append(Run(label, index, index))
    runs[-1].end_index = len(labels) - 1
    return runs


def join_equal_neighbours(runs):
    joined = [runs[0]]
    for run in runs[1:]:
        if run.label == joined[-1].label:
            joined[-1].end_index = run.end_index
        else:
            joined.append(run)
    return joined


def absorb_into_longer_neighbour(runs, short_index):
    short_run = runs[short_index]
    previous_run = runs[short_index - 1] if short_index > 0 else None
    next_run = runs[short_index + 1] if short_index + 1 < len(runs) else None
    if next_run is None or (
        previous_run is not None and previous_run.sample_count >= next_run.sample_count
    ):
        previous_run.end_index = short_run.end_index
    else:
        next_run.start_index = short_run.start_index
    del runs[short_index]


def absorb_short_runs(runs, min_samples):
    """Repeatedly merges the shortest run into its longer neighbour until every run lasts at
    least min_samples (or one run is left). Shortest first, so noise never swallows real motion."""
    runs = join_equal_neighbours(runs)
    while len(runs) > 1:
        shortest_index = min(range(len(runs)), key=lambda index: runs[index].sample_count)
        if runs[shortest_index].sample_count >= min_samples:
            break
        absorb_into_longer_neighbour(runs, shortest_index)
        runs = join_equal_neighbours(runs)
    return runs
