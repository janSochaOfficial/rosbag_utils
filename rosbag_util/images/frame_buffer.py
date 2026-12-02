"""Background work for the image browser, so a key press rarely waits for chafa.

RenderBuffer turns frames into chafa output on worker threads and keeps recent results.
FramePrefetcher follows the current frame and, with its own bag reader, finds the frames that
the next presses of forward / backward would show at the current step size, then asks the
RenderBuffer to render them ahead of time.
"""

import contextlib
import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from rosbag_util.images.bag_image_reader import BagImageReader, Frame

RenderKey = tuple[str, int, int, int]  # topic, frame timestamp ns, columns, rows
StepKey = tuple[str, int, int, int]  # topic, from timestamp ns, direction (+1 / -1), step ns
StepResult = tuple[Frame | None, str]  # frame reached and status message, as BagImageReader.step
FORWARD = 1
BACKWARD = -1


class RenderBuffer:
    """Renders frames on a thread pool. Jobs for frames that are no longer wanted by the time a
    worker gets to them (the user moved on) are skipped."""

    def __init__(
        self, render_frame: Callable[[Frame, int, int], str], worker_count: int, max_entries: int
    ):
        self.render_frame = render_frame
        self.max_entries = max_entries
        self.executor = ThreadPoolExecutor(worker_count, thread_name_prefix="chafa")
        self.lock = threading.Lock()
        self.outputs: OrderedDict[RenderKey, str] = OrderedDict()
        self.in_flight: set[RenderKey] = set()
        self.wanted: set[RenderKey] = set()

    def get(self, key: RenderKey) -> str | None:
        with self.lock:
            if key not in self.outputs:
                return None
            self.outputs.move_to_end(key)
            return self.outputs[key]

    def focus(self, key: RenderKey) -> None:
        """The shown frame changed: only it is wanted until the prefetcher asks for more."""
        with self.lock:
            self.wanted = {key}

    def request(self, key: RenderKey, frame: Frame) -> None:
        with self.lock:
            self.wanted.add(key)
            if key in self.outputs or key in self.in_flight:
                return
            self.in_flight.add(key)
        self.executor.submit(self.render_job, key, frame)

    def render_job(self, key: RenderKey, frame: Frame) -> None:
        with self.lock:
            if key not in self.wanted:
                self.in_flight.discard(key)
                return
        _, _, columns, rows = key
        try:
            output = self.render_frame(frame, columns, rows)
        except Exception as error:  # shown in place of the image instead of killing the worker
            output = f"render failed: {error}"
        with self.lock:
            self.in_flight.discard(key)
            self.outputs[key] = output
            self.evict()

    def evict(self) -> None:
        """Drops the least recently used outputs that are not wanted. Caller holds the lock."""
        for old_key in list(self.outputs):
            if len(self.outputs) <= self.max_entries:
                return
            if old_key not in self.wanted:
                del self.outputs[old_key]

    def close(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)


class FramePrefetcher:
    """Walks prefetch_steps steps forward and backward from the current frame on a background
    thread, remembering where each step lands and rendering the frames found."""

    def __init__(
        self,
        bag_path: str,
        render_buffer: RenderBuffer,
        prefetch_steps: int,
        max_entries: int,
    ):
        self.reader = BagImageReader(bag_path)  # rosbag2 readers are not thread safe
        self.render_buffer = render_buffer
        self.prefetch_steps = prefetch_steps
        self.max_entries = max_entries
        self.condition = threading.Condition()
        self.target: tuple[str, int, int, int, int] | None = None
        self.generation = 0  # bumped when the target changes; stale work stops early
        self.stopped = False
        self.step_results: OrderedDict[StepKey, StepResult] = OrderedDict()
        self.thread = threading.Thread(target=self.run, name="prefetch", daemon=True)
        self.thread.start()

    def follow(self, topic: str, frame_ns: int, step_ns: int, columns: int, rows: int) -> None:
        target = (topic, frame_ns, step_ns, columns, rows)
        with self.condition:
            if target == self.target:
                return
            self.target = target
            self.generation += 1
            self.condition.notify()

    def lookup(self, topic: str, from_ns: int, direction: int, step_ns: int) -> StepResult | None:
        with self.condition:
            return self.step_results.get((topic, from_ns, direction, step_ns))

    def close(self) -> None:
        with self.condition:
            self.stopped = True
            self.condition.notify()

    # ------------------------------------------------------------------ background thread
    def run(self) -> None:
        handled_generation = 0
        while True:
            with self.condition:
                while not self.stopped and self.generation == handled_generation:
                    self.condition.wait()
                if self.stopped:
                    return
                target, handled_generation = self.target, self.generation
            # a failed prefetch only means the next key press reads the frame itself
            with contextlib.suppress(Exception):
                self.prefetch(target, handled_generation)

    def prefetch(self, target: tuple[str, int, int, int, int], generation: int) -> None:
        topic, frame_ns, step_ns, columns, rows = target
        if self.reader.topic != topic:
            self.reader.select_topic(topic)
        positions: dict[int, int | None] = {FORWARD: frame_ns, BACKWARD: frame_ns}
        # nearest first, alternating directions: +1, -1, +2, -2, ...
        for _ in range(self.prefetch_steps):
            for direction in (FORWARD, BACKWARD):
                from_ns = positions[direction]
                if from_ns is None or self.generation != generation:
                    continue
                frame = self.step_once(topic, from_ns, direction, step_ns)
                if frame is None or frame.timestamp_ns == from_ns:
                    positions[direction] = None  # start or end of the bag
                    continue
                positions[direction] = frame.timestamp_ns
                self.render_buffer.request((topic, frame.timestamp_ns, columns, rows), frame)

    def step_once(self, topic: str, from_ns: int, direction: int, step_ns: int) -> Frame | None:
        key = (topic, from_ns, direction, step_ns)
        with self.condition:
            result = self.step_results.get(key)
        if result is None:
            result = self.reader.step(from_ns, direction, step_ns)
            with self.condition:
                self.step_results[key] = result
                while len(self.step_results) > self.max_entries:
                    self.step_results.popitem(last=False)
        return result[0]
