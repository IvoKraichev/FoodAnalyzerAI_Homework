"""
Помощен модул за валидация, нормализация и Base64 кодиране на изображения.
"""

from __future__ import annotations
import base64
import io
from dataclasses import dataclass
from typing import Tuple
from PIL import Image, UnidentifiedImageError

import hashlib


class ImageValidationError(ValueError):
    """Грешка при невалидно, празно или твърде голямо изображение."""


_PILLOW_FORMAT_TO_MIME = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}


@dataclass(frozen=True)
class PreparedImage:
    """Проверено и подготвено изображение за изпращане към мултимодалния ИИ модел."""

    mime_type: str
    base64_data: str
    width: int
    height: int
    size_bytes: int
    sha256: str


def validate_and_prepare_image(
    raw_bytes: bytes,
    allowed_mime_types: Tuple[str, ...] = ("image/jpeg", "image/png", "image/webp"),
    max_bytes: int = 10 * 1024 * 1024,
    max_dimension: int = 1600,
) -> PreparedImage:
    """
    Проверява байтовете на каченото изображение чрез Pillow, оптимизира при нужда
    прекалено големи резолюции и връща Base64 кодирани данни и реален MIME тип.
    """
    if not raw_bytes:
        raise ImageValidationError("Не е подадено изображение или файлът е празен.")

    if len(raw_bytes) > max_bytes:
        max_mb = max_bytes / (1024 * 1024)
        raise ImageValidationError(
            f"Файлът надвишава максимално допустимия размер от {max_mb:.1f} MB."
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            mime_type = _PILLOW_FORMAT_TO_MIME.get(img_format)
            if not mime_type or mime_type not in allowed_mime_types:
                raise ImageValidationError(
                    "Неподдържан графичен формат. Разрешени са JPEG, PNG и WEBP."
                )

            img.load()
            width, height = img.size
            if width < 8 or height < 8:
                raise ImageValidationError(
                    "Изображението е с твърде малки размери за визуален анализ."
                )

            if max(width, height) > max_dimension:
                working = img.copy()
                working.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                save_format = img_format if img_format in ("JPEG", "PNG", "WEBP") else "PNG"
                if save_format == "JPEG" and working.mode not in ("RGB", "L"):
                    working = working.convert("RGB")
                working.save(buf, format=save_format, quality=88)
                final_bytes = buf.getvalue()
                width, height = working.size
            else:
                final_bytes = raw_bytes

    except ImageValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ImageValidationError(
            "Файлът не е валидно или неповредено изображение."
        ) from exc

    encoded = base64.b64encode(final_bytes).decode("ascii")
    return PreparedImage(
        mime_type=mime_type,
        base64_data=encoded,
        width=width,
        height=height,
        size_bytes=len(final_bytes),
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
    )
