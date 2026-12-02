"""Loads config/*.yaml (one file per program) and exposes the values as constants."""

import curses
import os

import yaml

CONFIG_DIRECTORY_ENVIRONMENT_VARIABLE = "ROSBAG_UTIL_CONFIG_DIR"
PROJECT_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_DIRECTORY = os.path.join(PROJECT_DIRECTORY, "config")
SEARCH_CONFIG_FILENAME = "bag_search.yaml"
MOTION_CONFIG_FILENAME = "bag_motion.yaml"
IMAGES_CONFIG_FILENAME = "bag_images.yaml"
CACHE_DIRECTORY = os.path.join(PROJECT_DIRECTORY, ".cache")  # git ignored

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


class ConfigFile:
    def __init__(self, filename: str):
        config_directory = os.environ.get(
            CONFIG_DIRECTORY_ENVIRONMENT_VARIABLE, DEFAULT_CONFIG_DIRECTORY
        )
        self.path = os.path.join(os.path.expanduser(config_directory), filename)
        try:
            with open(self.path, encoding="utf-8") as config_file:
                self.values = yaml.safe_load(config_file)
        except (OSError, yaml.YAMLError) as error:
            raise SettingsError(f"cannot load config {self.path}: {error}") from error
        if not isinstance(self.values, dict):
            raise SettingsError(f"config {self.path} is not a YAML mapping")

    def require(self, dotted_name: str):
        """Looks up e.g. 'layout.field_gap', naming the missing entry when it is absent."""
        current_value = self.values
        for name_part in dotted_name.split("."):
            if not isinstance(current_value, dict) or name_part not in current_value:
                raise SettingsError(f"{self.path}: missing setting '{dotted_name}'")
            current_value = current_value[name_part]
        return current_value


SEARCH_CONFIG = ConfigFile(SEARCH_CONFIG_FILENAME)
MOTION_CONFIG = ConfigFile(MOTION_CONFIG_FILENAME)
IMAGES_CONFIG = ConfigFile(IMAGES_CONFIG_FILENAME)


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
    raise SettingsError(f"{SEARCH_CONFIG.path}: unknown key name '{key_name}'")


def key_binding(action_name: str) -> tuple[int, ...]:
    key_names = SEARCH_CONFIG.require(f"keys.{action_name}")
    if isinstance(key_names, str):
        key_names = [key_names]
    return tuple(code for key_name in key_names for code in parse_key_name(key_name))


def parse_color(color_name: str) -> int:
    if color_name not in NAMED_COLORS:
        raise SettingsError(f"{SEARCH_CONFIG.path}: unknown colour '{color_name}'")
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
ESCAPE_DELAY_MILLISECONDS = int(SEARCH_CONFIG.require("escape_delay_milliseconds"))
HELP_TEXT = str(SEARCH_CONFIG.require("help_text"))

# ---------------------------------------------------------------- filters and formatting
DURATION_STEP_SECONDS = float(SEARCH_CONFIG.require("filter_steps.duration_seconds"))
SIZE_STEP_MEGABYTES = float(SEARCH_CONFIG.require("filter_steps.size_megabytes"))
DATE_STEP_SECONDS = float(SEARCH_CONFIG.require("filter_steps.date_seconds"))
DATE_FORMAT = str(SEARCH_CONFIG.require("formatting.date_format"))
DURATION_DISPLAY_DECIMALS = int(SEARCH_CONFIG.require("formatting.duration_decimals"))
SIZE_DISPLAY_DECIMALS = int(SEARCH_CONFIG.require("formatting.size_decimals"))
NUMERIC_INPUT_CHARACTERS = str(SEARCH_CONFIG.require("formatting.numeric_input_characters"))
DATE_INPUT_CHARACTERS = str(SEARCH_CONFIG.require("formatting.date_input_characters"))
LABEL_TOPICS = str(SEARCH_CONFIG.require("labels.topics"))
LABEL_DURATION_MIN = str(SEARCH_CONFIG.require("labels.duration_min"))
LABEL_DURATION_MAX = str(SEARCH_CONFIG.require("labels.duration_max"))
LABEL_SIZE_MAX = str(SEARCH_CONFIG.require("labels.size_max"))
LABEL_DATE_FROM = str(SEARCH_CONFIG.require("labels.date_from"))
LABEL_DATE_TO = str(SEARCH_CONFIG.require("labels.date_to"))
DEFAULT_EXPORT_FILENAME = str(SEARCH_CONFIG.require("export.default_filename"))
EXPORT_PROMPT_LABEL = str(SEARCH_CONFIG.require("export.prompt_label"))

# ---------------------------------------------------------------- layout
MAX_VISIBLE_SUGGESTIONS = int(SEARCH_CONFIG.require("layout.max_visible_suggestions"))
FIELD_GAP = int(SEARCH_CONFIG.require("layout.field_gap"))
COLUMN_DATE_WIDTH = int(SEARCH_CONFIG.require("layout.column_date_width"))
COLUMN_DURATION_WIDTH = int(SEARCH_CONFIG.require("layout.column_duration_width"))
COLUMN_SIZE_WIDTH = int(SEARCH_CONFIG.require("layout.column_size_width"))
COLUMN_TOPIC_COUNT_WIDTH = int(SEARCH_CONFIG.require("layout.column_topic_count_width"))
MINIMUM_TERMINAL_WIDTH = int(SEARCH_CONFIG.require("layout.minimum_terminal_width"))
MINIMUM_TERMINAL_HEIGHT = int(SEARCH_CONFIG.require("layout.minimum_terminal_height"))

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
    pair_id: tuple(
        parse_color(color_name) for color_name in SEARCH_CONFIG.require(f"colors.{config_name}")
    )
    for pair_id, config_name in COLOR_PAIR_CONFIG_NAMES.items()
}

# ---------------------------------------------------------------- bag_motion.py
DEFAULT_ODOM_TOPIC = str(MOTION_CONFIG.require("default_odom_topic"))
RESAMPLE_HZ = float(MOTION_CONFIG.require("resample_hz"))
POSITION_SMOOTH_S = float(MOTION_CONFIG.require("position_smooth_s"))
RATE_SMOOTH_S = float(MOTION_CONFIG.require("rate_smooth_s"))
MAX_GAP_S = float(MOTION_CONFIG.require("max_gap_s"))
SORT_KEYS = dict(MOTION_CONFIG.require("sort_keys"))
BAG_LIST_COMMENT_PREFIX = str(MOTION_CONFIG.require("bag_list_comment_prefix"))
CSV_FLOAT_DECIMALS = int(MOTION_CONFIG.require("csv_float_decimals"))

# ---------------------------------------------------------------- bag_images.py
IMAGE_KEY_FORWARD = tuple(IMAGES_CONFIG.require("keys.forward"))
IMAGE_KEY_BACKWARD = tuple(IMAGES_CONFIG.require("keys.backward"))
IMAGE_KEY_LARGER_STEP = tuple(IMAGES_CONFIG.require("keys.larger_step"))
IMAGE_KEY_SMALLER_STEP = tuple(IMAGES_CONFIG.require("keys.smaller_step"))
IMAGE_KEY_FIRST = tuple(IMAGES_CONFIG.require("keys.first"))
IMAGE_KEY_LAST = tuple(IMAGES_CONFIG.require("keys.last"))
IMAGE_KEY_NEXT_TOPIC = tuple(IMAGES_CONFIG.require("keys.next_topic"))
IMAGE_KEY_QUIT = tuple(IMAGES_CONFIG.require("keys.quit"))
IMAGE_ESCAPE_DELAY_MILLISECONDS = int(IMAGES_CONFIG.require("escape_delay_milliseconds"))
IMAGE_HELP_TEXT = str(IMAGES_CONFIG.require("help_text"))
IMAGE_STEP_PRESETS_SECONDS = sorted(float(s) for s in IMAGES_CONFIG.require("step_presets_seconds"))
IMAGE_DEFAULT_STEP_SECONDS = float(IMAGES_CONFIG.require("default_step_seconds"))
IMAGE_MAX_WIDTH = int(IMAGES_CONFIG.require("max_image_width"))
IMAGE_PREFETCH_STEPS = int(IMAGES_CONFIG.require("prefetch_steps"))
IMAGE_RENDER_THREADS = int(IMAGES_CONFIG.require("render_threads"))
IMAGE_BUFFER_MAX_FRAMES = int(IMAGES_CONFIG.require("buffer_max_frames"))
IMAGE_LOADING_TEXT = str(IMAGES_CONFIG.require("loading_text"))
CHAFA_ARGUMENTS = [str(argument) for argument in IMAGES_CONFIG.require("chafa_arguments")]
if IMAGE_PREFETCH_STEPS < 0 or IMAGE_RENDER_THREADS < 1 or IMAGE_BUFFER_MAX_FRAMES < 1:
    raise SettingsError(
        f"{IMAGES_CONFIG.path}: prefetch_steps must be >= 0, "
        "render_threads and buffer_max_frames >= 1"
    )
if not IMAGE_STEP_PRESETS_SECONDS:
    raise SettingsError(f"{IMAGES_CONFIG.path}: step_presets_seconds is empty")
