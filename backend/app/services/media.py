"""Read photos and videos by their content, so the filename extension does not have to be right."""
from dataclasses import dataclass
from pathlib import Path
import math

MAX_PIXELS = 120_000_000
MAX_SIDE = 1920          # previews and annotated frames; analysis always uses the full-size frame
MEDIA_TYPES = {
    ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".bmp": "image/bmp", ".tif": "image/tiff",
    ".heic": "image/heic", ".avif": "image/avif", ".gif": "image/gif", ".jp2": "image/jp2",
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".3gp": "video/3gpp", ".avi": "video/x-msvideo",
    ".webm": "video/webm", ".mkv": "video/x-matroska", ".wmv": "video/x-ms-wmv", ".flv": "video/x-flv",
    ".mpg": "video/mpeg", ".ts": "video/mp2t", ".ogv": "video/ogg",
}


def is_image(extension: str) -> bool:
    return MEDIA_TYPES.get(extension, "").startswith("image/")


def identify(path: Path) -> str | None:
    """Canonical extension from the file signature.

    Only real media containers are accepted. Playlists and manifests are refused on purpose: FFmpeg would follow
    the addresses inside them.
    """
    with Path(path).open("rb") as f:
        head = f.read(400)
    if head[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return ".avi"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return ".tif"
    if head[:12] == b"\x00\x00\x00\x0cjP  \r\n\x87\n":
        return ".jp2"
    if head[:2] == b"BM" and head[6:10] == b"\x00\x00\x00\x00":
        return ".bmp"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"avif", b"avis"):
            return ".avif"
        if brand in (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1"):
            return ".heic"
        return ".mov" if brand == b"qt  " else ".3gp" if brand[:2] == b"3g" else ".mp4"
    if head[4:8] in (b"moov", b"mdat", b"wide", b"free", b"skip"):
        return ".mov"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm" if b"webm" in head[:64] else ".mkv"
    if head[:8] == b"\x30\x26\xb2\x75\x8e\x66\xcf\x11":
        return ".wmv"
    if head[:3] == b"FLV":
        return ".flv"
    if head[:4] in (b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3"):
        return ".mpg"
    if (head[:1] == b"G" and head[188:189] == b"G" and head[376:377] == b"G") or \
            (head[4:5] == b"G" and head[196:197] == b"G" and head[388:389] == b"G"):
        return ".ts"
    if head[:4] == b"OggS":
        return ".ogv"
    return None


def load_image(path: Path):
    """Any supported photo as a BGR array, turned upright using its EXIF orientation."""
    import numpy as np
    from PIL import Image, ImageOps
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except ImportError:
        pass                                            # HEIC photos then fail with a clear message below
    try:
        with Image.open(path) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("Photo is too large. The limit is 120 megapixels.")
            image = ImageOps.exif_transpose(image)
            if image.mode in ("I;16", "I;16B", "I", "F"):   # 16-bit and float greyscale
                data = np.asarray(image, dtype=np.float32)
                span = float(data.max() - data.min()) or 1.0
                image = Image.fromarray(((data - data.min()) / span * 255).astype(np.uint8))
            if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
                image = image.convert("RGBA")
                base = Image.new("RGBA", image.size, "white")
                image = Image.alpha_composite(base, image)
            return np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
    except ValueError:
        raise
    except Exception as exc:                            # Pillow raises many types for damaged files
        raise ValueError("Photo could not be read.") from exc


@dataclass
class VideoInfo:
    fps: float
    frame_count: int
    width: int
    height: int
    first: object


def probe_video(path: Path) -> VideoInfo:
    import cv2
    cap = cv2.VideoCapture(str(path))
    try:
        ok, frame = cap.read()
        if not ok or frame is None:
            raise ValueError("Video cannot be decoded.")
        fps, count = cap.get(cv2.CAP_PROP_FPS), cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not math.isfinite(fps) or not 0 < fps <= 240 or not math.isfinite(count) or count < 1:
            # Browser and phone recordings often leave these headers empty, so measure them.
            count, last = 1, 0.0
            while cap.grab():
                count += 1
                last = max(last, cap.get(cv2.CAP_PROP_POS_MSEC) / 1000)
            fps = (count - 1) / last if last > 0 else 25.0
        height, width = frame.shape[:2]
        return VideoInfo(float(fps), int(count), width, height, frame)
    finally:
        cap.release()


def sample_video(path: Path, info_fps: float, frame_count: int, interval: float):
    """Yield (frame number, seconds, frame) about every `interval` seconds.

    Frames between samples are never converted to images. When samples are far apart it jumps straight to them.
    Container timestamps are used when they make sense, because phone videos have a variable frame rate.
    """
    import cv2
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        cap.release()
        raise ValueError("Video could not be opened.")
    step = max(1, round(interval * info_fps))
    try:
        if step >= 90 and frame_count > step:
            produced, last = 0, -1
            for target in range(0, frame_count, step):
                if target:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, target)
                ok, frame = cap.read()
                position = int(cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1
                if not ok or position <= last:
                    break
                last, produced = position, produced + 1
                yield position, position / info_fps, frame
            if produced >= max(1, frame_count // step):
                return
            skip_until = (last + step) / info_fps       # this file cannot seek reliably: finish by reading it in order
            cap.release()
            cap = cv2.VideoCapture(str(path))
        else:
            skip_until = 0.0
        index, previous = 0, -1.0
        while cap.grab():
            stamp = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            seconds = stamp if math.isfinite(stamp) and stamp > previous and (index == 0 or stamp > 0) else index / info_fps
            previous = max(previous, seconds)
            if seconds + 1e-6 >= skip_until:
                ok, frame = cap.retrieve()
                if ok and frame is not None:
                    yield index, seconds, frame
                    skip_until = seconds + interval
            index += 1
    finally:
        cap.release()


def read_network(path: Path):
    """Load an ONNX file from memory. OpenCV cannot open it by name when a Windows folder has non-English letters."""
    import cv2
    import numpy as np
    return cv2.dnn.readNetFromONNX(np.fromfile(path, dtype=np.uint8))


def shrink(frame, side=MAX_SIDE):
    import cv2
    scale = side / max(frame.shape[:2])
    return frame if scale >= 1 else cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def write_jpeg(frame, path: Path):
    import cv2
    ok, data = cv2.imencode(".jpg", shrink(frame), [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise ValueError("Preview could not be encoded.")
    path.write_bytes(data.tobytes())
