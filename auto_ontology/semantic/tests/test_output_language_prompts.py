# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Every backend prompt call site gets the output-language contract in zh mode.

In the default English mode each system prompt must stay byte-identical to the
original constant (or inline literal) so existing behaviour and snapshots do
not drift.
"""

from __future__ import annotations

import pytest

from auto_ontology.semantic import attribute_descriptions
from auto_ontology.semantic import bridge_tables
from auto_ontology.semantic import deterministic
from auto_ontology.semantic import extension_tables
from auto_ontology.semantic import fk_suggester
from auto_ontology.semantic import output_language as ol
from auto_ontology.semantic import semantic_fk
from auto_ontology.semantic import sql_attribute_extractor
from auto_ontology.semantic import sql_attribute_suggester
from auto_ontology.semantic import term_extractor
from auto_ontology.semantic.models import ColumnAttributeSpec

_ZH = ("zh-CN",)


def _set_language(monkeypatch: pytest.MonkeyPatch, value: object | None) -> None:
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)
    monkeypatch.setattr(
        ol,
        "_read_configuration_row",
        lambda key: _ZH if value == "zh" else None,
    )


class _Capture:
    def __init__(self, result: object | None = None) -> None:
        self.calls: list[list[object]] = []
        self.result = result

    def __call__(self, llm: object, messages: list[object], schema: object) -> object:
        self.calls.append(messages)
        return self.result

    @property
    def system(self) -> str:
        return self.calls[-1][0].content  # type: ignore[attr-defined]

    @property
    def human(self) -> str:
        return self.calls[-1][1].content  # type: ignore[attr-defined]


def _install(
    monkeypatch: pytest.MonkeyPatch, module: object, result: object | None = None
) -> _Capture:
    capture = _Capture(result)
    monkeypatch.setattr(module, "invoke_with_structured_output", capture)
    monkeypatch.setattr(module, "get_llm_client", lambda *a, **kw: None)
    return capture


def _expected_zh(base: str, task: str) -> str:
    return base + "\n\n" + ol.output_language_instruction(task)


def test_term_extraction_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, term_extractor)
    table = {"name": "orders", "description": "订单"}
    specs = [ColumnAttributeSpec(source_column="id", name="id", datatype="bigint")]

    _set_language(monkeypatch, "zh")
    term_extractor.extract_term(table, {}, specs)
    assert capture.system == _expected_zh(term_extractor._SYSTEM, "term")
    assert capture.human.startswith("Table: orders")

    capture.calls.clear()
    _set_language(monkeypatch, None)
    term_extractor.extract_term(table, {}, specs)
    assert capture.system == term_extractor._SYSTEM


def test_synonym_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, term_extractor)

    _set_language(monkeypatch, "zh")
    assert term_extractor._extract_synonyms("订单信息") == []
    assert capture.system == _expected_zh(term_extractor._SYNONYM_SYSTEM, "synonyms")

    capture.calls.clear()
    _set_language(monkeypatch, None)
    term_extractor._extract_synonyms("Order info")
    assert capture.system == term_extractor._SYNONYM_SYSTEM


def test_column_description_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, deterministic)
    columns = [{"name": "amount", "data_type": "numeric"}]

    _set_language(monkeypatch, "zh")
    assert deterministic._describe_column_batch(columns, {}) == {}
    assert capture.system == _expected_zh(
        deterministic._DESCRIPTION_SYSTEM, "column_description"
    )

    capture.calls.clear()
    _set_language(monkeypatch, None)
    deterministic._describe_column_batch(columns, {})
    assert capture.system == deterministic._DESCRIPTION_SYSTEM


def test_attribute_description_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    systems: list[str] = []

    def fake_describe_columns(
        system_prompt: str,
        prompt: str,
        requested_names: list[str],
        reask_prompt: object = None,
    ) -> dict[str, str]:
        systems.append(system_prompt)
        return {}

    monkeypatch.setattr(
        attribute_descriptions, "describe_columns", fake_describe_columns
    )
    monkeypatch.setattr(
        attribute_descriptions, "store_attribute_descriptions", lambda mapping: 0
    )
    batch = [
        {
            "column_name": "amount",
            "attribute_id": "a1",
            "column_id": "c1",
            "term_name": "订单",
            "table_name": "orders",
            "data_type": "numeric",
        }
    ]

    _set_language(monkeypatch, "zh")
    attribute_descriptions._describe_batch(batch, {}, {})
    assert systems[-1] == _expected_zh(
        attribute_descriptions._SYSTEM, "attribute_description"
    )

    _set_language(monkeypatch, None)
    attribute_descriptions._describe_batch(batch, {}, {})
    assert systems[-1] == attribute_descriptions._SYSTEM


def test_fk_suggestion_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, fk_suggester)
    table = {"name": "orders", "pk": ["id"]}
    ctx = {
        "columns": [
            {"name": "id", "data_type": "bigint"},
            {"name": "customer_id", "data_type": "bigint"},
        ],
        "fks": [],
    }

    _set_language(monkeypatch, "zh")
    fk_suggester.suggest_potential_foreign_keys(table, ctx)
    assert capture.system == _expected_zh(fk_suggester._SYSTEM, "fk_rationale")

    capture.calls.clear()
    _set_language(monkeypatch, None)
    fk_suggester.suggest_potential_foreign_keys(table, ctx)
    assert capture.system == fk_suggester._SYSTEM


def test_extension_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, extension_tables)
    table = {
        "table_id": "t1",
        "table_name": "orders_2024",
        "pk_column": "id",
        "data_type": "bigint",
    }
    shortlist = [
        {
            "table_id": "t0",
            "table_name": "orders",
            "pk_column": "id",
            "data_type": "bigint",
            "values_contained": True,
        }
    ]

    _set_language(monkeypatch, "zh")
    assert extension_tables._llm_pick_parent(table, shortlist, {}) is None
    assert capture.system == _expected_zh(extension_tables._SYSTEM_PROMPT, "extension")

    capture.calls.clear()
    _set_language(monkeypatch, None)
    extension_tables._llm_pick_parent(table, shortlist, {})
    assert capture.system == extension_tables._SYSTEM_PROMPT


def test_sql_attribute_extraction_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, sql_attribute_extractor)
    columns = [
        {"name": "status", "data_type": "text"},
        {"name": "amount", "data_type": "numeric"},
    ]

    _set_language(monkeypatch, "zh")
    with pytest.raises(sql_attribute_extractor.SqlAttributeExtractionFailed):
        sql_attribute_extractor.extract_sql_attributes(
            {"name": "orders"}, columns, "public", {"name": "订单", "description": ""}
        )
    assert capture.system == _expected_zh(
        sql_attribute_extractor._SYSTEM, "sql_attribute"
    )

    capture.calls.clear()
    _set_language(monkeypatch, None)
    with pytest.raises(sql_attribute_extractor.SqlAttributeExtractionFailed):
        sql_attribute_extractor.extract_sql_attributes(
            {"name": "orders"}, columns, "public", {"name": "Order", "description": ""}
        )
    assert capture.system == sql_attribute_extractor._SYSTEM


_SQL_ATTRIBUTE_SUGGESTER_SYSTEM = (
    "You are an expert data engineer reviewing SQL expressions to decide which ones "
    "represent reusable business logic worth naming. A SqlAttribute is a named, "
    "reusable SQL expression — a filter, aggregation, or calculation — that captures "
    "a clear business concept and is specific enough to be useful while general "
    "enough to recur."
)


def test_sql_attribute_suggestion_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, sql_attribute_suggester)

    _set_language(monkeypatch, "zh")
    assert (
        sql_attribute_suggester._judge_with_llm(
            "订单", "订单信息", [("status = 'active'", 10.0)]
        )
        == []
    )
    assert capture.system == _expected_zh(
        _SQL_ATTRIBUTE_SUGGESTER_SYSTEM, "sql_attribute"
    )
    assert ol.name_style_hint("sql_attribute") in capture.human
    assert "Title Case" not in capture.human

    capture.calls.clear()
    _set_language(monkeypatch, None)
    sql_attribute_suggester._judge_with_llm(
        "Order", "Order info", [("status = 'active'", 10.0)]
    )
    assert capture.system == _SQL_ATTRIBUTE_SUGGESTER_SYSTEM
    assert "Title Case" in capture.human
    assert "【输出语言" not in capture.system


_BRIDGE_SYSTEM = (
    "You are an expert data engineer defining reusable join patterns for "
    "many-to-many junction (bridge) tables. Bridge tables connect entities through "
    "foreign keys, including self-referential cases where multiple columns point at "
    "the same target table."
)


def test_bridge_table_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, bridge_tables)
    candidate = {
        "schema_name": "public",
        "table_name": "order_product",
        "fk_pairs": [
            {
                "source_column": "order_id",
                "target_schema": "public",
                "target_table": "orders",
                "target_column": "id",
            },
            {
                "source_column": "product_id",
                "target_schema": "public",
                "target_table": "products",
                "target_column": "id",
            },
        ],
    }

    _set_language(monkeypatch, "zh")
    assert bridge_tables._generate_bridge_sql_attribute(candidate) is None
    assert capture.system == _expected_zh(_BRIDGE_SYSTEM, "sql_attribute")
    assert ol.name_style_hint("bridge") in capture.human
    assert "Title Case" not in capture.human

    capture.calls.clear()
    _set_language(monkeypatch, None)
    bridge_tables._generate_bridge_sql_attribute(candidate)
    assert capture.system == _BRIDGE_SYSTEM
    assert "Title Case" in capture.human


def _join_default_row() -> dict[str, object]:
    return {
        "source_table_id": "t1",
        "source_table_name": "orders",
        "source_table_description": "订单",
        "target_table_id": "t2",
        "target_table_name": "customers",
        "target_table_description": "客户",
        "source_column_name": "customer_id",
        "target_column_name": "id",
        "source_column_description": "",
        "target_column_description": "",
        "target_attribute_name": "Customer ID",
    }


def test_semantic_fk_join_default_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, semantic_fk)

    _set_language(monkeypatch, "zh")
    assert (
        semantic_fk._select_join_default_with_llm([_join_default_row()], object())
        is None
    )
    assert capture.system == _expected_zh(
        semantic_fk._JOIN_DEFAULT_SYSTEM_PROMPT, "join_default"
    )

    capture.calls.clear()
    _set_language(monkeypatch, None)
    semantic_fk._select_join_default_with_llm([_join_default_row()], object())
    assert capture.system == semantic_fk._JOIN_DEFAULT_SYSTEM_PROMPT


def test_semantic_fk_meaning_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, semantic_fk)
    monkeypatch.setattr(
        semantic_fk, "fetch_attr_column_contexts", lambda ids, database_name=None: {}
    )

    _set_language(monkeypatch, "zh")
    assert semantic_fk._judge_by_meaning(
        {"table_name": "orders", "name": "customer_id", "description": ""},
        "attr1",
        {"table_name": "customers", "column_name": "id"},
    ) == (False, "no judgement")
    assert capture.system == _expected_zh(semantic_fk._MEANING_SYSTEM_PROMPT, "meaning")

    capture.calls.clear()
    _set_language(monkeypatch, None)
    semantic_fk._judge_by_meaning(
        {"table_name": "orders", "name": "customer_id", "description": ""},
        "attr1",
        {"table_name": "customers", "column_name": "id"},
    )
    assert capture.system == semantic_fk._MEANING_SYSTEM_PROMPT


def test_semantic_fk_containment_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    capture = _install(monkeypatch, semantic_fk)
    col = {
        "name": "customer_id",
        "table_name": "orders",
        "description": "",
        "sample_values": [1],
    }
    hits = [{"metadata": {"id": "c1"}, "text": "customers.id"}]

    _set_language(monkeypatch, "zh")
    assert semantic_fk._llm_pick_hit(col, hits) is None
    assert capture.system == _expected_zh(semantic_fk._SYSTEM_PROMPT, "containment")

    capture.calls.clear()
    _set_language(monkeypatch, None)
    semantic_fk._llm_pick_hit(col, hits)
    assert capture.system == semantic_fk._SYSTEM_PROMPT


def test_semantic_fk_value_prompt_also_gets_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture = _install(monkeypatch, semantic_fk)
    col = {"name": "customer_id", "table_name": "orders", "sample_values": [1]}
    hits = [{"metadata": {"id": "c1"}, "text": "customers.id"}]

    _set_language(monkeypatch, "zh")
    semantic_fk._llm_pick_hit(col, hits, system_prompt=semantic_fk._VALUE_SYSTEM_PROMPT)
    assert capture.system == _expected_zh(
        semantic_fk._VALUE_SYSTEM_PROMPT, "containment"
    )

    capture.calls.clear()
    _set_language(monkeypatch, None)
    semantic_fk._llm_pick_hit(col, hits, system_prompt=semantic_fk._VALUE_SYSTEM_PROMPT)
    assert capture.system == semantic_fk._VALUE_SYSTEM_PROMPT
