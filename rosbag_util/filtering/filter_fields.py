"""Editable boundary fields: numeric values (duration, size) and dates."""

from datetime import datetime


class FilterField:
    """Common interface every filter field exposes to the TUI."""

    label = ""

    def increment(self) -> None: ...
    def decrement(self) -> None: ...
    def type_character(self, character: str) -> None: ...
    def backspace(self) -> None: ...
    def clear(self) -> None: ...
    def complete(self) -> None: ...
    def accept(self) -> None: ...
    def remove_last_topic(self) -> None: ...
    def on_focus(self) -> None: ...

    @property
    def display_text(self) -> str:
        return ""

    @property
    def is_valid(self) -> bool:
        return True


class BoundedValueField(FilterField):
    """A float value autofilled with a boundary, stepped with up/down, or typed by hand.

    Subclasses only define how a value is converted to and from text.
    """

    allowed_characters = ""

    def __init__(
        self, label: str, default_value: float, lower_limit: float, upper_limit: float, step: float
    ):
        self.label = label
        self.default_value = default_value
        self.lower_limit = lower_limit
        self.upper_limit = upper_limit
        self.step = step
        self.text = self.format_value(default_value)
        self.should_replace_on_type = False

    def format_value(self, value: float) -> str:
        raise NotImplementedError

    def parse_text(self, text: str) -> float:
        raise NotImplementedError

    @property
    def value(self) -> float | None:
        try:
            return self.parse_text(self.text)
        except ValueError:
            return None

    @property
    def is_valid(self) -> bool:
        return self.value is not None

    @property
    def display_text(self) -> str:
        return self.text

    def set_value(self, new_value: float) -> None:
        clamped_value = min(max(new_value, self.lower_limit), self.upper_limit)
        self.text = self.format_value(clamped_value)
        self.should_replace_on_type = False

    def increment(self) -> None:
        current_value = self.value if self.is_valid else self.default_value
        self.set_value(current_value + self.step)

    def decrement(self) -> None:
        current_value = self.value if self.is_valid else self.default_value
        self.set_value(current_value - self.step)

    def on_focus(self) -> None:
        self.should_replace_on_type = True

    def type_character(self, character: str) -> None:
        if character not in self.allowed_characters:
            return
        if self.should_replace_on_type:
            self.text = ""
            self.should_replace_on_type = False
        self.text += character

    def backspace(self) -> None:
        self.should_replace_on_type = False
        self.text = self.text[:-1]

    def clear(self) -> None:
        self.set_value(self.default_value)


class NumericField(BoundedValueField):
    def __init__(
        self,
        label: str,
        default_value: float,
        lower_limit: float,
        upper_limit: float,
        step: float,
        display_decimals: int,
        allowed_characters: str,
    ):
        self.display_decimals = display_decimals
        self.allowed_characters = allowed_characters
        super().__init__(label, default_value, lower_limit, upper_limit, step)

    def format_value(self, value: float) -> str:
        return f"{value:.{self.display_decimals}f}"

    def parse_text(self, text: str) -> float:
        return float(text)


class DateField(BoundedValueField):
    """Stores a POSIX timestamp, shows and accepts it as a formatted local date."""

    def __init__(
        self,
        label: str,
        default_value: float,
        lower_limit: float,
        upper_limit: float,
        step: float,
        date_format: str,
        allowed_characters: str,
    ):
        self.date_format = date_format
        self.allowed_characters = allowed_characters
        super().__init__(label, default_value, lower_limit, upper_limit, step)

    def format_value(self, value: float) -> str:
        return datetime.fromtimestamp(value).strftime(self.date_format)

    def parse_text(self, text: str) -> float:
        return datetime.strptime(text, self.date_format).timestamp()
