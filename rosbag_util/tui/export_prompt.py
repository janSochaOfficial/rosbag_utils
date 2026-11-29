"""Filename prompt shown after the export key, and writing the filtered bag paths."""

import os

from rosbag_util.indexing.bag_record import BagRecord


def write_bag_paths(bags: list[BagRecord], output_path: str) -> str:
    """Writes one absolute bag path per line and returns the absolute output path."""
    absolute_output_path = os.path.abspath(os.path.expanduser(output_path))
    with open(absolute_output_path, "w", encoding="utf-8") as output_file:
        output_file.writelines(f"{os.path.abspath(bag.path)}\n" for bag in bags)
    return absolute_output_path


class ExportPrompt:
    def __init__(self, default_filename: str):
        self.filename = default_filename
        self.is_open = False
        self.should_replace_on_type = False

    def open(self) -> None:
        """Keeps the last used filename; the first typed character replaces it."""
        self.is_open = True
        self.should_replace_on_type = True

    def close(self) -> None:
        self.is_open = False

    def type_character(self, character: str) -> None:
        if self.should_replace_on_type:
            self.filename = ""
            self.should_replace_on_type = False
        self.filename += character

    def backspace(self) -> None:
        self.should_replace_on_type = False
        self.filename = self.filename[:-1]

    def export(self, bags: list[BagRecord]) -> str:
        """Writes the file and returns a status message for the user."""
        self.close()
        if not self.filename.strip():
            return "Export cancelled: empty filename"
        try:
            written_path = write_bag_paths(bags, self.filename.strip())
        except OSError as error:
            return f"Export failed: {error}"
        return f"Wrote {len(bags)} bag paths to {written_path}"
