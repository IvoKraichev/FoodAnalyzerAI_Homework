"""Тестове на валидацията и подготовката на изображения."""

import base64
import pytest
from app.image_utils import ImageValidationError, validate_and_prepare_image
from tests.conftest import make_test_image_bytes

import hashlib


def test_valid_png_and_jpeg_images(sample_png_bytes, sample_jpeg_bytes):
    prep_png = validate_and_prepare_image(sample_png_bytes)
    assert prep_png.mime_type == "image/png"
    assert prep_png.width == 320
    assert prep_png.height == 240
    assert base64.b64decode(prep_png.base64_data) == sample_png_bytes

    prep_jpg = validate_and_prepare_image(sample_jpeg_bytes)
    assert prep_jpg.mime_type == "image/jpeg"


def test_empty_bytes_raises_validation_error():
    with pytest.raises(ImageValidationError, match="празен"):
        validate_and_prepare_image(b"")


def test_oversized_file_raises_validation_error(sample_png_bytes):
    with pytest.raises(ImageValidationError, match="надвишава"):
        validate_and_prepare_image(sample_png_bytes, max_bytes=100)


def test_corrupted_bytes_raises_validation_error():
    with pytest.raises(ImageValidationError, match="не е валидно"):
        validate_and_prepare_image(b"not-an-image-at-all-123456")


def test_unsupported_format_gif_rejected():
    gif_bytes = make_test_image_bytes("GIF")
    with pytest.raises(ImageValidationError, match="Неподдържан"):
        validate_and_prepare_image(gif_bytes)


def test_large_image_is_automatically_downscaled():
    huge_png = make_test_image_bytes("PNG", size=(2400, 1800))
    prep = validate_and_prepare_image(huge_png, max_dimension=1000)
    assert prep.width <= 1000
    assert prep.height <= 1000


def test_prepared_image_sha256_matches_uploaded_bytes(sample_png_bytes):
    prepared = validate_and_prepare_image(sample_png_bytes)

    assert prepared.sha256 == hashlib.sha256(sample_png_bytes).hexdigest()
