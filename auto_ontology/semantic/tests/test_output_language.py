# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for the semantic output-language switch and prompt contract."""

from __future__ import annotations

import logging

import pytest

from auto_ontology.semantic import output_language as ol

_ALL_TASKS = [
    "default",
    "term",
    "column_label",
    "synonyms",
    "column_description",
    "attribute_description",
    "fk_rationale",
    "sql_attribute",
    "join_default",
    "containment",
    "meaning",
    "extension",
    "description_suggestion",
    "unknown-task",
]

_TASK_KEYWORDS = {
    "term": ["2–20", "12 个汉字", "1–2 句", "ID", "with spaces between words"],
    "column_label": ["12 个汉字", "客户ID", "编码", "纯英文驼峰"],
    "synonyms": ["GMV", "10 个字", "不臆造"],
    "column_description": ["60 个汉字", "30 words", "不重复列名", "用自己的话"],
    "attribute_description": ["60 个汉字", "30 words", "不重复列名", "用自己的话"],
    "fk_rationale": ["引用", "指向", "标识", "外键", "无业务含义"],
    "sql_attribute": [
        "12 个汉字",
        "with spaces between words",
        "60 个汉字",
        "口语",
        "SQL 保持英文物理名",
    ],
    "join_default": ["理由用中文", "判断规则不变"],
    "containment": ["理由用中文", "判断规则不变"],
    "meaning": ["理由用中文", "判断规则不变"],
    "extension": ["rationale", "中文", "判断规则不变"],
    "description_suggestion": ["3 句", "500 个字符", "全角标点"],
}


def _use_language(monkeypatch: pytest.MonkeyPatch, value: object | None) -> None:
    """Force the DB lookup to return *value* (or no row for ``None``)."""
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)
    monkeypatch.setattr(
        ol,
        "_read_configuration_row",
        lambda key: None if value is None else (value,),
    )


# ---------------------------------------------------------------------------
# Resolution order: DB > env > en
# ---------------------------------------------------------------------------


def test_defaults_to_english_without_configuration_or_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_language(monkeypatch, None)
    assert ol.output_language() == "en"
    assert ol.is_zh() is False


def test_db_value_wins_over_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_language(monkeypatch, "en")
    monkeypatch.setenv(ol.LANGUAGE_ENV_VAR, "zh")
    assert ol.output_language() == "en"
    assert ol.is_zh() is False

    _use_language(monkeypatch, "zh-CN")
    monkeypatch.setenv(ol.LANGUAGE_ENV_VAR, "en")
    assert ol.output_language() == "zh-CN"
    assert ol.is_zh() is True


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("zh", "zh-CN"),
        ("zh-CN", "zh-CN"),
        ("zh-cn", "zh-CN"),
        ("ZH_CN", "zh-CN"),
        (" zh ", "zh-CN"),
        ("zh-Hans", "zh-CN"),
        ("en", "en"),
        ("EN", "en"),
        ("en-US", "en"),
    ],
)
def test_configured_aliases_are_normalised(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: str
) -> None:
    _use_language(monkeypatch, raw)
    assert ol.output_language() == expected


def test_blank_db_value_falls_back_to_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_language(monkeypatch, "   ")
    monkeypatch.setenv(ol.LANGUAGE_ENV_VAR, "zh")
    assert ol.output_language() == "zh-CN"


def test_env_alone_enables_chinese(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_language(monkeypatch, None)
    monkeypatch.setenv(ol.LANGUAGE_ENV_VAR, "zh-CN")
    assert ol.output_language() == "zh-CN"
    assert ol.is_zh() is True


def test_db_error_falls_back_to_env_and_warns(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)

    def boom(key: str) -> None:
        raise RuntimeError("database unreachable")

    monkeypatch.setattr(ol, "_read_configuration_row", boom)
    monkeypatch.setenv(ol.LANGUAGE_ENV_VAR, "zh")
    caplog.set_level(logging.WARNING, logger=ol.__name__)

    assert ol.output_language() == "zh-CN"
    assert any(
        "frontend.configurations" in record.getMessage() for record in caplog.records
    )

    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR)
    assert ol.output_language() == "en"


def test_invalid_db_value_resolves_to_english_and_warns(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _use_language(monkeypatch, "fr")
    monkeypatch.setenv(ol.LANGUAGE_ENV_VAR, "zh")
    caplog.set_level(logging.WARNING, logger=ol.__name__)

    assert ol.output_language() == "en"
    assert any(
        "Unsupported semantic output language" in record.getMessage()
        for record in caplog.records
    )


def test_invalid_env_value_resolves_to_english(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _use_language(monkeypatch, None)
    monkeypatch.setenv(ol.LANGUAGE_ENV_VAR, "fr")
    caplog.set_level(logging.WARNING, logger=ol.__name__)

    assert ol.output_language() == "en"
    assert ol.is_zh() is False
    assert any(
        "Unsupported semantic output language" in record.getMessage()
        for record in caplog.records
    )


def test_configuration_is_read_on_every_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)
    responses = iter([("zh-CN",), ("en",)])
    calls: list[str] = []

    def read(key: str) -> tuple[object, ...]:
        calls.append(key)
        return next(responses)

    monkeypatch.setattr(ol, "_read_configuration_row", read)
    assert ol.output_language() == "zh-CN"
    assert ol.output_language() == "en"
    assert calls == [ol.LANGUAGE_CONFIG_KEY, ol.LANGUAGE_CONFIG_KEY]


@pytest.mark.parametrize("value", [None, "", "   "])
def test_normalize_language_treats_blank_as_unset(value: object) -> None:
    assert ol.normalize_language(value) is None


# ---------------------------------------------------------------------------
# Script predicate
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("订单金额", True),
        ("客户ID", True),
        ("近90天活跃", True),
        ("Order Amount", False),
        ("CRM", False),
        ("", False),
        (None, False),
    ],
)
def test_has_cjk(text: str | None, expected: bool) -> None:
    assert ol.has_cjk(text) is expected
    assert ol.looks_chinese(text) is expected


# ---------------------------------------------------------------------------
# Contract generation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("task", _ALL_TASKS)
def test_english_mode_is_byte_identical(
    monkeypatch: pytest.MonkeyPatch, task: str
) -> None:
    _use_language(monkeypatch, None)
    prompt = "Original system prompt.\nWith two lines."
    assert ol.with_output_language(prompt, task) == prompt
    assert ol.output_language_instruction(task) == ""


def test_english_helpers_return_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_language(monkeypatch, "en")
    assert ol.name_style_hint() == ""
    assert ol.name_style_hint("bridge") == ""
    assert ol.is_zh() is False


@pytest.mark.parametrize("task", _TASK_KEYWORDS)
def test_chinese_mode_appends_shared_contract_and_task_constraints(
    monkeypatch: pytest.MonkeyPatch, task: str
) -> None:
    _use_language(monkeypatch, "zh-CN")
    prompt = "Original system prompt."
    wrapped = ol.with_output_language(prompt, task)

    assert wrapped.startswith(prompt + "\n\n")
    assert "【输出语言：简体中文】" in wrapped
    assert "JSON key" in wrapped
    assert "物理标识符" in wrapped
    assert '不出现 "with spaces between words"' in wrapped
    for keyword in _TASK_KEYWORDS[task]:
        assert keyword in wrapped, keyword


@pytest.mark.parametrize("task", ["default", "unknown-task"])
def test_unknown_task_gets_shared_contract_only(
    monkeypatch: pytest.MonkeyPatch, task: str
) -> None:
    _use_language(monkeypatch, "zh")
    instruction = ol.output_language_instruction(task)
    assert instruction == ol._OUTPUT_CONTRACT_BASE
    assert "本任务：" not in instruction
    assert ol.with_output_language("P", task) == "P\n\n" + ol._OUTPUT_CONTRACT_BASE


def test_description_suggestion_budget_is_not_narrowed_by_other_tasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_language(monkeypatch, "zh")
    instruction = ol.output_language_instruction("description_suggestion")
    assert "3 句" in instruction
    assert "500 个字符" in instruction
    assert "全角标点" in instruction
    # Must not inherit the short-description budget from the other tasks.
    assert "60" not in instruction
    assert "1–2 句" not in instruction


def test_wrapping_does_not_mutate_the_base_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_language(monkeypatch, "zh")
    original = "Keep me unchanged."
    wrapped = ol.with_output_language(original, "term")
    assert original == "Keep me unchanged."
    assert wrapped.endswith(ol.output_language_instruction("term"))


@pytest.mark.parametrize(
    ("task", "expected_part"),
    [
        ("term", ["2–20", "12 个汉字", "1–2 句"]),
        ("synonyms", ["10 个字"]),
        ("column_description", ["60 个汉字"]),
        ("attribute_description", ["60 个汉字"]),
        ("fk_rationale", ["中文"]),
        ("sql_attribute", ["12 个汉字", "60 个汉字"]),
        ("join_default", ["中文"]),
        ("containment", ["中文"]),
        ("meaning", ["中文"]),
        ("extension", ["中文"]),
        ("description_suggestion", ["3 句", "500 个字符"]),
        ("default", ["简体中文"]),
        ("unknown-task", ["简体中文"]),
    ],
)
def test_length_hints_are_chinese(task: str, expected_part: list[str]) -> None:
    hint = ol.length_hint(task)
    assert hint
    for part in expected_part:
        assert part in hint, part


def test_name_style_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_language(monkeypatch, "zh")
    assert ol.name_style_hint() == ol._NAME_STYLE_HINTS["sql_attribute"]
    assert "不含空格与标点" in ol.name_style_hint("sql_attribute")
    assert "订单商品" in ol.name_style_hint("bridge")
    assert "\n" not in ol.name_style_hint("bridge")
    assert ol.name_style_hint("unknown-kind") == ol._NAME_STYLE_HINTS["sql_attribute"]


# ---------------------------------------------------------------------------
# T-007: answer/fallback language (UI locale > question > deployment > en)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("zh", "zh"),
        ("zh-CN", "zh"),
        ("zh_cn", "zh"),
        ("ZH-hans", "zh"),
        ("en", "en"),
        ("en-US", "en"),
        ("EN", "en"),
        ("fr", None),
        ("", None),
        ("   ", None),
        (None, None),
    ],
)
def test_parse_answer_locale_is_three_state(raw: str | None, expected: str | None) -> None:
    assert ol.parse_answer_locale(raw) == expected


def test_answer_language_explicit_locale_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_language(monkeypatch, "zh-CN")
    assert ol.answer_language("中文问题", "en") == "en"
    assert ol.answer_language("english question", "zh") == "zh"
    assert ol.answer_language("中文问题", "zh-CN") == "zh"


def test_answer_language_falls_back_to_question_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_language(monkeypatch, "en")
    assert ol.answer_language("中文问题", None) == "zh"
    _use_language(monkeypatch, "zh-CN")
    assert ol.answer_language("english question", None) == "zh"


def test_answer_language_unknown_locale_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_language(monkeypatch, "en")
    assert ol.answer_language("中文问题", "fr") == "zh"
    _use_language(monkeypatch, "zh-CN")
    assert ol.answer_language("english question", "fr") == "zh"


def test_answer_language_uses_deployment_setting_last(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_language(monkeypatch, "zh-CN")
    assert ol.answer_language("english question", None) == "zh"
    _use_language(monkeypatch, "en")
    assert ol.answer_language("english question", None) == "en"


def test_fallback_messages_cover_both_languages() -> None:
    from auto_ontology.retrieval.text_to_sql import fallback_messages as fm

    assert fm.UNANSWERED["en"] == (
        "I couldn't write a query that answers this question from the data I could "
        "find. Try rephrasing it, or name the table or measure you mean."
    )
    assert "我没能" in fm.UNANSWERED["zh"]
    assert "次数用完" in fm.BUDGET_EXHAUSTED["zh"]
    assert fm.unanswered_text("en", "budget_exhausted") != fm.unanswered_text("en")
    assert fm.unanswered_text("zh", "budget_exhausted") != fm.unanswered_text("zh")
    assert fm.unanswered_text("zh", "no_submit") == fm.UNANSWERED["zh"]
    assert fm.unanswered_text("fr") == fm.UNANSWERED["en"]
