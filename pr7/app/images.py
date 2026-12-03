import os
import io
from dataclasses import dataclass

from dotenv import load_dotenv
from PIL import Image, ImageOps

load_dotenv()

UPLOAD_MAX_BYTES = int(float(os.getenv("UPLOAD_MAX_MB", "10")) * 1024 * 1024)
IMAGE_MAX_SIDE = int(os.getenv("IMAGE_MAX_SIDE", "1600"))


class ImageError(Exception):
    pass


@dataclass
class PreparedImage:
    data: bytes
    mime: str
    original: dict
    sent: dict


def prepare(content: bytes) -> PreparedImage:
    if not content:
        raise ImageError("Порожній файл")

    if len(content) > UPLOAD_MAX_BYTES:
        raise ImageError(f"Файл завеликий (макс. {UPLOAD_MAX_BYTES / 1024 / 1024:.1f} МБ)")

    try:
        img = Image.open(io.BytesIO(content))
        img.load()
    except Exception as e:
        raise ImageError(f"Не вдалося відкрити зображення: {e}")

    original = {
        "width": img.width,
        "height": img.height,
        "bytes": len(content),
        "format": img.format,
    }

    if img.width * img.height > 40_000_000:
        raise ImageError("Зображення завелике (понад 40 мегапікселів)")

    img = ImageOps.exif_transpose(img)

    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")

    if max(img.width, img.height) > IMAGE_MAX_SIDE:
        img.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    data = out.getvalue()

    sent = {
        "width": img.width,
        "height": img.height,
        "bytes": len(data),
        "format": "JPEG",
    }

    return PreparedImage(data=data, mime="image/jpeg", original=original, sent=sent)