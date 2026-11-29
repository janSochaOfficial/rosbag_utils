"""Loads config.yaml and exposes its values as module-level constants."""

import curses
import os

import yaml

CONFIG_PATH_ENVIRONMENT_VARIABLE = "ROSBAG_UTIL_CONFIG"
PROJECT_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_DIRECTORY, "config.yaml")

# ---------------------------------------------------------------- fixed facts, not settings
BAG_METADATA_FILENAME = "metadata.yaml"
BAG_METADATA_ROOT_KEY = "rosbag2_bagfile_information"
SQLITE_BAG_EXTENSION = ".db3"
NANOSECONDS_PER_SECOND = 1_000_000_000
BYTES_PER_MEGABYTE = 1024 * 1024
PRINTABLE_ASCII_FIRST = 32
PRINTABLE_ASCII_LAST = 126
CTRL_LETTER_OFFSET = ord("a") - 1  # ctrl+a == 1 ... ctrl+z == 26
FUNCTION_KEY_COUNT = 12
CSV_BAG_COLUMN = "bag"
CSV_ERROR_COLUMN = "error"
KEY_RESIZE = (curses.KEY_RESIZE,)

NAMED_KEY_CODES = {
    "left": (curses.KEY_LEFT,),
    "right": (curses.KEY_RIGHT,),
    "up": (curses.KEY_UP,),
    "down": (curses.KEY_DOWN,),
    "tab": (ord("\t"),),
    "enter": (ord("\n"), ord("\r"), curses.KEY_ENTER),
    "backspace": (curses.KEY_BACKSPACE, 127, 8),
    "delete": (curses.KEY_DC,),
    "esc": (27,),
    "pageup": (curses.KEY_PPAGE,),
    "pagedown": (curses.KEY_NPAGE,),
    "home": (curses.KEY_HOME,),
    "end": (curses.KEY_END,),
    **{f"f{number}": (curses.KEY_F0 + number,) for number in range(1, FUNCTION_KEY_COUNT + 1)},
}
NAMED_COLORS = {
    "default": -1,
    "black": curses.COLOR_BLACK,
    "red": curses.COLOR_RED,
    "green": curses.COLOR_GREEN,
    "yellow": curses.COLOR_YELLOW,
    "blue": curses.COLOR_BLUE,
    "magenta": curses.COLOR_MAGENTA,
    "cyan": curses.COLOR_CYAN,
    "white": curses.COLOR_WHITE,
}


class SettingsError(SystemExit):
    """SystemExit so a broken config prints one clear line instead of a traceback."""


def load_config_file() -> tuple[dict, str]:
    config_path = os.environ.get(CONFIG_PATH_ENVIRONMENT_VARIABLE, DEFAULT_CONFIG_PATH)
    try:
        with open(config_path, encoding="utf-8") as config_file:
            loaded_config = yaml.safe_load(config_file)
    except (OSError, yaml.YAMLError) as error:
        raise SettingsError(f"cannot load config {config_path}: {error}") from error
    if not isinstance(loaded_config, dict):
        raise SettingsError(f"config {config_path} is not a YAML mapping")
    return loaded_config, config_path


CONFIG, CONFIG_PATH = load_config_file()


def require(dotted_name: str):
    """Looks up e.g. 'layout.field_gap', naming the missing entry when it is absent."""
    current_value = CONFIG
    for name_part in dotted_name.split("."):
        if not isinstance(current_value, dict) or name_part not in current_value:
            raise SettingsError(f"{CONFIG_PATH}: missing setting '{dotted_name}'")
        current_value = current_value[name_part]
    return current_value


def parse_key_name(key_name: str) -> tuple[int, ...]:
    normalized_name = str(key_name).strip().lower()
    if normalized_name in NAMED_KEY_CODES:
        return NAMED_KEY_CODES[normalized_name]
    if (
        normalized_name.startswith("ctrl+")
        and len(normalized_name) == len("ctrl+x")
        and normalized_name[-1].isalpha()
    ):
        return (ord(normalized_name[-1]) - CTRL_LETTER_OFFSET,)
    if len(str(key_name)) == 1:
        return (ord(str(key_name)),)
    raise SettingsError(f"{CONFIG_PATH}: unknown key name '{key_name}'")


def key_binding(action_name: str) -> tuple[int, ...]:
    key_names = require(f"keys.{action_name}")
    if isinstance(key_names, str):
        key_names = [key_names]
    return tuple(code for key_name in key_names for code in parse_key_name(key_name))


def parse_color(color_name: str) -> int:
    if color_name not in NAMED_COLORS:
        raise SettingsError(f"{CONFIG_PATH}: unknown colour '{color_name}'")
    return NAMED_COLORS[color_name]


# ---------------------------------------------------------------- key bindings
KEY_NEXT_FILTER = key_binding("next_filter")
KEY_PREVIOUS_FILTER = key_binding("previous_filter")
KEY_INCREMENT = key_binding("increment")
KEY_DECREMENT = key_binding("decrement")
KEY_COMPLETE = key_binding("complete")
KEY_ACCEPT = key_binding("accept")
KEY_BACKSPACE = key_binding("backspace")
KEY_DELETE_TOPIC = key_binding("delete_topic")
KEY_CLEAR_FIELD = key_binding("clear_field")
KEY_RESET_ALL = key_binding("reset_all")
KEY_RESULTS_PAGE_UP = key_binding("results_page_up")
KEY_RESULTS_PAGE_DOWN = key_binding("results_page_down")
KEY_EXPORT = key_binding("export")
KEY_CANCEL_EXPORT = key_binding("cancel_export")
KEY_QUIT = key_binding("quit")
ESCAPE_DELAY_MILLISECONDS = int(require("escape_delay_milliseconds"))
HELP_TEXT = str(require("help_text"))

# ---------------------------------------------------------------- filters and formatting
DURATION_STEP_SECONDS = float(require("filter_steps.duration_seconds"))
SIZE_STEP_MEGABYTES = float(require("filter_steps.size_megabytes"))
DATE_STEP_SECONDS = float(require("filter_steps.date_seconds"))
DATE_FORMAT = str(require("formatting.date_format"))
DURATION_DISPLAY_DECIMALS = int(require("formatting.duration_decimals"))
SIZE_DISPLAY_DECIMALS = int(require("formatting.size_decimals"))
NUMERIC_INPUT_CHARACTERS = str(require("formatting.numeric_input_characters"))
DATE_INPUT_CHARACTERS = str(require("formatting.date_input_characters"))
LABEL_TOPICS = str(require("labels.topics"))
LABEL_DURATION_MIN = str(require("labels.duration_min"))
LABEL_DURATION_MAX = str(require("labels.duration_max"))
LABEL_SIZE_MAX = str(require("labels.size_max"))
LABEL_DATE_FROM = str(require("labels.date_from"))
LABEL_DATE_TO = str(require("labels.date_to"))
DEFAULT_EXPORT_FILENAME = str(require("export.default_filename"))
EXPORT_PROMPT_LABEL = str(require("export.prompt_label"))

# ---------------------------------------------------------------- layout
MAX_VISIBLE_SUGGESTIONS = int(require("layout.max_visible_suggestions"))
FIELD_GAP = int(require("layout.field_gap"))
COLUMN_DATE_WIDTH = int(require("layout.column_date_width"))
COLUMN_DURATION_WIDTH = int(require("layout.column_duration_width"))
COLUMN_SIZE_WIDTH = int(require("layout.column_size_width"))
COLUMN_TOPIC_COUNT_WIDTH = int(require("layout.column_topic_count_width"))
MINIMUM_TERMINAL_WIDTH = int(require("layout.minimum_terminal_width"))
MINIMUM_TERMINAL_HEIGHT = int(require("layout.minimum_terminal_height"))

# ---------------------------------------------------------------- colours (curses pair ids)
COLOR_PAIR_ACTIVE_FIELD = 1
COLOR_PAIR_SUGGESTION_SELECTED = 2
COLOR_PAIR_SELECTED_TOPIC = 3
COLOR_PAIR_INVALID = 4
COLOR_PAIR_HEADER = 5
COLOR_PAIR_CONFIG_NAMES = {
    COLOR_PAIR_ACTIVE_FIELD: "active_field",
    COLOR_PAIR_SUGGESTION_SELECTED: "suggestion_selected",
    COLOR_PAIR_SELECTED_TOPIC: "selected_topic",
    COLOR_PAIR_INVALID: "invalid",
    COLOR_PAIR_HEADER: "header",
}
COLOR_PAIR_DEFINITIONS = {
    pair_id: tuple(parse_color(color_name) for color_name in require(f"colors.{config_name}"))
    for pair_id, config_name in COLOR_PAIR_CONFIG_NAMES.items()
}

# ---------------------------------------------------------------- bag_motion.py
DEFAULT_ODOM_TOPIC = str(require("bag_motion.default_odom_topic"))
RESAMPLE_HZ = float(require("bag_motion.resample_hz"))
POSITION_SMOOTH_S = float(require("bag_motion.position_smooth_s"))
RATE_SMOOTH_S = float(require("bag_motion.rate_smooth_s"))
MAX_GAP_S = float(require("bag_motion.max_gap_s"))
SORT_KEYS = dict(require("bag_motion.sort_keys"))
BAG_LIST_COMMENT_PREFIX = str(require("bag_motion.bag_list_comment_prefix"))
CSV_FLOAT_DECIMALS = int(require("bag_motion.csv_float_decimals"))
