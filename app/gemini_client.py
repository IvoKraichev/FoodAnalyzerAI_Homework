"""
Синхронен и асинхронен клиент за Google Gemini Vision API.
ИД „Интеграция на ИИ в апликации“ — ФМИ, ПУ „Паисий Хилендарски“
"""

from __future__ import annotations
from typing import Any, Dict, Optional
import httpx

from .config import AppConfig
from .image_utils import PreparedImage
from .prompts import SYSTEM_INSTRUCTION, USER_PROMPT_TEMPLATE, get_response_json_schema
from .schemas import NutritionAnalysisResult, SchemaValidationError, parse_nutrition_response

from collections import OrderedDict
from copy import deepcopy
from threading import Lock
from time import monotonic


class GeminiServiceError(RuntimeError):
    """Грешка при комуникация с облачния Gemini ИИ модел."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class GeminiNutritionClient:
    """
    Клиентски адаптер към Google Gemini за мултимодален хранителен анализ.
    Поддържа както синхронни (httpx.Client), така и асинхронни (httpx.AsyncClient) заявки.
    """

    def __init__(
        self,
        config: AppConfig,
        sync_transport: Optional[httpx.BaseTransport] = None,
        async_transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.config = config
        self._sync_transport = sync_transport
        self._async_transport = async_transport
        self._analysis_cache: OrderedDict[
            tuple[str, str],
            tuple[float, NutritionAnalysisResult],
        ] = OrderedDict()
        self._cache_lock = Lock()
        self._cache_ttl_seconds = 15 * 60
        self._cache_max_entries = 128

    def build_endpoint_url(self, model_name: str) -> str:
        """Конструира REST URL адреса за generateContent спрямо избрания модел."""
        base = self.config.api_base_url.rstrip("/")
        return f"{base}/models/{model_name}:generateContent"

    def build_request_payload(self, image: PreparedImage) -> Dict[str, Any]:
        """Създава мултимодалното JSON тяло със системна инструкция и JSON схема."""
        return {
            "systemInstruction": {
                "parts": [{"text": SYSTEM_INSTRUCTION}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": USER_PROMPT_TEMPLATE},
                        {
                            "inlineData": {
                                "mimeType": image.mime_type,
                                "data": image.base64_data,
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseSchema": get_response_json_schema(),
            },
        }

    @staticmethod
    def extract_text_from_api_json(api_data: Dict[str, Any]) -> str:
        """Извлича генерирания JSON текст от структурата candidates[0].content.parts."""
        candidates = api_data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            prompt_feedback = api_data.get("promptFeedback", {})
            raise GeminiServiceError(
                f"Моделът не върна кандидати за отговор ({prompt_feedback}).",
                status_code=502,
            )

        content = candidates[0].get("content", {})
        parts = content.get("parts", [])
        for part in parts:
            if isinstance(part, dict) and "text" in part and not part.get("thought", False):
                return str(part["text"])

        raise GeminiServiceError(
            "Липсва текстов сегмент в отговора на Gemini модела.",
            status_code=502,
        )

    def _headers(self) -> Dict[str, str]:
        if not self.config.gemini_api_key or not self.config.gemini_api_key.strip():
            raise GeminiServiceError("Липсва конфигуриран GEMINI_API_KEY.", status_code=500)
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.config.gemini_api_key.strip(),
        }

    def analyze_image_sync(
        self,
        image: PreparedImage,
        model_name: Optional[str] = None,
    ) -> NutritionAnalysisResult:
        """Синхронен мултимодален анализ на хранителни продукти чрез httpx.Client."""
        resolved_model = self.config.resolve_model(model_name)

        cached_result = self._get_cached_result(
            image.sha256,
            resolved_model,
            execution_mode="sync",
        )
        if cached_result is not None:
            return cached_result

        url = self.build_endpoint_url(resolved_model)
        payload = self.build_request_payload(image)
        headers = self._headers()

        try:
            with httpx.Client(
                timeout=self.config.request_timeout_seconds,
                transport=self._sync_transport,
            ) as client:
                response = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise GeminiServiceError(
                "Времето за изчакване на отговор от Gemini изтече.", status_code=504
            ) from exc
        except httpx.HTTPError as exc:
            raise GeminiServiceError(
                f"Мрежова грешка при връзка с Gemini API: {exc}", status_code=502
            ) from exc

        result = self._process_http_response(
            response,
            resolved_model,
            execution_mode="sync",
        )
        self._store_cached_result(image.sha256, resolved_model, result)
        return result

    async def analyze_image_async(
        self,
        image: PreparedImage,
        model_name: Optional[str] = None,
    ) -> NutritionAnalysisResult:
        """Асинхронен мултимодален анализ на хранителни продукти чрез httpx.AsyncClient."""
        resolved_model = self.config.resolve_model(model_name)

        cached_result = self._get_cached_result(
            image.sha256,
            resolved_model,
            execution_mode="async",
        )
        if cached_result is not None:
            return cached_result

        url = self.build_endpoint_url(resolved_model)
        payload = self.build_request_payload(image)
        headers = self._headers()

        try:
            async with httpx.AsyncClient(
                timeout=self.config.request_timeout_seconds,
                transport=self._async_transport,
            ) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise GeminiServiceError(
                "Времето за асинхронен отговор от Gemini изтече.", status_code=504
            ) from exc
        except httpx.HTTPError as exc:
            raise GeminiServiceError(
                f"Мрежова грешка при асинхронна връзка с Gemini API: {exc}",
                status_code=502,
            ) from exc

        result = self._process_http_response(
            response,
            resolved_model,
            execution_mode="async",
        )
        self._store_cached_result(image.sha256, resolved_model, result)
        return result

    def _process_http_response(
        self,
        response: httpx.Response,
        model_used: str,
        execution_mode: str,
    ) -> NutritionAnalysisResult:
        if response.status_code >= 400:
            detail = ""
            try:
                err_json = response.json()
                detail = err_json.get("error", {}).get("message", response.text[:200])
            except Exception:
                detail = response.text[:200]
            mapped_status = 429 if response.status_code == 429 else 502
            raise GeminiServiceError(
                f"Gemini API грешка ({response.status_code}): {detail}",
                status_code=mapped_status,
            )

        try:
            api_json = response.json()
        except ValueError as exc:
            raise GeminiServiceError(
                "Невалиден JSON отговор на транспортно ниво от Gemini API.",
                status_code=502,
            ) from exc

        raw_text = self.extract_text_from_api_json(api_json)
        try:
            return parse_nutrition_response(
                raw_text,
                model_used=model_used,
                execution_mode=execution_mode,
            )
        except SchemaValidationError as exc:
            raise GeminiServiceError(
                f"Моделът върна данни извън очакваната схема: {exc}",
                status_code=502,
            ) from exc


    def _get_cached_result(
        self,
        image_sha256: str,
        model_name: str,
        execution_mode: str,
    ) -> Optional[NutritionAnalysisResult]:
        key = (image_sha256, model_name)
        now = monotonic()

        with self._cache_lock:
            entry = self._analysis_cache.get(key)
            if entry is None:
                return None

            expires_at, cached_result = entry
            if expires_at <= now:
                del self._analysis_cache[key]
                return None

            self._analysis_cache.move_to_end(key)
            result = deepcopy(cached_result)

        # Резултатът се преизползва, но execution_mode трябва да отговаря
        # на текущата заявка, която може да е sync или async
        result.execution_mode = execution_mode
        return result


    def _store_cached_result(
        self,
        image_sha256: str,
        model_name: str,
        result: NutritionAnalysisResult,
    ) -> None:
        key = (image_sha256, model_name)
        now = monotonic()

        with self._cache_lock:
            expired_keys = [
                cached_key
                for cached_key, (expires_at, _) in self._analysis_cache.items()
                if expires_at <= now
            ]
            for cached_key in expired_keys:
                del self._analysis_cache[cached_key]

            self._analysis_cache[key] = (
                now + self._cache_ttl_seconds,
                deepcopy(result),
            )
            self._analysis_cache.move_to_end(key)

            while len(self._analysis_cache) > self._cache_max_entries:
                self._analysis_cache.popitem(last=False)