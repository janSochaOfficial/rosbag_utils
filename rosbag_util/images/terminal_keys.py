"""Raw-mode terminal input, decoded into the key names used in config/bag_images.yaml."""

import contextlib
import os
import select
import sys
import termios
import tty

from rosbag_util.settings import CTRL_LETTER_OFFSET, PRINTABLE_ASCII_FIRST, PRINTABLE_ASCII_LAST

ESCAPE = "\x1b"
CSI_PREFIX = "\x1b["
CSI_FINAL_FIRST = "@"  # a CSI sequence ends at the first character in @..~
CSI_FINAL_LAST = "~"
READ_CHUNK_BYTES = 1024
ALPHABET_LENGTH = 26

ESCAPE_SEQUENCES = {
    "\x1b[A": "up",
    "\x1b[B": "down",
    "\x1b[C": "right",
    "\x1b[D": "left",
    "\x1bOA": "up",
    "\x1bOB": "down",
    "\x1bOC": "right",
    "\x1bOD": "left",
    "\x1b[H": "home",
    "\x1bOH": "home",
    "\x1b[1~": "home",
    "\x1b[7~": "home",
    "\x1b[F": "end",
    "\x1bOF": "end",
    "\x1b[4~": "end",
    "\x1b[8~": "end",
    "\x1b[5~": "pageup",
    "\x1b[6~": "pagedown",
    "\x1b[3~": "delete",
}
SINGLE_CHARACTER_NAMES = {
    "\t": "tab",
    "\r": "enter",
    "\n": "enter",
    "\x7f": "backspace",
    "\x08": "backspace",
    " ": "space",
    ESCAPE: "esc",
}
KNOWN_KEY_NAMES = (
    set(ESCAPE_SEQUENCES.values())
    | set(SINGLE_CHARACTER_NAMES.values())
    | {f"ctrl+{chr(ord('a') + index)}" for index in range(ALPHABET_LENGTH)}
)


def is_valid_key_name(key_name: str) -> bool:
    return key_name.lower() in KNOWN_KEY_NAMES or len(key_name) == 1


def decode_keys(text: str) -> list[str]:
    """Splits a burst of input (several keys when one is held down) into key names."""
    key_names = []
    position = 0
    while position < len(text):
        sequence = next((seq for seq in ESCAPE_SEQUENCES if text.startswith(seq, position)), None)
        if sequence:
            key_names.append(ESCAPE_SEQUENCES[sequence])
            position += len(sequence)
        elif text.startswith(CSI_PREFIX, position):
            position = skip_unknown_csi(text, position)
        else:
            key_names.append(character_name(text[position]))
            position += 1
    return [name for name in key_names if name]


def skip_unknown_csi(text: str, position: int) -> int:
    position += len(CSI_PREFIX)
    while position < len(text) and not (CSI_FINAL_FIRST <= text[position] <= CSI_FINAL_LAST):
        position += 1
    return position + 1


def character_name(character: str) -> str:
    if character in SINGLE_CHARACTER_NAMES:
        return SINGLE_CHARACTER_NAMES[character]
    code = ord(character)
    if 1 <= code <= ALPHABET_LENGTH:
        return f"ctrl+{chr(code + CTRL_LETTER_OFFSET)}"
    if PRINTABLE_ASCII_FIRST <= code <= PRINTABLE_ASCII_LAST or code > PRINTABLE_ASCII_LAST:
        return character
    return ""


@contextlib.contextmanager
def raw_terminal():
    file_descriptor = sys.stdin.fileno()
    saved_attributes = termios.tcgetattr(file_descriptor)
    try:
        tty.setcbreak(file_descriptor)
        yield KeyReader(file_descriptor)
    finally:
        termios.tcsetattr(file_descriptor, termios.TCSADRAIN, saved_attributes)


class KeyReader:
    def __init__(self, file_descriptor: int):
        self.file_descriptor = file_descriptor

    def wait_for_keys(self, timeout_seconds: float, escape_delay_seconds: float) -> list[str]:
        """Key names typed so far, or [] after the timeout."""
        if not self.input_ready(timeout_seconds):
            return []
        text = self.read_available()
        # a lone Esc may be the start of an arrow-key sequence that hasn't fully arrived
        if text.endswith(ESCAPE) and self.input_ready(escape_delay_seconds):
            text += self.read_available()
        while self.input_ready(0):  # swallow auto-repeat that piled up while rendering
            text += self.read_available()
        return decode_keys(text)

    def input_ready(self, timeout_seconds: float) -> bool:
        readable, _, _ = select.select([self.file_descriptor], [], [], timeout_seconds)
        return bool(readable)

    def read_available(self) -> str:
        return os.read(self.file_descriptor, READ_CHUNK_BYTES).decode("utf-8", errors="replace")
