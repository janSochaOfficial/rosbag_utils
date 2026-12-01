"""curses event loop: routes key presses to the active filter field and redraws."""

import contextlib
import curses
import os
import sys

from rosbag_util.filtering.bag_filter import BagFilter
from rosbag_util.indexing.bag_record import BagRecord
from rosbag_util.settings import (
    COLOR_PAIR_DEFINITIONS,
    DEFAULT_EXPORT_FILENAME,
    ESCAPE_DELAY_MILLISECONDS,
    EXPORT_PROMPT_LABEL,
    HELP_TEXT,
    KEY_ACCEPT,
    KEY_BACKSPACE,
    KEY_CANCEL_EXPORT,
    KEY_CLEAR_FIELD,
    KEY_COMPLETE,
    KEY_DECREMENT,
    KEY_DELETE_TOPIC,
    KEY_EXPORT,
    KEY_INCREMENT,
    KEY_NEXT_FILTER,
    KEY_PREVIOUS_FILTER,
    KEY_QUIT,
    KEY_RESET_ALL,
    KEY_RESIZE,
    KEY_RESULTS_PAGE_DOWN,
    KEY_RESULTS_PAGE_UP,
    PRINTABLE_ASCII_FIRST,
    PRINTABLE_ASCII_LAST,
)
from rosbag_util.tui.export_prompt import ExportPrompt
from rosbag_util.tui.tui_render import draw_screen

FALLBACK_TERMINALS = ("xterm-256color", "xterm", "vt100")


class BagBrowserApp:
    def __init__(self, bags: list[BagRecord], bag_filter: BagFilter, root_directory: str):
        self.bags = bags
        self.bag_filter = bag_filter
        self.root_directory = root_directory
        self.active_index = 0
        self.scroll_offset = 0
        self.visible_row_count = 0
        self.export_prompt = ExportPrompt(DEFAULT_EXPORT_FILENAME)
        self.status_message = ""
        self.field_actions = {
            KEY_INCREMENT: lambda field: field.increment(),
            KEY_DECREMENT: lambda field: field.decrement(),
            KEY_COMPLETE: lambda field: field.complete(),
            KEY_ACCEPT: lambda field: field.accept(),
            KEY_BACKSPACE: lambda field: field.backspace(),
            KEY_CLEAR_FIELD: lambda field: field.clear(),
            KEY_DELETE_TOPIC: lambda field: self.bag_filter.topics.remove_last_topic(),
        }

    @property
    def active_field(self):
        return self.bag_filter.fields_in_order[self.active_index]

    def switch_field(self, direction: int) -> None:
        field_count = len(self.bag_filter.fields_in_order)
        self.active_index = (self.active_index + direction) % field_count
        self.active_field.on_focus()

    def scroll_results(self, direction: int, matching_count: int) -> None:
        page_size = max(self.visible_row_count, 1)
        last_page_start = max(matching_count - page_size, 0)
        self.scroll_offset = min(
            max(self.scroll_offset + direction * page_size, 0), last_page_start
        )

    def handle_export_prompt_key(self, key: int, matching_bags: list[BagRecord]) -> None:
        if key in KEY_CANCEL_EXPORT:
            self.export_prompt.close()
        elif key in KEY_ACCEPT:
            self.status_message = self.export_prompt.export(matching_bags)
        elif key in KEY_BACKSPACE:
            self.export_prompt.backspace()
        elif PRINTABLE_ASCII_FIRST <= key <= PRINTABLE_ASCII_LAST:
            self.export_prompt.type_character(chr(key))

    def handle_key(self, key: int, matching_bags: list[BagRecord]) -> bool:
        """Returns False when the user asked to quit."""
        if key in KEY_RESIZE:
            return True
        self.status_message = ""
        if self.export_prompt.is_open:
            self.handle_export_prompt_key(key, matching_bags)
            return True
        matching_count = len(matching_bags)
        if key in KEY_QUIT:
            return False
        if key in KEY_NEXT_FILTER:
            self.switch_field(+1)
        elif key in KEY_PREVIOUS_FILTER:
            self.switch_field(-1)
        elif key in KEY_RESULTS_PAGE_DOWN:
            self.scroll_results(+1, matching_count)
        elif key in KEY_RESULTS_PAGE_UP:
            self.scroll_results(-1, matching_count)
        elif key in KEY_RESET_ALL:
            self.bag_filter.reset()
        elif key in KEY_EXPORT:
            self.export_prompt.open()
        else:
            self.dispatch_to_field(key)
        return True

    def dispatch_to_field(self, key: int) -> None:
        for bound_keys, action in self.field_actions.items():
            if key in bound_keys:
                action(self.active_field)
                self.scroll_offset = 0
                return
        if PRINTABLE_ASCII_FIRST <= key <= PRINTABLE_ASCII_LAST:
            self.active_field.type_character(chr(key))
            self.scroll_offset = 0

    def run(self, screen: curses.window) -> None:
        curses.use_default_colors()
        for pair_id, (foreground, background) in COLOR_PAIR_DEFINITIONS.items():
            curses.init_pair(pair_id, foreground, background)
        screen.keypad(True)
        is_running = True
        while is_running:
            matching_bags = self.bag_filter.apply(self.bags)
            self.visible_row_count = draw_screen(
                screen,
                self.bag_filter,
                self.active_index,
                matching_bags,
                len(self.bags),
                self.scroll_offset,
                self.root_directory,
                self.compose_bottom_line(len(matching_bags)),
                self.export_prompt.is_open,
            )
            is_running = self.handle_key(screen.getch(), matching_bags)

    def compose_bottom_line(self, matching_count: int) -> str:
        if self.export_prompt.is_open:
            return EXPORT_PROMPT_LABEL.format(count=matching_count) + self.export_prompt.filename
        return self.status_message or HELP_TEXT


def ensure_known_terminal() -> None:
    """Fall back to a common terminfo entry when $TERM is unknown on this host.

    Happens e.g. over SSH from kitty (TERM=xterm-kitty) to a machine without
    kitty's terminfo installed.
    """
    original_terminal = os.environ.get("TERM", "unknown")
    for candidate in (original_terminal, *FALLBACK_TERMINALS):
        try:
            curses.setupterm(term=candidate)
        except curses.error:
            continue
        os.environ["TERM"] = candidate
        if candidate != original_terminal:
            print(
                f"Terminal '{original_terminal}' unknown here, using '{candidate}'", file=sys.stderr
            )
        return
    raise SystemExit(f"No usable terminfo entry for TERM={original_terminal}")


def run_browser(bags: list[BagRecord], bag_filter: BagFilter, root_directory: str) -> None:
    os.environ.setdefault("ESCDELAY", str(ESCAPE_DELAY_MILLISECONDS))
    ensure_known_terminal()
    with contextlib.suppress(KeyboardInterrupt):
        curses.wrapper(BagBrowserApp(bags, bag_filter, root_directory).run)
