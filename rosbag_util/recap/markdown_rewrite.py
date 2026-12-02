"""bag_recap.py --markdown-only: recap.md rendered again from the recap.json in the bag folder."""

from rosbag_util.caching.folder_cache import write_text_atomically
from rosbag_util.recap.recap_builder import (
    RECAP_FORMAT_VERSION,
    markdown_path,
    read_existing_recap,
    recap_path,
)
from rosbag_util.recap.recap_markdown import render_markdown


class RecapMissingError(RuntimeError):
    pass


def rewrite_markdown(bag_path, shown_marker_topics=None):
    """Renders recap.md again from the existing recap.json, with the current markdown settings.
    The bag is not read. Raises RecapMissingError without a usable recap.json, OSError when
    recap.md cannot be written."""
    document = read_existing_recap(bag_path)
    if not isinstance(document, dict):
        raise RecapMissingError(f"no readable {recap_path(bag_path)}")
    if document.get("format_version") != RECAP_FORMAT_VERSION:
        raise RecapMissingError(
            f"{recap_path(bag_path)} is format {document.get('format_version')}, this version "
            f"renders format {RECAP_FORMAT_VERSION}: recap the bag again without --markdown-only"
        )
    write_text_atomically(markdown_path(bag_path), render_markdown(document, shown_marker_topics))
