"""
Уеб маршрути (Routes / Controllers) за синхронен и асинхронен хранителен анализ.
"""

from __future__ import annotations
from flask import Blueprint, current_app, jsonify, render_template, request

from .config import AppConfig
from .gemini_client import GeminiNutritionClient, GeminiServiceError
from .image_utils import ImageValidationError, validate_and_prepare_image


web_bp = Blueprint("web", __name__)


def _get_config() -> AppConfig:
    return current_app.config["APP_SETTINGS"]


def _get_gemini_client() -> GeminiNutritionClient:
    return current_app.config["GEMINI_CLIENT"]


def _extract_uploaded_image():
    config = _get_config()
    if "image" not in request.files:
        raise ImageValidationError("Моля, прикачете файл с изображение в полето 'image'.")
    uploaded = request.files["image"]
    if not uploaded or not (uploaded.filename or "").strip():
        raise ImageValidationError("Не е избран файл с изображение.")
    raw_bytes = uploaded.read()
    return validate_and_prepare_image(
        raw_bytes,
        allowed_mime_types=config.allowed_mime_types,
        max_bytes=config.max_upload_bytes,
    )


@web_bp.get("/")
def index():
    """Начална страница с Bootstrap 5 + jQuery уеб интерфейс."""
    config = _get_config()
    return render_template(
        "index.html",
        available_models=config.available_models,
        default_model=config.default_model,
    )


@web_bp.get("/api/health")
def health():
    """Служебен ендпойнт за проверка на статуса и наличните модели."""
    config = _get_config()
    return jsonify(
        {
            "status": "ok",
            "service": "FoodAnalyzerAI",
            "default_model": config.default_model,
            "available_models": list(config.available_models),
            "api_key_configured": bool(config.gemini_api_key),
        }
    )


@web_bp.post("/api/analyze")
def analyze_sync():
    """Синхронен REST ендпойнт за анализ на снимка с хранителни продукти."""
    try:
        prepared_img = _extract_uploaded_image()
        requested_model = request.form.get("model")
        result = _get_gemini_client().analyze_image_sync(
            prepared_img, model_name=requested_model
        )
        return jsonify(result.to_dict()), 200
    except ImageValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except GeminiServiceError as exc:
        return jsonify({"error": str(exc)}), exc.status_code


@web_bp.post("/api/analyze-async")
async def analyze_async():
    """Асинхронен REST ендпойнт (async/await) за анализ на снимка с хранителни продукти."""
    try:
        prepared_img = _extract_uploaded_image()
        requested_model = request.form.get("model")
        result = await _get_gemini_client().analyze_image_async(
            prepared_img, model_name=requested_model
        )
        return jsonify(result.to_dict()), 200
    except ImageValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except GeminiServiceError as exc:
        return jsonify({"error": str(exc)}), exc.status_code
