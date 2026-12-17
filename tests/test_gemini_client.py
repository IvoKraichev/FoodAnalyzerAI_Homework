"""
Модулни тестове за синхронния и асинхронния Gemini клиент чрез httpx.MockTransport.
"""

import asyncio
import json
import httpx
import pytest

from app.config import AppConfig
from app.gemini_client import GeminiNutritionClient, GeminiServiceError
from app.image_utils import validate_and_prepare_image
from tests.conftest import SAMPLE_MODEL_JSON


def _build_gemini_envelope(inner_text: str) -> dict:
    return {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "thinking trace...", "thought": True},
                        {"text": inner_text},
                    ]
                }
            }
        ]
    }


def test_sync_gemini_client_success(test_settings: AppConfig, sample_png_bytes: bytes):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers.get("x-goog-api-key")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json=_build_gemini_envelope(SAMPLE_MODEL_JSON))

    client = GeminiNutritionClient(
        test_settings, sync_transport=httpx.MockTransport(handler)
    )
    prepared = validate_and_prepare_image(sample_png_bytes)
    result = client.analyze_image_sync(prepared, model_name="gemini-3.5-flash-lite")

    assert "models/gemini-3.5-flash-lite:generateContent" in captured["url"]
    assert captured["api_key"] == "TEST_KEY_FOR_UNIT_TESTS"
    assert captured["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert result.execution_mode == "sync"
    assert len(result.ingredients) == 2
    assert result.ingredients[0].name == "Пилешко филе на скара"


def test_async_gemini_client_success(test_settings: AppConfig, sample_png_bytes: bytes):
    async def async_handler(request: httpx.Request) -> httpx.Response:
        assert "models/gemini-3.8-flash:generateContent" in str(request.url)
        return httpx.Response(200, json=_build_gemini_envelope(SAMPLE_MODEL_JSON))

    client = GeminiNutritionClient(
        test_settings, async_transport=httpx.MockTransport(async_handler)
    )
    prepared = validate_and_prepare_image(sample_png_bytes)
    result = asyncio.run(
        client.analyze_image_async(prepared, model_name="gemini-3.8-flash")
    )
    assert result.execution_mode == "async"
    assert result.model_used == "gemini-3.8-flash"
    assert result.totals.estimated_grams == 260.0


def test_gemini_client_handles_rate_limit_429(
    test_settings: AppConfig, sample_png_bytes: bytes
):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

    client = GeminiNutritionClient(
        test_settings, sync_transport=httpx.MockTransport(handler)
    )
    prepared = validate_and_prepare_image(sample_png_bytes)
    with pytest.raises(GeminiServiceError) as exc_info:
        client.analyze_image_sync(prepared)
    assert exc_info.value.status_code == 429
    assert "Quota exceeded" in str(exc_info.value)


def test_missing_api_key_raises_error(sample_png_bytes: bytes):
    empty_cfg = AppConfig(gemini_api_key="   ", testing=True)
    client = GeminiNutritionClient(empty_cfg)
    prepared = validate_and_prepare_image(sample_png_bytes)
    with pytest.raises(GeminiServiceError) as exc_info:
        client.analyze_image_sync(prepared)
    assert exc_info.value.status_code == 500


def test_sync_client_caches_by_image_hash_and_model(
    test_settings: AppConfig,
    sample_png_bytes: bytes,
):
    captured_urls = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        return httpx.Response(
            200,
            json=_build_gemini_envelope(SAMPLE_MODEL_JSON),
        )

    client = GeminiNutritionClient(
        test_settings,
        sync_transport=httpx.MockTransport(handler),
    )
    prepared = validate_and_prepare_image(sample_png_bytes)

    first = client.analyze_image_sync(
        prepared,
        model_name="gemini-3.5-flash-lite",
    )
    repeated = client.analyze_image_sync(
        prepared,
        model_name="gemini-3.5-flash-lite",
    )
    other_model = client.analyze_image_sync(
        prepared,
        model_name="gemini-3.8-flash",
    )

    assert len(captured_urls) == 2
    assert "models/gemini-3.5-flash-lite:generateContent" in captured_urls[0]
    assert "models/gemini-3.8-flash:generateContent" in captured_urls[1]

    assert first.to_dict() == repeated.to_dict()
    assert other_model.model_used == "gemini-3.8-flash"
