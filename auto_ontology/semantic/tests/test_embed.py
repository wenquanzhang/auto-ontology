# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for the pure helpers in auto_ontology.semantic.embed."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from auto_ontology.semantic import embed as embed_mod
from auto_ontology.semantic.embed import (
    SemanticEmbedder,
    _build_rows,
    _format_sample_values,
    build_semantic_embedder,
    embed_all_semantic_nodes,
)
from auto_ontology.utils.embedding import EmbedParams


def test_format_sample_values_handles_legacy_json_string_and_native_list() -> None:
    # Legacy Column nodes still store sample_values as a JSON string.
    assert _format_sample_values('["a", "b"]') == " Sample values: a, b."
    # Current writers store a native list.
    assert _format_sample_values(["a", "b"]) == " Sample values: a, b."


def test_format_sample_values_filters_long_values_and_handles_empty() -> None:
    long_value = "x" * 201
    assert _format_sample_values([long_value, "ok"]) == " Sample values: ok."
    pool = "NPA-us-west-2-gb40-reserved-pool"
    assert _format_sample_values([pool]) == f" Sample values: {pool}."
    assert _format_sample_values(None) == ""
    assert _format_sample_values([]) == ""
    assert _format_sample_values(["a", None, "b"]) == " Sample values: a, b."
    assert _format_sample_values('["a", null, "b"]') == " Sample values: a, b."


def _attr_text(**attr: object) -> str:
    base = {"id": "a1", "name": "Total", "term_name": "Order", "source_column": "t"}
    (row,) = _build_rows("shop", {}, [{**base, **attr}])
    return row["text"]


def test_the_columns_description_is_embedded_not_the_attributes() -> None:
    text = _attr_text(
        description="The long attribute description",
        column_description="Order total",
        sample_values="[10, 20]",
    )

    assert (
        text
        == "ColumnAttribute: Total of Term Order. Order total Sample values: 10, 20."
    )


def test_the_family_is_named_after_the_term() -> None:
    (row,) = _build_rows(
        "shop",
        {"synonyms": ["Purchase"]},
        [
            {
                "id": "a1",
                "name": "Total",
                "term_name": "Order",
                "column_description": "Order total",
                "family_prefix": "NEW_",
            }
        ],
    )

    assert row["text"] == (
        "ColumnAttribute: Total of Term Order (Purchase), family NEW_. Order total"
    )


def test_an_undocumented_column_embeds_its_name_and_samples() -> None:
    assert _attr_text(sample_values='["a"]') == (
        "ColumnAttribute: Total of Term Order.  Sample values: a."
    )


def test_build_semantic_embedder_uses_shared_embed_params(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    params = EmbedParams(
        model_name="text-embedding-v4",
        embed_invoke_url="https://dashscope.example/v1",
        api_key="test-key",
        dimensions=2048,
    )
    vdb = object()
    monkeypatch.setattr(embed_mod, "get_embed_params", lambda: params)
    monkeypatch.setattr(embed_mod, "get_semantic_vdb", lambda: vdb)

    embedder = build_semantic_embedder("shop")

    assert embedder is not None
    assert embedder.database_name == "shop"
    assert embedder.embed_params is params
    assert embedder.embed_params.dimensions == 2048
    assert embedder.vdb is vdb


def test_build_semantic_embedder_is_disabled_without_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        embed_mod,
        "get_embed_params",
        lambda: EmbedParams(
            model_name="text-embedding-v4",
            embed_invoke_url="https://dashscope.example/v1",
            api_key="",
            dimensions=2048,
        ),
    )
    monkeypatch.setattr(embed_mod, "get_semantic_vdb", pytest.fail)

    assert build_semantic_embedder("shop") is None


class _FakeDataFrame:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows
        self.empty = not rows

    def to_dict(self, orient: str) -> list[dict]:
        assert orient == "records"
        return self._rows


def test_embed_all_is_scoped_to_the_embedder_database_and_upserts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    terms = [
        {
            "id": "t1",
            "name": "Order",
            "description": "An order",
            "synonyms": [],
            "schema_names": ["sales"],
        },
        {
            "id": "t2",
            "name": "Customer",
            "description": "A customer",
            "synonyms": [],
            "schema_names": ["sales"],
        },
    ]
    attrs = [
        {
            "id": "a1",
            "name": "Total",
            "term_name": "Order",
            "source_column": "total",
            "column_description": "Order total",
            "table_id": "tbl1",
            "table_name": "orders",
            "schema_name": "sales",
        }
    ]
    calls: dict[str, object] = {}

    def fake_fetch(*, database_name: str | None = None):
        calls["database_name"] = database_name
        return terms, attrs

    def fake_batch(rows, params):
        calls["batch_rows"] = rows
        return _FakeDataFrame(
            [
                {
                    **row,
                    "metadata": {**row["metadata"], "embedding": [0.1] * 4},
                }
                for row in rows
            ]
        )

    def fake_write(vdb, rows, *, upsert: bool = False):
        calls["write"] = (vdb, rows, upsert)
        return 7

    monkeypatch.setattr(
        "auto_ontology.dal.terms.fetch_all_terms_and_attributes", fake_fetch
    )
    monkeypatch.setattr(embed_mod, "batch_embed", fake_batch)
    monkeypatch.setattr(embed_mod, "write_embedded_rows", fake_write)
    embedder = SemanticEmbedder(
        database_name="shop",
        embed_params=EmbedParams(
            model_name="m", embed_invoke_url="https://example/v1", api_key="k"
        ),
        vdb=MagicMock(),
    )

    written = embed_all_semantic_nodes(embedder)

    assert calls["database_name"] == "shop"
    # One Term row per term plus one attribute row for Order.
    assert len(calls["batch_rows"]) == 3
    assert calls["batch_rows"][0]["metadata"]["database_name"] == "shop"
    vdb, rows, upsert = calls["write"]
    assert vdb is embedder.vdb
    assert len(rows) == 3
    assert upsert is True
    # The count reported is what the VDB wrote, not the pre-write row count.
    assert written == 7
