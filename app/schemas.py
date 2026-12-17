"""
Модели на данни (DTO / Schemas) и валидация на JSON отговора от Gemini ИИ.
"""

from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List


class SchemaValidationError(ValueError):
    """Грешка при невалидна JSON структура, върната от езиковия модел."""


@dataclass
class IngredientNutrition:
    """Хранителен профил на единична съставка от изображението."""

    name: str
    estimated_grams: float
    proteins_g: float
    fats_g: float
    carbs_g: float
    allergens: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "estimated_grams": round(self.estimated_grams, 1),
            "proteins_g": round(self.proteins_g, 1),
            "fats_g": round(self.fats_g, 1),
            "carbs_g": round(self.carbs_g, 1),
            "allergens": list(self.allergens),
        }


@dataclass
class NutritionTotals:
    """Сумарни хранителни стойности за всички открити съставки."""

    estimated_grams: float
    proteins_g: float
    fats_g: float
    carbs_g: float
    estimated_kcal: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "estimated_grams": round(self.estimated_grams, 1),
            "proteins_g": round(self.proteins_g, 1),
            "fats_g": round(self.fats_g, 1),
            "carbs_g": round(self.carbs_g, 1),
            "estimated_kcal": round(self.estimated_kcal, 1),
        }


@dataclass
class NutritionAnalysisResult:
    """Цялостен структуриран JSON резултат от анализа на снимката."""

    dish_name: str
    ingredients: List[IngredientNutrition]
    totals: NutritionTotals
    notes: str = ""
    model_used: str = ""
    execution_mode: str = "sync"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dish_name": self.dish_name,
            "model_used": self.model_used,
            "execution_mode": self.execution_mode,
            "ingredients": [item.to_dict() for item in self.ingredients],
            "totals": self.totals.to_dict(),
            "notes": self.notes,
        }


_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def strip_markdown_fences(raw_text: str) -> str:
    """Премахва евентуални Markdown кодови огради (```json ... ```) около JSON текста."""
    if not isinstance(raw_text, str):
        raise SchemaValidationError("Отговорът от модела не е текстов низ.")
    cleaned = _CODE_FENCE_RE.sub("", raw_text.strip()).strip()
    if not cleaned:
        raise SchemaValidationError("Празен отговор от езиковия модел.")
    return cleaned


def _parse_allergens(value: Any, field_name: str) -> List[str]:
    """Проверява и нормализира списък с имена на потенциални алергени."""
    if not isinstance(value, list):
        raise SchemaValidationError(
            f"Полето '{field_name}' трябва да бъде списък от текстови стойности."
        )

    normalized: List[str] = []
    seen = set()

    for index, allergen in enumerate(value):
        if not isinstance(allergen, str):
            raise SchemaValidationError(
                f"Елемент #{index} в '{field_name}' трябва да бъде текст."
            )

        label = allergen.strip()
        if not label:
            raise SchemaValidationError(
                f"Елемент #{index} в '{field_name}' не може да бъде празен."
            )

        key = label.casefold()
        if key not in seen:
            normalized.append(label)
            seen.add(key)

    return normalized


def _to_non_negative_float(value: Any, field_name: str) -> float:
    """Преобразува стойност към неотрицателно реално число."""
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise SchemaValidationError(
            f"Полето '{field_name}' трябва да бъде число, получено: {value!r}"
        ) from exc
    if num < 0:
        raise SchemaValidationError(
            f"Полето '{field_name}' не може да бъде отрицателно ({num})."
        )
    return round(num, 1)


def compute_totals(ingredients: List[IngredientNutrition]) -> NutritionTotals:
    """Изчислява сумарния грамаж, макронутриентите и калориите по формулата на Атуотър."""
    total_grams = sum(i.estimated_grams for i in ingredients)
    total_proteins = sum(i.proteins_g for i in ingredients)
    total_fats = sum(i.fats_g for i in ingredients)
    total_carbs = sum(i.carbs_g for i in ingredients)
    estimated_kcal = (4.0 * total_proteins) + (9.0 * total_fats) + (4.0 * total_carbs)
    return NutritionTotals(
        estimated_grams=round(total_grams, 1),
        proteins_g=round(total_proteins, 1),
        fats_g=round(total_fats, 1),
        carbs_g=round(total_carbs, 1),
        estimated_kcal=round(estimated_kcal, 1),
    )


def parse_nutrition_response(
    raw_text: str,
    model_used: str = "",
    execution_mode: str = "sync",
) -> NutritionAnalysisResult:
    """
    Парсва, валидира и нормализира JSON отговора от Gemini модела.
    Гарантира, че всяка съставка има точен грамаж, белтъци, мазнини и въглехидрати.
    """
    cleaned = strip_markdown_fences(raw_text)
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise SchemaValidationError(f"Невалиден JSON формат от модела: {exc}") from exc

    if not isinstance(payload, dict):
        raise SchemaValidationError("Кореновият JSON елемент трябва да бъде обект.")

    raw_ingredients = payload.get("ingredients")
    if not isinstance(raw_ingredients, list):
        raise SchemaValidationError("Липсва задължителният списък 'ingredients'.")

    parsed_ingredients: List[IngredientNutrition] = []
    for idx, item in enumerate(raw_ingredients):
        if not isinstance(item, dict):
            raise SchemaValidationError(f"Елемент #{idx} в 'ingredients' не е JSON обект.")
        name = str(item.get("name", "")).strip()
        if not name:
            raise SchemaValidationError(f"Елемент #{idx} няма попълнено име ('name').")

        estimated_grams = _to_non_negative_float(
            item.get("estimated_grams"), f"ingredients[{idx}].estimated_grams"
        )
        proteins_g = _to_non_negative_float(
            item.get("proteins_g"), f"ingredients[{idx}].proteins_g"
        )
        fats_g = _to_non_negative_float(
            item.get("fats_g"), f"ingredients[{idx}].fats_g"
        )
        carbs_g = _to_non_negative_float(
            item.get("carbs_g"), f"ingredients[{idx}].carbs_g"
        )
        allergens = _parse_allergens(
            item.get("allergens", []),
            f"ingredients[{idx}].allergens",
        )

        parsed_ingredients.append(
            IngredientNutrition(
                name=name,
                estimated_grams=estimated_grams,
                proteins_g=proteins_g,
                fats_g=fats_g,
                carbs_g=carbs_g,
                allergens=allergens,
            )
        )

    dish_name = str(payload.get("dish_name") or "Анализирани хранителни продукти").strip()
    notes = str(payload.get("notes") or "").strip()
    totals = compute_totals(parsed_ingredients)

    return NutritionAnalysisResult(
        dish_name=dish_name,
        ingredients=parsed_ingredients,
        totals=totals,
        notes=notes,
        model_used=model_used,
        execution_mode=execution_mode,
    )
