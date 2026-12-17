"""
Интеграционни уеб тестове за Flask маршрутите (/ , /api/health, /api/analyze, /api/analyze-async).
"""

import io
import httpx

from app import create_app
from app.config import AppConfig
from app.gemini_client import GeminiNutritionClient
from tests.conftest import SAMPLE_MODEL_JSON


def _make_mocked_app(status_code: int = 200):
    settings = AppConfig(gemini_api_key="MOCK_KEY", testing=True)
    envelope = {"candidates": [{"content": {"parts": [{"text": SAMPLE_MODEL_JSON}]}}]}

    def sync_handler(_req: httpx.Request) -> httpx.Response:
        if status_code != 200:
            return httpx.Response(status_code, json={"error": {"message": "Upstream error"}})
        return httpx.Response(200, json=envelope)

    async def async_handler(_req: httpx.Request) -> httpx.Response:
        if status_code != 200:
            return httpx.Response(status_code, json={"error": {"message": "Async upstream error"}})
        return httpx.Response(200, json=envelope)

    gemini_client = GeminiNutritionClient(
        settings,
        sync_transport=httpx.MockTransport(sync_handler),
        async_transport=httpx.MockTransport(async_handler),
    )
    return create_app(settings=settings, gemini_client=gemini_client)


def test_index_page_includes_bootstrap_jquery_and_json_panel(client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "bootstrap@5.3" in html
    assert "jquery-3.7" in html
    assert 'id="jsonOutput"' in html
    assert "Георги Пашев" in html
    assert "http://gpashev.com" in html


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert data["api_key_configured"] is True
    assert "gemini-3.5-flash-lite" in data["available_models"]


def test_post_analyze_sync_returns_expected_json(sample_png_bytes: bytes):
    app = _make_mocked_app(200)
    with app.test_client() as c:
        resp = c.post(
            "/api/analyze",
            data={
                "image": (io.BytesIO(sample_png_bytes), "meal.png"),
                "model": "gemini-3.5-flash-lite",
            },
            content_type="multipart/form-data",
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["execution_mode"] == "sync"
        assert len(body["ingredients"]) == 2
        first = body["ingredients"][0]
        assert set(first.keys()) == {
            "name",
            "estimated_grams",
            "proteins_g",
            "fats_g",
            "carbs_g",
            "allergens",
        }


def test_post_analyze_async_returns_expected_json(sample_jpeg_bytes: bytes):
    app = _make_mocked_app(200)
    with app.test_client() as c:
        resp = c.post(
            "/api/analyze-async",
            data={
                "image": (io.BytesIO(sample_jpeg_bytes), "meal.jpg"),
                "model": "gemini-4-hydrogen",
            },
            content_type="multipart/form-data",
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["execution_mode"] == "async"
        assert body["model_used"] == "gemini-4-hydrogen"
        assert body["totals"]["estimated_grams"] == 260.0


def test_post_analyze_without_image_returns_400(client):
    resp = client.post("/api/analyze", data={}, content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_post_analyze_upstream_failure_returns_502(sample_png_bytes: bytes):
    app = _make_mocked_app(500)
    with app.test_client() as c:
        resp = c.post(
            "/api/analyze",
            data={"image": (io.BytesIO(sample_png_bytes), "meal.png")},
            content_type="multipart/form-data",
        )
        assert resp.status_code == 502
        assert "Upstream error" in resp.get_json()["error"]
