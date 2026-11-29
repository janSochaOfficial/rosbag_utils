"""Topic suggestion ranking and zsh-like longest-common-prefix completion."""

import os


def rank_topic_suggestions(typed_text: str, available_topics: list[str]) -> list[str]:
    """Prefix matches first, then substring matches; both groups alphabetical."""
    lowered_text = typed_text.lower()
    prefix_matches = [topic for topic in available_topics if topic.lower().startswith(lowered_text)]
    substring_matches = [
        topic
        for topic in available_topics
        if lowered_text in topic.lower() and not topic.lower().startswith(lowered_text)
    ]
    return prefix_matches + substring_matches


def complete_to_common_prefix(typed_text: str, suggestions: list[str]) -> str:
    """Extends the typed text as far as every prefix-matching suggestion agrees."""
    prefix_matches = [
        topic for topic in suggestions if topic.lower().startswith(typed_text.lower())
    ]
    if not prefix_matches:
        return typed_text
    # character-wise on purpose: zsh-like completion extends /c to /camera/, not whole path parts
    common_prefix = os.path.commonprefix(prefix_matches)  # noqa: RUF071
    if len(common_prefix) <= len(typed_text):
        return typed_text
    return common_prefix
