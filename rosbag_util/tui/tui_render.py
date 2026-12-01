"""Draws the filter bar, topic suggestions and the bag table onto a curses window."""

import contextlib
import curses
import os

from rosbag_util.filtering.bag_filter import BagFilter
from rosbag_util.filtering.filter_fields import FilterField
from rosbag_util.filtering.topic_field import TopicField
from rosbag_util.indexing.bag_record import BagRecord
from rosbag_util.settings import (
    BYTES_PER_MEGABYTE,
    COLOR_PAIR_ACTIVE_FIELD,
    COLOR_PAIR_HEADER,
    COLOR_PAIR_INVALID,
    COLOR_PAIR_SELECTED_TOPIC,
    COLOR_PAIR_SUGGESTION_SELECTED,
    COLUMN_DATE_WIDTH,
    COLUMN_DURATION_WIDTH,
    COLUMN_SIZE_WIDTH,
    COLUMN_TOPIC_COUNT_WIDTH,
    DATE_FORMAT,
    DURATION_DISPLAY_DECIMALS,
    FIELD_GAP,
    MAX_VISIBLE_SUGGESTIONS,
    MINIMUM_TERMINAL_HEIGHT,
    MINIMUM_TERMINAL_WIDTH,
    SIZE_DISPLAY_DECIMALS,
)


def write_clipped(
    window: curses.window, row: int, column: int, text: str, attributes: int = 0
) -> None:
    """Writes text cut to the window width; curses raises when touching the last cell."""
    height, width = window.getmaxyx()
    if row >= height or column >= width:
        return
    with contextlib.suppress(curses.error):
        window.addstr(row, column, text[: width - column - 1], attributes)


def calculate_field_attributes(field: FilterField, is_active: bool) -> int:
    if not field.is_valid:
        return curses.color_pair(COLOR_PAIR_INVALID)
    if is_active:
        return curses.color_pair(COLOR_PAIR_ACTIVE_FIELD) | curses.A_BOLD
    return curses.A_NORMAL


def draw_filter_bar(
    window: curses.window, first_row: int, bag_filter: BagFilter, active_index: int
) -> tuple[int, tuple[int, int]]:
    """Flows the fields left to right, wrapping lines. Returns (next free row, cursor position)."""
    _, width = window.getmaxyx()
    row, column = first_row, 0
    cursor_position = (first_row, 0)
    for field_index, field in enumerate(bag_filter.fields_in_order):
        field_text = f" {field.label}: {field.display_text} "
        if column > 0 and column + len(field_text) >= width:
            row, column = row + 1, 0
        is_active = field_index == active_index
        write_clipped(window, row, column, field_text, calculate_field_attributes(field, is_active))
        if is_active:
            cursor_position = (row, min(column + len(field_text) - 1, width - 2))
        column += len(field_text) + FIELD_GAP
    return row + 1, cursor_position


def draw_selected_topics(window: curses.window, row: int, topic_field: TopicField) -> int:
    selected_text = "  ".join(topic_field.selected_topics) or "(none - all bags)"
    write_clipped(window, row, 0, " Required topics: ")
    write_clipped(
        window,
        row,
        len(" Required topics: "),
        selected_text,
        curses.color_pair(COLOR_PAIR_SELECTED_TOPIC) | curses.A_BOLD,
    )
    return row + 1


def draw_suggestions(window: curses.window, first_row: int, topic_field: TopicField) -> int:
    suggestions = topic_field.suggestions
    highlighted_index = topic_field.highlighted_index
    window_start = max(0, highlighted_index - MAX_VISIBLE_SUGGESTIONS + 1)
    visible_suggestions = suggestions[window_start : window_start + MAX_VISIBLE_SUGGESTIONS]
    for offset in range(MAX_VISIBLE_SUGGESTIONS):
        row = first_row + offset
        if offset >= len(visible_suggestions):
            continue
        is_highlighted = window_start + offset == highlighted_index
        attributes = (
            curses.color_pair(COLOR_PAIR_SUGGESTION_SELECTED) if is_highlighted else curses.A_DIM
        )
        write_clipped(window, row, 2, f" {visible_suggestions[offset]} ", attributes)
    hidden_count = len(suggestions) - len(visible_suggestions)
    if hidden_count > 0:
        write_clipped(
            window, first_row + MAX_VISIBLE_SUGGESTIONS, 2, f"... {hidden_count} more", curses.A_DIM
        )
    return first_row + MAX_VISIBLE_SUGGESTIONS + 1


def format_column_header() -> str:
    return (
        f"{'Date':<{COLUMN_DATE_WIDTH}} {'Duration':>{COLUMN_DURATION_WIDTH}} "
        f"{'Size':>{COLUMN_SIZE_WIDTH}} {'Topics':>{COLUMN_TOPIC_COUNT_WIDTH}}  Path"
    )


def format_bag_row(bag: BagRecord, root_directory: str) -> str:
    relative_path = os.path.relpath(bag.path, root_directory)
    duration_text = f"{bag.duration_seconds:.{DURATION_DISPLAY_DECIMALS}f}s"
    size_text = f"{bag.size_bytes / BYTES_PER_MEGABYTE:.{SIZE_DISPLAY_DECIMALS}f}MB"
    return (
        f"{bag.start_time.strftime(DATE_FORMAT):<{COLUMN_DATE_WIDTH}} "
        f"{duration_text:>{COLUMN_DURATION_WIDTH}} "
        f"{size_text:>{COLUMN_SIZE_WIDTH}} "
        f"{len(bag.topics):>{COLUMN_TOPIC_COUNT_WIDTH}}  {relative_path}"
    )


def draw_results(
    window: curses.window,
    first_row: int,
    last_row: int,
    bags: list[BagRecord],
    scroll_offset: int,
    root_directory: str,
) -> int:
    """Returns how many result rows fit, so the app can page by that amount."""
    write_clipped(window, first_row, 0, format_column_header(), curses.A_UNDERLINE | curses.A_BOLD)
    visible_row_count = max(last_row - first_row - 1, 0)
    visible_bags = bags[scroll_offset : scroll_offset + visible_row_count]
    for offset, bag in enumerate(visible_bags):
        write_clipped(window, first_row + 1 + offset, 0, format_bag_row(bag, root_directory))
    return visible_row_count


def draw_screen(
    window: curses.window,
    bag_filter: BagFilter,
    active_index: int,
    matching_bags: list[BagRecord],
    total_bag_count: int,
    scroll_offset: int,
    root_directory: str,
    bottom_line: str,
    is_cursor_on_bottom_line: bool,
) -> int:
    window.erase()
    height, width = window.getmaxyx()
    if height < MINIMUM_TERMINAL_HEIGHT or width < MINIMUM_TERMINAL_WIDTH:
        write_clipped(
            window,
            0,
            0,
            f"Terminal too small (min {MINIMUM_TERMINAL_WIDTH}x{MINIMUM_TERMINAL_HEIGHT})",
        )
        window.refresh()
        return 0

    match_summary = f"{len(matching_bags)}/{total_bag_count} bags match"
    header_text = f" rosbag_util bag_search | {match_summary} | {root_directory}"
    write_clipped(
        window, 0, 0, header_text.ljust(width), curses.color_pair(COLOR_PAIR_HEADER) | curses.A_BOLD
    )
    next_row, cursor_position = draw_filter_bar(window, 1, bag_filter, active_index)
    next_row = draw_selected_topics(window, next_row, bag_filter.topics)
    if bag_filter.fields_in_order[active_index] is bag_filter.topics:
        next_row = draw_suggestions(window, next_row, bag_filter.topics)

    help_row = height - 1
    visible_row_count = draw_results(
        window, next_row + 1, help_row, matching_bags, scroll_offset, root_directory
    )
    write_clipped(window, help_row, 0, bottom_line, curses.A_REVERSE)
    if is_cursor_on_bottom_line:
        cursor_position = (help_row, min(len(bottom_line), width - 2))
    window.move(*cursor_position)
    window.refresh()
    return visible_row_count
