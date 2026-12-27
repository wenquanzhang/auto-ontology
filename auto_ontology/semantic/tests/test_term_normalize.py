# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for Chinese-safe label normalisation and the Term fallback copy."""

from __future__ import annotations

import pytest

from auto_ontology.semantic import output_language as ol
from auto_ontology.semantic import term_extractor
from auto_ontology.semantic.models import ColumnAttributeSpec
from auto_ontology.semantic.term_extractor import _fallback_result, _normalize_label


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("客户ID", "客户ID"),
        ("CRM客户", "CRM客户"),
        ("OpenAI客户", "OpenAI客户"),
        ("MySQL客户", "MySQL客户"),
        ("PostgreSQL数据库", "PostgreSQL数据库"),
        ("客户ID和vip", "客户ID和vip"),
        ("客户Id", "客户Id"),
        ("近1年Roi", "近1年Roi"),
        ("订单金额", "订单金额"),
    ],
)
def test_cjk_labels_are_kept_verbatim(label: str, expected: str) -> None:
    assert _normalize_label(label, fallback="Fallback") == expected


def test_cjk_label_is_nfc_normalised() -> None:
    assert _normalize_label("客户Cafe\u0301", fallback="Fallback") == "客户Café"


def test_english_normalisation_is_unchanged() -> None:
    assert _normalize_label("PurchaseOrder", fallback="Fallback") == "Purchase Order"
    assert _normalize_label("Order Date", fallback="Fallback") == "Order Date"
    assert _normalize_label("purchase order", fallback="Fallback") == "Fallback"
    assert _normalize_label("Order  Date", fallback="Fallback") == "Fallback"
    assert _normalize_label("unknown", fallback="Fallback") == "Fallback"


@pytest.mark.parametrize(
    "label",
    [
        "unnamed",
        "None",
        "客户(订单)",
        "客户、订单",
        "客户-订单",
        "客户·订单",
        "客户，订单",
        "客户：订单",
        "_客户",
    ],
)
def test_invalid_cjk_labels_still_fall_back(label: str) -> None:
    assert _normalize_label(label, fallback="Fallback") == "Fallback"


def _specs() -> list[ColumnAttributeSpec]:
    return [ColumnAttributeSpec(source_column="amount", name="amount")]


def test_placeholder_fallback_description_is_chinese_in_zh_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ol, "_read_configuration_row", lambda key: ("zh-CN",))
    result = _fallback_result({"name": "orders"}, _specs(), "no candidate columns")
    assert result.terms[0].description == "表 orders 所承载的业务实体"
    assert result.fallback_reason == "no candidate columns"


def test_placeholder_fallback_description_is_english_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)
    monkeypatch.setattr(ol, "_read_configuration_row", lambda key: None)
    result = _fallback_result({"name": "orders"}, _specs(), "no candidate columns")
    assert result.terms[0].description == "Business entity represented by table orders"


def test_extract_term_keeps_llm_cjk_display_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sanitize path: a CJK display name from the LLM is not re-cased."""
    # The title-case conversion used to mangle "CRM客户" into "Crm客户"; the
    # sanitize path routes through _normalize_label, so it must stay verbatim.
    assert term_extractor._normalize_label("CRM客户", fallback="Fallback") == "CRM客户"


# ---------------------------------------------------------------------------
# Display labels for columns attached after Term extraction (unmatched FKs)
# ---------------------------------------------------------------------------


def _fk_specs() -> list[ColumnAttributeSpec]:
    return [
        ColumnAttributeSpec(
            source_column="customer_id",
            name="customerId",
            datatype="bigint",
            column_description="关联借款人的客户编号",
        ),
        ColumnAttributeSpec(
            source_column="product_code",
            name="productCode",
            datatype="string",
            column_description="产品编码",
        ),
    ]


def test_suggest_column_labels_asks_llm_in_chinese_and_normalises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ol, "_read_configuration_row", lambda key: ("zh-CN",))
    seen: dict[str, object] = {}

    def fake_invoke(llm, messages, schema):
        seen["system"] = messages[0].content
        seen["human"] = messages[1].content
        seen["schema"] = schema
        return term_extractor._ColumnLabelsResult(
            labels=[
                {"source_column": "customer_id", "display_name": "客户ID"},
                {"source_column": "product_code", "display_name": "产品编码"},
            ]
        )

    monkeypatch.setattr(term_extractor, "get_llm_client", lambda **kw: object())
    monkeypatch.setattr(term_extractor, "invoke_with_structured_output", fake_invoke)

    labels = term_extractor.suggest_column_labels(
        {"name": "loan_detail", "description": "贷款明细"}, _fk_specs()
    )

    assert labels == {"customer_id": "客户ID", "product_code": "产品编码"}
    assert seen["schema"] is term_extractor._ColumnLabelsResult
    assert "客户ID" in str(seen["system"])  # the Chinese column-label contract
    assert "customer_id" in str(seen["human"])  # physical names are given as-is
    assert "关联借款人的客户编号" in str(seen["human"])  # description as evidence


def test_suggest_column_labels_ignores_unknown_and_invalid_and_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ol, "_read_configuration_row", lambda key: ("zh-CN",))

    def fake_invoke(llm, messages, schema):
        return term_extractor._ColumnLabelsResult(
            labels=[
                {"source_column": "not_a_column", "display_name": "无关列"},
                {"source_column": "customer_id", "display_name": "客户ID"},
                {"source_column": "customer_id", "display_name": "重复"},
                {"source_column": "product_code", "display_name": "产品(编码)"},
            ]
        )

    monkeypatch.setattr(term_extractor, "get_llm_client", lambda **kw: object())
    monkeypatch.setattr(term_extractor, "invoke_with_structured_output", fake_invoke)

    labels = term_extractor.suggest_column_labels(
        {"name": "loan_detail", "description": ""}, _fk_specs()
    )

    assert labels == {"customer_id": "客户ID", "product_code": "productCode"}

    monkeypatch.setattr(
        term_extractor, "invoke_with_structured_output", lambda *a, **k: None
    )
    assert term_extractor.suggest_column_labels(
        {"name": "loan_detail", "description": ""}, _fk_specs()
    ) == {}
    assert term_extractor.suggest_column_labels({"name": "x"}, []) == {}
