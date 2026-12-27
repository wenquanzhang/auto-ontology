# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for the on-demand SqlAttribute description suggestion."""

from __future__ import annotations

import pytest

from auto_ontology.semantic import output_language as ol
from auto_ontology.server.sql_attributes import description_suggester as ds

_ZH = ("zh-CN",)


def _set_language(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)
    monkeypatch.setattr(
        ol,
        "_read_configuration_row",
        lambda key: _ZH if value == "zh" else None,
    )


class _Capture:
    def __init__(self, response: object | None) -> None:
        self.response = response
        self.calls: list[list[object]] = []

    def __call__(self, llm: object, messages: list[object], schema: object) -> object:
        self.calls.append(messages)
        return self.response

    @property
    def system(self) -> str:
        return self.calls[-1][0].content  # type: ignore[attr-defined]


def _install(
    monkeypatch: pytest.MonkeyPatch, response: object | None
) -> tuple[_Capture, list[tuple[str, str]]]:
    capture = _Capture(response)
    written: list[tuple[str, str]] = []
    monkeypatch.setattr(ds, "invoke_with_structured_output", capture)
    monkeypatch.setattr(ds, "get_llm_client", lambda *a, **kw: None)
    monkeypatch.setattr(
        ds,
        "get_full_sql_attribute_by_id",
        lambda attr_id: {
            "name": "活跃客户",
            "term_name": "客户",
            "sql_expression": "status = 'active'",
        },
    )
    monkeypatch.setattr(
        ds,
        "set_sql_attribute_description_suggestion",
        lambda attr_id, text: written.append((attr_id, text)),
    )
    return capture, written


# ---------------------------------------------------------------------------
# Sentence fitting: budget plus Chinese sentence punctuation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Revenue counts paid orders.", "Revenue counts paid orders."),
        ("该属性统计已支付订单的金额。", "该属性统计已支付订单的金额。"),
        (
            "该属性统计已支付订单。仅统计近 90 天。",
            "该属性统计已支付订单。仅统计近 90 天。",
        ),
        ("该属性统计已支付订单。它排除", "该属性统计已支付订单。"),
        ("是否为活跃客户？", "是否为活跃客户？"),
        ("是否为活跃客户？仅限最近登录。", "是否为活跃客户？仅限最近登录。"),
        ("是否为活跃客户？仅限", "是否为活跃客户？"),
        ("该属性很关键！后续说明", "该属性很关键！"),
        ("统计订单数。Note that", "统计订单数。"),
        ("First sentence. Second incomplete", "First sentence."),
        ("No terminal punctuation", ""),
        ("仅有中文没有句末标点", ""),
        ("", ""),
    ],
)
def test_fit_description_suggestion_punctuation(raw: str, expected: str) -> None:
    assert ds._fit_description_suggestion(raw) == expected


def test_fit_description_suggestion_normalises_whitespace() -> None:
    assert ds._fit_description_suggestion("统计  订单\n金额。  ") == "统计 订单 金额。"


def test_fit_description_suggestion_keeps_exactly_500_chars() -> None:
    exact = "甲" * 499 + "。"
    assert len(exact) == 500
    assert ds._fit_description_suggestion(exact) == exact


def test_fit_description_suggestion_trims_over_budget_at_last_sentence() -> None:
    raw = "甲" * 480 + "。" + "乙" * 100
    result = ds._fit_description_suggestion(raw)
    assert result == "甲" * 480 + "。"
    assert len(result) <= ds._DESCRIPTION_SUGGESTION_MAX_CHARS
    assert result.endswith("。")


def test_fit_description_suggestion_trims_over_budget_english_sentence() -> None:
    raw = "A" * 300 + ". " + "B" * 300 + "."
    result = ds._fit_description_suggestion(raw)
    assert result == "A" * 300 + "."
    assert len(result) <= ds._DESCRIPTION_SUGGESTION_MAX_CHARS


# ---------------------------------------------------------------------------
# Prompt injection and persistence
# ---------------------------------------------------------------------------


def test_prompt_gets_chinese_contract_and_persists_trimmed_suggestion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_language(monkeypatch, "zh")
    capture, written = _install(
        monkeypatch,
        ds._DescriptionSuggestionResponse(
            description="该属性筛选出活跃客户。用于营销分析"
        ),
    )

    result = ds.suggest_sql_attribute_description("attr1")

    assert result == "该属性筛选出活跃客户。"
    assert (
        capture.system
        == ds._SYSTEM_PROMPT
        + "\n\n"
        + ol.output_language_instruction("description_suggestion")
    )
    assert "【输出语言：简体中文】" in capture.system
    assert "3 句" in capture.system
    assert "500 个字符" in capture.system
    assert written == [("attr1", "该属性筛选出活跃客户。")]


def test_prompt_is_byte_identical_in_english_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_language(monkeypatch, None)
    capture, written = _install(
        monkeypatch,
        ds._DescriptionSuggestionResponse(description="Active customers."),
    )

    result = ds.suggest_sql_attribute_description("attr1")

    assert result == "Active customers."
    assert capture.system == ds._SYSTEM_PROMPT
    assert "【输出语言" not in capture.system
    assert written == [("attr1", "Active customers.")]


def test_cached_suggestion_skips_the_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_language(monkeypatch, "zh")

    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("LLM should not be called for a cached suggestion")

    written: list[tuple[str, str]] = []
    monkeypatch.setattr(ds, "invoke_with_structured_output", fail)
    monkeypatch.setattr(ds, "get_llm_client", fail)
    monkeypatch.setattr(
        ds,
        "get_full_sql_attribute_by_id",
        lambda attr_id: {"name": "活跃客户", "description_suggestion": "缓存描述。"},
    )
    monkeypatch.setattr(
        ds,
        "set_sql_attribute_description_suggestion",
        lambda attr_id, text: written.append((attr_id, text)),
    )

    assert ds.suggest_sql_attribute_description("attr1") == "缓存描述。"
    assert written == []


def test_missing_attribute_returns_none_without_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ds, "get_full_sql_attribute_by_id", lambda attr_id: None)
    monkeypatch.setattr(
        ds,
        "invoke_with_structured_output",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no LLM call")),
    )
    assert ds.suggest_sql_attribute_description("missing") is None


def test_llm_failure_or_empty_fit_is_not_persisted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_language(monkeypatch, "zh")
    _capture, written = _install(monkeypatch, None)
    assert ds.suggest_sql_attribute_description("attr1") is None
    assert written == []

    _capture, written = _install(
        monkeypatch,
        ds._DescriptionSuggestionResponse(description="没有句末标点"),
    )
    assert ds.suggest_sql_attribute_description("attr1") is None
    assert written == []
