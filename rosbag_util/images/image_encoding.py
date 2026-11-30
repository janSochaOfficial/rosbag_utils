"""Turns sensor_msgs Image / CompressedImage messages into bytes chafa can read.

Compressed images (JPEG, PNG) are passed through. Raw images are converted with NumPy
and written as an 8-bit PNG, so no OpenCV or cv_bridge is needed.
"""

import struct
import zlib

import numpy as np

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_COLOR_TYPE_GRAY = 0
PNG_COLOR_TYPE_RGB = 2
PNG_BIT_DEPTH = 8
PNG_FILTER_NONE = 0
PNG_COMPRESSION_LEVEL = 1  # speed over size: the PNG only goes through a pipe
COMPRESSED_DEPTH_MARKER = "compresseddepth"
COMPRESSED_DEPTH_HEADER_BYTES = 12  # image_transport's ConfigHeader before the PNG
MAX_8_BIT = 255

# encoding: (bytes per pixel, NumPy dtype, channel order to keep for RGB, or None for gray)
RAW_ENCODINGS = {
    "rgb8": (3, np.uint8, (0, 1, 2)),
    "bgr8": (3, np.uint8, (2, 1, 0)),
    "8uc3": (3, np.uint8, (2, 1, 0)),
    "rgba8": (4, np.uint8, (0, 1, 2)),
    "bgra8": (4, np.uint8, (2, 1, 0)),
    "8uc4": (4, np.uint8, (2, 1, 0)),
    "mono8": (1, np.uint8, None),
    "8uc1": (1, np.uint8, None),
    "mono16": (2, np.uint16, None),
    "16uc1": (2, np.uint16, None),
    "32fc1": (4, np.float32, None),
}
YUV_LUMA_OFFSET = {"uyvy": 1, "yuv422": 1, "yuyv": 0, "yuv422_yuy2": 0}  # gray from luma only
YUV_BYTES_PER_PIXEL = 2


class UnsupportedImageError(ValueError):
    pass


def compressed_image_bytes(message) -> bytes:
    data = bytes(message.data)
    if COMPRESSED_DEPTH_MARKER in message.format.lower():
        return data[COMPRESSED_DEPTH_HEADER_BYTES:]
    return data


def raw_image_png(message, max_width: int) -> bytes:
    pixels = raw_image_pixels(message)
    subsample = max(1, -(-pixels.shape[1] // max_width))  # ceiling division
    return encode_png(np.ascontiguousarray(pixels[::subsample, ::subsample]))


def raw_image_pixels(message) -> np.ndarray:
    """(H, W) gray or (H, W, 3) RGB uint8 array."""
    encoding = message.encoding.lower()
    rows = np.frombuffer(message.data, dtype=np.uint8)[: message.height * message.step]
    rows = rows.reshape(message.height, message.step)

    if encoding in YUV_LUMA_OFFSET:
        row_bytes = rows[:, : message.width * YUV_BYTES_PER_PIXEL]
        return np.ascontiguousarray(row_bytes[:, YUV_LUMA_OFFSET[encoding] :: YUV_BYTES_PER_PIXEL])
    if encoding.startswith("bayer_"):
        encoding = "mono8" if encoding.endswith("8") else "mono16"  # undebayered, shown as gray
    if encoding not in RAW_ENCODINGS:
        raise UnsupportedImageError(f"unsupported encoding '{message.encoding}'")

    bytes_per_pixel, dtype, channel_order = RAW_ENCODINGS[encoding]
    row_bytes = np.ascontiguousarray(rows[:, : message.width * bytes_per_pixel])
    values = row_bytes.view(np.dtype(dtype).newbyteorder(">" if message.is_bigendian else "<"))
    channel_count = bytes_per_pixel // np.dtype(dtype).itemsize
    values = values.reshape(message.height, message.width, channel_count)

    if channel_order is not None:
        return values[:, :, list(channel_order)]
    gray = values[:, :, 0]
    return gray if dtype == np.uint8 else normalize_to_8_bit(gray)


def normalize_to_8_bit(values: np.ndarray) -> np.ndarray:
    """Stretches depth-like data; zeros and NaN (no reading) are left black."""
    values = values.astype(np.float32)
    valid = np.isfinite(values) & (values > 0)
    if not valid.any():
        return np.zeros(values.shape, dtype=np.uint8)
    low, high = values[valid].min(), values[valid].max()
    scaled = (values - low) / max(high - low, np.finfo(np.float32).eps) * MAX_8_BIT
    return np.where(valid, np.clip(scaled, 0, MAX_8_BIT), 0).astype(np.uint8)


def encode_png(pixels: np.ndarray) -> bytes:
    height, width = pixels.shape[:2]
    color_type = PNG_COLOR_TYPE_GRAY if pixels.ndim == 2 else PNG_COLOR_TYPE_RGB
    scanlines = pixels.reshape(height, -1)
    filter_bytes = np.full((height, 1), PNG_FILTER_NONE, dtype=np.uint8)
    image_data = zlib.compress(
        np.hstack((filter_bytes, scanlines)).tobytes(), PNG_COMPRESSION_LEVEL
    )
    header = struct.pack(">IIBBBBB", width, height, PNG_BIT_DEPTH, color_type, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + png_chunk(b"IHDR", header)
        + png_chunk(b"IDAT", image_data)
        + png_chunk(b"IEND", b"")
    )


def png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    checksum = zlib.crc32(chunk_type + payload)
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", checksum)
