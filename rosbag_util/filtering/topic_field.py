"""Topic textbox with suggestion list and zsh-like Tab completion."""

from rosbag_util.filtering.filter_fields import FilterField
from rosbag_util.filtering.topic_completion import complete_to_common_prefix, rank_topic_suggestions

NO_SUGGESTION_HIGHLIGHTED = -1


class TopicField(FilterField):
    def __init__(self, label: str, available_topics: list[str]):
        self.label = label
        self.available_topics = sorted(available_topics)
        self.text = ""
        self.selected_topics: list[str] = []
        self.highlighted_index = NO_SUGGESTION_HIGHLIGHTED
        self.frozen_completion_text: str | None = None  # keeps the list stable while Tab cycles

    @property
    def display_text(self) -> str:
        return self.text

    @property
    def suggestions(self) -> list[str]:
        unselected_topics = [
            topic for topic in self.available_topics if topic not in self.selected_topics
        ]
        query_text = (
            self.text if self.frozen_completion_text is None else self.frozen_completion_text
        )
        return rank_topic_suggestions(query_text, unselected_topics)

    def reset_completion(self) -> None:
        self.highlighted_index = NO_SUGGESTION_HIGHLIGHTED
        self.frozen_completion_text = None

    @property
    def highlighted_suggestion(self) -> str | None:
        current_suggestions = self.suggestions
        if 0 <= self.highlighted_index < len(current_suggestions):
            return current_suggestions[self.highlighted_index]
        return None

    def increment(self) -> None:
        """Up arrow: move highlight towards the textbox (index -1 means 'back in textbox')."""
        self.highlighted_index = max(self.highlighted_index - 1, NO_SUGGESTION_HIGHLIGHTED)
        self.fill_text_while_cycling()

    def decrement(self) -> None:
        """Down arrow: move highlight deeper into the suggestion list."""
        last_index = len(self.suggestions) - 1
        self.highlighted_index = min(self.highlighted_index + 1, last_index)
        self.fill_text_while_cycling()

    def fill_text_while_cycling(self) -> None:
        """After Tab started cycling, arrows behave like zsh menu-select and fill the textbox."""
        if self.frozen_completion_text is None:
            return
        self.text = self.highlighted_suggestion or self.frozen_completion_text

    def type_character(self, character: str) -> None:
        self.text += character
        self.reset_completion()

    def backspace(self) -> None:
        if not self.text:
            self.remove_last_topic()
            return
        self.text = self.text[:-1]
        self.reset_completion()

    def clear(self) -> None:
        self.text = ""
        self.reset_completion()

    def complete(self) -> None:
        """Tab: extend to common prefix; when nothing to extend, fill and cycle suggestions."""
        current_suggestions = self.suggestions
        if not current_suggestions:
            return
        if self.highlighted_index == NO_SUGGESTION_HIGHLIGHTED:
            completed_text = complete_to_common_prefix(self.text, current_suggestions)
            if completed_text != self.text:
                self.text = completed_text
                return
            self.highlighted_index = 0
        elif self.highlighted_suggestion == self.text:
            self.highlighted_index = (self.highlighted_index + 1) % len(current_suggestions)

        if self.frozen_completion_text is None:
            self.frozen_completion_text = self.text
        self.text = current_suggestions[self.highlighted_index]

    def accept(self) -> None:
        """Enter: add highlighted suggestion, or the typed text when it names a known topic."""
        chosen_topic = self.highlighted_suggestion
        if chosen_topic is None and self.text in self.available_topics:
            chosen_topic = self.text
        if chosen_topic is None or chosen_topic in self.selected_topics:
            return
        self.selected_topics.append(chosen_topic)
        self.clear()

    def remove_last_topic(self) -> None:
        if self.selected_topics:
            self.selected_topics.pop()
