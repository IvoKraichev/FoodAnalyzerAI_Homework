"""
Уеб маршрути (Routes / Controllers) за синхронен и асинхронен хранителен анализ.
"""

from __future__ import annotations
from flask import Blueprint, current_app, jsonify, render_template, request

from .config import AppConfig
from .gemini_client import GeminiNutritionClient, GeminiServiceError
from .image_utils import ImageValidationError, validate_and_prepare_image

import asyncio
from time import perf_counter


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


@web_bp.post("/api/compare-models")
async def compare_models():
    """
    Анализира едно изображение паралелно с два Gemini модела.
    Връща резултата и времето за всеки модел, общото време и средните kcal.
    """
    config = _get_config()

    # Клиентът може да зададе модели чрез multipart полетата model_a и model_b.
    # Ако не са зададени, използваме два актуални модела от конфигурацията.
    model_a = request.form.get("model_a", "gemini-3.5-flash-lite").strip()
    model_b = request.form.get("model_b", "gemini-3.8-flash").strip()

    if not model_a or not model_b:
        return jsonify({"error": "Трябва да бъдат зададени два модела."}), 400

    if model_a == model_b:
        return jsonify({"error": "Изберете два различни модела за сравнение."}), 400

    invalid_models = [
        model for model in (model_a, model_b)
        if model not in config.available_models
    ]
    if invalid_models:
        return jsonify({
            "error": "Един или повече модели не са разрешени.",
            "invalid_models": invalid_models,
            "available_models": list(config.available_models),
        }), 400

    try:
        # Изображението се прочита и подготвя веднъж, после се подава към двата модела.
        prepared_img = _extract_uploaded_image()
        gemini_client = _get_gemini_client()

        async def analyze_one(model_name: str) -> dict:
            started_at = perf_counter()

            try:
                result = await gemini_client.analyze_image_async(
                    prepared_img,
                    model_name=model_name,
                )
                return {
                    "model": model_name,
                    "duration_seconds": round(perf_counter() - started_at, 3),
                    "nutrition": result.to_dict(),
                    "error": None,
                }
            except GeminiServiceError as exc:
                # Записваме грешката за конкретния модел, за да може asyncio.gather да изчака и другия анализ.
                return {
                    "model": model_name,
                    "duration_seconds": round(perf_counter() - started_at, 3),
                    "nutrition": None,
                    "error": str(exc),
                }

        started_at = perf_counter()

        # Двете корутини се стартират заедно и се изчакват като група
        model_results = await asyncio.gather(
            analyze_one(model_a),
            analyze_one(model_b),
        )

        total_duration = round(perf_counter() - started_at, 3)

        successful_results = [
            item for item in model_results if item["nutrition"] is not None
        ]

        # Средна стойност има само когато и двата модела са върнали резултат
        average_kcal = None
        if len(successful_results) == 2:
            kcal_values = [
                item["nutrition"]["totals"]["estimated_kcal"]
                for item in successful_results
            ]
            average_kcal = round(sum(kcal_values) / 2, 1)

        all_succeeded = len(successful_results) == 2
        response_data = {
            "status": "ok" if all_succeeded else "partial",
            "duration_seconds": total_duration,
            "results": model_results,
            "average_total_estimated_kcal": average_kcal,
        }

        # При частичен резултат отговорът пак съдържа резултата на работилия модел и грешката от другия
        return jsonify(response_data), 200 if all_succeeded else 502

    except ImageValidationError as exc:
        return jsonify({"error": str(exc)}), 400