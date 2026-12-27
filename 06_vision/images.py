"""Checks a chosen image and prepares it for the vision model.

Images are kept in memory only, for a short time, and never written to disk here.
"""
import io
import threading
import time
import uuid
from fractions import Fraction

import av
import numpy as np

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000  # a tiny file can unpack to an enormous picture
LONGEST_SIDE = 1280      # enough to read normal text, small enough to be fast
KEEP_SECONDS = 30 * 60
KEEP_COUNT = 10

store: dict[str, tuple[float, bytes]] = {}
lock = threading.Lock()


class ImageProblem(ValueError):
    """A problem with a message that can be shown to the user."""


def dimensions(data: bytes) -> tuple[str, int, int]:
    """Read type and size from the first bytes. The file name could be wrong."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return "png_pipe", int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data) and data[i] == 0xFF:
            marker = data[i + 1]
            if marker == 0xFF:  # padding
                i += 1
                continue
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = (int.from_bytes(data[i + n:i + n + 2], "big") for n in (5, 7))
                return "jpeg_pipe", width, height
            i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
        raise ImageProblem("This JPG file is damaged.")
    raise ImageProblem("Please choose a PNG or JPG image.")


def prepare(data: bytes) -> bytes:
    """Check the image, turn it upright, shrink it and return a plain JPG.

    Making a new file also drops hidden details such as the GPS position.
    """
    if not data:
        raise ImageProblem("The image is empty.")
    if len(data) > MAX_BYTES:
        raise ImageProblem("The image is larger than 10 MB.")
    kind, width, height = dimensions(data)
    if (b"IEND" if kind == "png_pipe" else b"\xff\xd9") not in data[-65536:]:
        raise ImageProblem("The image file is incomplete.")
    if width < 10 or height < 10:
        raise ImageProblem("The image is too small.")
    if width * height > MAX_PIXELS:
        raise ImageProblem("The image has too many pixels. The limit is 50 megapixels.")
    try:
        with av.open(io.BytesIO(data), format=kind) as file:
            frame = next(file.decode(video=0))
        turn = frame.rotation  # phones store photos sideways plus a note to turn them
        scale = min(1, LONGEST_SIDE / max(frame.width, frame.height))
        small = frame.reformat(width=max(1, round(frame.width * scale)),
                               height=max(1, round(frame.height * scale)),
                               format="rgba", interpolation="AREA" if scale < 1 else "BICUBIC")
        pixels = small.to_ndarray().astype(np.float32)
        solid = pixels[..., 3:] / 255
        picture = (pixels[..., :3] * solid + 255 * (1 - solid)).round().astype(np.uint8)
        picture = np.ascontiguousarray(np.rot90(picture, round(turn / 90) % 4))
        return encode(picture)
    except (av.error.FFmpegError, StopIteration, ValueError) as problem:
        raise ImageProblem("This image is damaged and cannot be opened.") from problem


def encode(picture: np.ndarray) -> bytes:
    codec = av.CodecContext.create("mjpeg", "w")
    codec.height, codec.width = picture.shape[:2]
    codec.pix_fmt = "yuvj444p"  # full colour detail keeps small coloured text sharp
    codec.time_base = Fraction(1, 1)
    codec.options = {"qmin": "2", "qmax": "3"}
    frame = av.VideoFrame.from_ndarray(picture, format="rgb24").reformat(format="yuvj444p")
    return b"".join(bytes(p) for p in codec.encode(frame) + codec.encode(None))


def tidy() -> None:
    """Forget old images. Call this while holding the lock."""
    now = time.monotonic()
    for key in [k for k, (made, _) in store.items() if now - made > KEEP_SECONDS]:
        del store[key]
    while len(store) > KEEP_COUNT:
        del store[next(iter(store))]


def add(data: bytes) -> str:
    ready = prepare(data)
    key = uuid.uuid4().hex
    with lock:
        store[key] = (time.monotonic(), ready)
        tidy()
    return key


def get(key: str) -> bytes | None:
    with lock:
        tidy()
        return store[key][1] if key in store else None


def remove(key: str) -> None:
    with lock:
        store.pop(key, None)
