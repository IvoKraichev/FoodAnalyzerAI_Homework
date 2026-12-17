"""Тестове на JSON парсването, схемата и изчисляването на макронутриентите."""

import json
import pytest
from app.schemas import SchemaValidationError, parse_nutrition_response
from tests.conftest import SAMPLE_MODEL_JSON


def test_parse_valid_nutrition_json():
    result = parse_nutrition_response(
        SAMPLE_MODEL_JSON, model_used="gemini-2.5-flash", execution_mode="sync"
    )
    data = result.to_dict()
    assert data["dish_name"] == "Пилешко филе със свежи зеленчуци"
    assert data["model_used"] == "gemini-2.5-flash"
    assert data["execution_mode"] == "sync"
    assert len(data["ingredients"]) == 2
    assert data["totals"]["estimated_grams"] == 260.0
    assert data["totals"]["proteins_g"] == 50.5
    assert data["totals"]["fats_g"] == 6.0
    assert data["totals"]["carbs_g"] == 3.9
    # Калории по Атуотър: 4*50.5 + 9*6.0 + 4*3.9 = 202 + 54 + 15.6 = 271.6
    assert data["totals"]["estimated_kcal"] == 271.6


def test_strips_markdown_json_code_fences():
    fenced = f"```json\n{SAMPLE_MODEL_JSON}\n```"
    result = parse_nutrition_response(fenced)
    assert len(result.ingredients) == 2


def test_rejects_negative_grams_or_macros():
    bad_json = json.dumps(
        {
            "dish_name": "Тест",
            "ingredients": [
                {
                    "name": "Ябълка",
                    "estimated_grams": -50,
                    "proteins_g": 0.3,
                    "fats_g": 0.2,
                    "carbs_g": 14.0,
                }
            ],
        }
    )
    with pytest.raises(SchemaValidationError, match="отрицателно"):
        parse_nutrition_response(bad_json)


def test_rejects_missing_ingredients_list():
    with pytest.raises(SchemaValidationError, match="ingredients"):
        parse_nutrition_response('{"dish_name": "Само заглавие"}')


def test_rejects_malformed_json():
    with pytest.raises(SchemaValidationError, match="Невалиден JSON"):
        parse_nutrition_response("{broken json")
