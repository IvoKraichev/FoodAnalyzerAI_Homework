"""
Prompt Engineering модул с инструкция на системата и строга JSON схема за Gemini.
"""

from __future__ import annotations
from typing import Any, Dict


SYSTEM_INSTRUCTION = (
    "Ти си експертен диетолог и система за компютърно зрение за хранителен анализ. "
    "Анализирай подадената снимка с хранителни продукти или ястие. "
    "Разпознай всяка видима хранителна съставка на български език и оцени нейното "
    "приблизително количество в грамове (estimated_grams), както и съдържанието на "
    "белтъци в грамове (proteins_g), мазнини в грамове (fats_g) и въглехидрати в грамове (carbs_g) "
    "за това количество. Върни единствено валиден JSON обект според зададената схема. "
    "Ако на снимката няма хранителни продукти, върни празен списък ingredients и обяснение в notes."
)

USER_PROMPT_TEMPLATE = (
    "Анализирай хранителните продукти на изображението и върни JSON обект с полета: "
    "dish_name (кратко описание на български), "
    "ingredients (списък от обекти с name, estimated_grams, proteins_g, fats_g, carbs_g) "
    "и notes (кратка бележка за порцията)."
)


def get_response_json_schema() -> Dict[str, Any]:
    """Връща декларативна OpenAPI/Gemini JSON схема за гарантиран структуриран изход."""
    return {
        "type": "OBJECT",
        "properties": {
            "dish_name": {
                "type": "STRING",
                "description": "Кратко име на ястието или групата хранителни продукти на български език.",
            },
            "ingredients": {
                "type": "ARRAY",
                "description": "Списък с разпознатите хранителни съставки и техните макронутриенти.",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "name": {
                            "type": "STRING",
                            "description": "Наименование на хранителния продукт/съставката на български език.",
                        },
                        "estimated_grams": {
                            "type": "NUMBER",
                            "description": "Приблизително количество в грамове.",
                        },
                        "proteins_g": {
                            "type": "NUMBER",
                            "description": "Количество белтъци в грамове за оценения грамаж.",
                        },
                        "fats_g": {
                            "type": "NUMBER",
                            "description": "Количество мазнини в грамове за оценения грамаж.",
                        },
                        "carbs_g": {
                            "type": "NUMBER",
                            "description": "Количество въглехидрати в грамове за оценения грамаж.",
                        },
                    },
                    "required": [
                        "name",
                        "estimated_grams",
                        "proteins_g",
                        "fats_g",
                        "carbs_g",
                    ],
                },
            },
            "notes": {
                "type": "STRING",
                "description": "Кратка бележка за визуалната оценка.",
            },
        },
        "required": ["dish_name", "ingredients", "notes"],
    }
