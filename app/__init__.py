"""
Фабрика за инициализация на Flask приложението FoodAnalyzerAI.
"""

from __future__ import annotations
from typing import Optional
from flask import Flask, jsonify

from .config import AppConfig
from .gemini_client import GeminiNutritionClient
from .routes import web_bp


def create_app(
    settings: Optional[AppConfig] = None,
    gemini_client: Optional[GeminiNutritionClient] = None,
) -> Flask:
    """Създава и конфигурира Flask инстанцията (Application Factory Pattern)."""
    app_settings = settings or AppConfig()
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config["SECRET_KEY"] = app_settings.secret_key
    app.config["TESTING"] = app_settings.testing
    app.config["MAX_CONTENT_LENGTH"] = app_settings.max_upload_bytes + (512 * 1024)
    app.config["APP_SETTINGS"] = app_settings
    app.config["GEMINI_CLIENT"] = gemini_client or GeminiNutritionClient(app_settings)

    @app.errorhandler(413)
    def request_entity_too_large(_err):
        return (
            jsonify(
                {
                    "error": "Каченият файл надвишава максимално разрешения размер от 10 MB."
                }
            ),
            413,
        )

    app.register_blueprint(web_bp)
    return app
