# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Chinese copy for the deterministic rationale/description fallbacks."""

from __future__ import annotations

import logging
from unittest.mock import patch

import pytest

from auto_ontology.semantic import extension_tables
from auto_ontology.semantic import output_language as ol
from auto_ontology.semantic import visit_enter
from auto_ontology.semantic.models import ExtensionParentSelection, PotentialFkResult

_ZH = ("zh-CN",)


def _set_language(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)
    monkeypatch.setattr(
        ol,
        "_read_configuration_row",
        lambda key: _ZH if value == "zh" else None,
    )


def test_extension_rationale_fallback_is_localised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    child = {
        "table_id": "child",
        "table_name": "orders_2024",
        "attribute_ids": ["a1"],
        "protected": False,
        "pk_column_id": "pk1",
        "pk_column": "id",
        "key_attribute_id": "k1",
    }
    parent = {
        "table_id": "parent",
        "table_name": "orders",
        "attribute_ids": ["a2"],
        "protected": False,
        "pk_column_id": "pk2",
        "pk_column": "id",
        "key_attribute_id": "k2",
    }
    _set_language(monkeypatch, "zh")
    caplog.set_level(logging.INFO, logger=extension_tables.__name__)

    with (
        patch.object(
            extension_tables,
            "fetch_extension_candidates",
            return_value=[child, parent],
        ),
        patch.object(extension_tables, "fetch_table_families", return_value=[]),
        patch.object(extension_tables, "fetch_family_candidates", return_value=[]),
        patch.object(extension_tables, "shortlist_parents", return_value=["parent"]),
        patch.object(
            extension_tables,
            "_llm_pick_parent",
            return_value=ExtensionParentSelection(
                parent_table_id="parent", rationale=""
            ),
        ),
        patch.object(
            extension_tables, "accept_extensions", return_value={"child": "parent"}
        ),
        patch.object(extension_tables, "demote_extension_key", return_value=["a1"]),
        patch.object(extension_tables, "is_cancelled", return_value=False),
    ):
        demoted = extension_tables.resolve_extension_tables("db")

    assert demoted == 1
    assert any(
        "orders_2024.id now references orders — 大模型判定" in record.getMessage()
        for record in caplog.records
    )


def test_extension_rationale_fallback_stays_english_by_default(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    child = {
        "table_id": "child",
        "table_name": "orders_2024",
        "attribute_ids": ["a1"],
        "protected": False,
        "pk_column_id": "pk1",
        "pk_column": "id",
        "key_attribute_id": "k1",
    }
    parent = {
        "table_id": "parent",
        "table_name": "orders",
        "attribute_ids": ["a2"],
        "protected": False,
        "pk_column_id": "pk2",
        "pk_column": "id",
        "key_attribute_id": "k2",
    }
    _set_language(monkeypatch, None)
    caplog.set_level(logging.INFO, logger=extension_tables.__name__)

    with (
        patch.object(
            extension_tables,
            "fetch_extension_candidates",
            return_value=[child, parent],
        ),
        patch.object(extension_tables, "fetch_table_families", return_value=[]),
        patch.object(extension_tables, "fetch_family_candidates", return_value=[]),
        patch.object(extension_tables, "shortlist_parents", return_value=["parent"]),
        patch.object(
            extension_tables,
            "_llm_pick_parent",
            return_value=ExtensionParentSelection(
                parent_table_id="parent", rationale=""
            ),
        ),
        patch.object(
            extension_tables, "accept_extensions", return_value={"child": "parent"}
        ),
        patch.object(extension_tables, "demote_extension_key", return_value=["a1"]),
        patch.object(extension_tables, "is_cancelled", return_value=False),
    ):
        demoted = extension_tables.resolve_extension_tables("db")

    assert demoted == 1
    assert any(
        "orders_2024.id now references orders — LLM decision" in record.getMessage()
        for record in caplog.records
    )


def _run_junction_log(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    language: str | None,
) -> list[str]:
    _set_language(monkeypatch, language)
    caplog.clear()
    caplog.set_level(logging.INFO, logger=visit_enter.__name__)
    table = {"id": "line", "name": "order_product", "schema_name": "public"}
    ctx = {
        "columns": [
            {"name": "order_id", "data_type": "integer"},
            {"name": "product_id", "data_type": "integer"},
            {"name": "quantity", "data_type": "integer"},
        ],
        "fks": [
            {"source_column": "order_id", "target_table": "orders"},
            {"source_column": "product_id", "target_table": "products"},
        ],
    }
    decision = PotentialFkResult(is_junction_table=True, junction_table_rationale="")

    with (
        patch(
            "auto_ontology.semantic.visit_enter.suggest_potential_foreign_keys",
            return_value=decision,
        ),
        patch(
            "auto_ontology.semantic.visit_enter.column_attribute_specs",
            return_value=[],
        ),
        patch("auto_ontology.semantic.visit_enter.mark_table_as_junction"),
    ):
        visit_enter.process_table(
            table, ctx, domain_summary=None, mark_junction_tables=True
        )
    return [record.getMessage() for record in caplog.records]


def test_junction_rationale_fallback_is_localised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    messages = _run_junction_log(monkeypatch, caplog, "zh")
    assert any("marked as a junction table: 大模型表粒度判定" in m for m in messages)


def test_junction_rationale_fallback_stays_english_by_default(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    messages = _run_junction_log(monkeypatch, caplog, None)
    assert any(
        "marked as a junction table: LLM table-grain decision" in m for m in messages
    )
