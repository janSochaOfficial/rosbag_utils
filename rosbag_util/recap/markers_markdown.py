"""The "Markers" part of recap.md: per topic, when each marker was shown and what it showed."""

from collections import defaultdict

from rosbag_util.recap.markers_section import SECTION_NAME as MARKERS_SECTION_NAME
from rosbag_util.settings import (
    RECAP_MARKDOWN_EXCLUDE_TOPICS,
    RECAP_MARKDOWN_MAX_MARKER_ROWS,
    RECAP_MARKDOWN_MAX_TEXT_LENGTH,
    RECAP_MARKDOWN_TOPICS,
)

TEXT_LINE_SEPARATOR = " / "
ELLIPSIS = "…"
POSITION_DECIMALS = 2


def table_cell(text):
    """One line, cut to the configured length, with the table separator escaped."""
    single_line = TEXT_LINE_SEPARATOR.join(
        line.strip() for line in text.splitlines() if line.strip()
    )
    if len(single_line) > RECAP_MARKDOWN_MAX_TEXT_LENGTH:
        single_line = single_line[: RECAP_MARKDOWN_MAX_TEXT_LENGTH - len(ELLIPSIS)] + ELLIPSIS
    return single_line.replace("|", "\\|")


def describe_content(item):
    """The text if the marker has one, otherwise where it was last drawn."""
    if "text" in item:
        changes = f" ({item['text_changes']} texts)" if item["text_changes"] > 1 else ""
        return table_cell(item["text"]) + changes
    position = item["position"]["last"]
    coordinates = ", ".join(f"{position[axis]:.{POSITION_DECIMALS}f}" for axis in ("x", "y", "z"))
    frame = f" in {item['frame']}" if item["frame"] else ""
    points = f", {count_noun(item['points'], 'point')}" if "points" in item else ""
    return f"at ({coordinates}){frame}{points}, {item['color_name']} ({item['color']})"


def count_noun(count, noun):
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def marker_name(item):
    namespace = item["ns"] or "(no ns)"
    return table_cell(f"{namespace} #{item['id']}")


def render_topic(topic, topic_summary, items, is_generated):
    type_names = ", ".join(f"{count} {name}" for name, count in topic_summary["types"].items())
    lines = [
        "",
        f"### `{topic}`" + (" (generated)" if is_generated else ""),
        "",
        f"{count_noun(topic_summary['appearances'], 'appearance')} of "
        f"{count_noun(topic_summary['distinct_markers'], 'marker')} ({type_names or 'none'}), "
        f"{count_noun(topic_summary['markers_received'], 'marker')} received.",
    ]
    if not items:
        return lines
    lines += [
        "",
        "| Time [s] | Marker | Type | Updates | Content |",
        "|---------:|--------|------|--------:|---------|",
    ]
    for item in items[:RECAP_MARKDOWN_MAX_MARKER_ROWS]:
        lines.append(
            f"| {item['start_s']:.1f} - {item['end_s']:.1f} | {marker_name(item)} "
            f"| {item['type']} | {item['updates']} | {describe_content(item)} |"
        )
    hidden_count = len(items) - RECAP_MARKDOWN_MAX_MARKER_ROWS
    if hidden_count > 0:
        lines += ["", f"… and {hidden_count} more (see the JSON file)."]
    return lines


def is_topic_shown(topic, shown_topics):
    """shown_topics: the topics to show (empty = all), before markdown_exclude_topics."""
    if shown_topics and topic not in shown_topics:
        return False
    return topic not in RECAP_MARKDOWN_EXCLUDE_TOPICS


def render_markers(document, shown_topics=None):
    """shown_topics: --markdown-topic, or None for the markdown_topics setting."""
    if shown_topics is None:
        shown_topics = RECAP_MARKDOWN_TOPICS
    summary = document["summary"][MARKERS_SECTION_NAME]
    lines = ["", "## Markers"]
    if not summary["topics"]:
        return [*lines, "", "No marker topics in the bag."]
    items_by_topic = defaultdict(list)
    for item in document[MARKERS_SECTION_NAME]:
        items_by_topic[item["topic"]].append(item)
    hidden_topics = [
        topic for topic in summary["topics"] if not is_topic_shown(topic, shown_topics)
    ]
    generated_topics = summary.get("generated_topics", [])
    for topic, topic_summary in summary["topics"].items():
        if topic not in hidden_topics:
            is_generated = topic in generated_topics
            lines += render_topic(topic, topic_summary, items_by_topic[topic], is_generated)
    if hidden_topics:
        topic_list = ", ".join(f"`{topic}`" for topic in hidden_topics)
        lines += ["", f"Not shown here, but in the JSON: {topic_list}."]
    return lines
