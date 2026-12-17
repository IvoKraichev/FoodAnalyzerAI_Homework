"""
Общи фикстури (pytest fixtures) за тестване на FoodAnalyzerAI без външна мрежова зависимост.
"""

from __future__ import annotations
import io
import json
import pytest
from PIL import Image, ImageDraw

from app import create_app
from app.config import AppConfig


def make_test_image_bytes(fmt: str = "PNG", size=(320, 240)) -> bytes:
    """Създава валидно тестово изображение в паметта."""
    img = Image.new("RGB", size, color=(245, 242, 235))
    draw = ImageDraw.Draw(img)
    draw.ellipse((40, 30, 280, 210), fill=(255, 255, 255), outline=(200, 200, 200), width=3)
    draw.ellipse((80, 70, 150, 140), fill=(220, 60, 50))   # домат
    draw.rectangle((160, 80, 240, 150), fill=(210, 165, 110))  # филе
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


SAMPLE_MODEL_JSON = json.dumps(
    {
        "dish_name": "Пилешко филе със свежи зеленчуци",
        "ingredients": [
            {
                "name": "Пилешко филе на скара",
                "estimated_grams": 160.0,
                "proteins_g": 49.6,
                "fats_g": 5.8,
                "carbs_g": 0.0,
            },
            {
                "name": "Домати",
                "estimated_grams": 100.0,
                "proteins_g": 0.9,
                "fats_g": 0.2,
                "carbs_g": 3.9,
            },
        ],
        "notes": "Тестова порция върху стандартна чиния.",
    },
    ensure_ascii=False,
)


@pytest.fixture
def sample_png_bytes() -> bytes:
    return make_test_image_bytes("PNG")


@pytest.fixture
def sample_jpeg_bytes() -> bytes:
    return make_test_image_bytes("JPEG")


@pytest.fixture
def test_settings() -> AppConfig:
    return AppConfig(
        gemini_api_key="TEST_KEY_FOR_UNIT_TESTS",
        default_model="gemini-3.5-flash-lite",
        testing=True,
    )


@pytest.fixture
def app_instance(test_settings: AppConfig):
    return create_app(settings=test_settings)


@pytest.fixture
def client(app_instance):
    return app_instance.test_client()
