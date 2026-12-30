# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""T-010: source-database comments live in ``source_comment``, not ``description``.

``description`` is curated in the UI and produced by semantic compilation; a
re-ingest must never write a source comment over it. These tests pin the two
halves of that rule: connector frames (which name the comment ``description``)
land in ``source_comment``, graph frames (which carry both) keep the curated
``description`` and never copy it into ``source_comment``.
"""

from __future__ import annotations

import pandas as pd
import pytest

from auto_ontology.catalog.constants import Labels
from auto_ontology.catalog.model.schema import Schema, _source_comment_value
from auto_ontology.catalog.normalize import normalize_columns, normalize_tables
from auto_ontology.catalog.store.schemas import (
    _SOURCE_OWNED,
    get_schema_columns,
    get_schema_tables,
)


def _connector_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    tables = pd.DataFrame(
        [
            {
                "table_schema": "raw",
                "table_name": "events",
                "table_type": "BASE TABLE",
                "description": "  事件表  ",
            }
        ]
    )
    columns = pd.DataFrame(
        [
            {
                "table_schema": "raw",
                "table_name": "events",
                "column_name": "id",
                "ordinal_position": 1,
                "data_type": "bigint",
                "is_nullable": True,
                "description": " 主键 ",
            },
            {
                "table_schema": "raw",
                "table_name": "events",
                "column_name": "note",
                "ordinal_position": 2,
                "data_type": "string",
                "is_nullable": True,
                "description": "   ",
            },
        ]
    )
    return tables, columns


def test_connector_comments_are_cleaned_and_exposed_as_source_comment() -> None:
    tables, columns = _connector_frames()

    normalized_tables = normalize_tables(tables)
    normalized_columns = normalize_columns(columns)

    assert normalized_tables.loc[0, "source_comment"] == "事件表"
    assert normalized_columns.loc[0, "source_comment"] == "主键"
    # A blank comment is NULL, not an empty string that would paint over a
    # previously known comment.
    assert pd.isna(normalized_columns.loc[1, "source_comment"])


def test_a_missing_description_column_becomes_no_source_comment() -> None:
    """Connectors that do not report comments must not fail."""
    columns = pd.DataFrame(
        [
            {
                "table_schema": "raw",
                "table_name": "events",
                "column_name": "id",
                "ordinal_position": 1,
                "data_type": "bigint",
                "is_nullable": True,
            }
        ]
    )

    normalized = normalize_columns(columns)

    assert pd.isna(normalized.loc[0, "source_comment"])


def test_reset_props_write_source_comment_and_never_description() -> None:
    """P0-4: creating a new table/column must not write the curated column."""
    tables, columns = _connector_frames()
    schema = Schema(
        db_node=None,
        schema_tables_df=normalize_tables(tables),
        schema_columns_df=normalize_columns(columns),
        schema_name="raw",
    )

    table_props = schema.tables_df.iloc[0]["props"]
    assert table_props["source_comment"] == "事件表"
    assert "description" not in table_props
    column_props = schema.columns_df.reset_index(drop=True).iloc[0]["props"]
    assert column_props["source_comment"] == "主键"
    assert "description" not in column_props


def test_graph_frames_keep_the_curated_description_out_of_source_comment() -> None:
    """The curated description of a stored frame is never copied."""
    tables = pd.DataFrame(
        [
            {
                "database": "db",
                "table_schema": "raw",
                "table_name": "events",
                "table_type": "BASE TABLE",
                "created": None,
                "description": "人工维护的语义描述",
                "source_comment": "源库表注释",
                "id": "t1",
            }
        ]
    )
    columns = pd.DataFrame(
        [
            {
                "table_schema": "raw",
                "table_name": "events",
                "column_name": "id",
                "data_type": "bigint",
                "is_nullable": True,
                "ordinal_position": 1,
                "description": "语义描述",
                "source_comment": "源库列注释",
                "id": "c1",
            }
        ]
    )

    schema = Schema(
        db_node=None,
        schema_tables_df=normalize_tables(tables),
        schema_columns_df=normalize_columns(columns),
        schema_name="raw",
    )

    assert schema.tables_df.iloc[0]["props"]["source_comment"] == "源库表注释"
    assert schema.columns_df.iloc[0]["props"]["source_comment"] == "源库列注释"
    assert "description" not in schema.tables_df.iloc[0]["props"]
    assert "description" not in schema.columns_df.iloc[0]["props"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (pd.NA, None),
        (float("nan"), None),
        ("   ", None),
        ("  注释 ", "注释"),
        ("注释", "注释"),
    ],
)
def test_source_comment_value(value: object, expected: str | None) -> None:
    row = pd.Series({"source_comment": value, "description": "不应被读取"})
    assert _source_comment_value(row) == expected
    # Without a source_comment column (connector frame), description is the
    # place the comment arrives in.
    legacy = pd.Series({"description": value})
    assert _source_comment_value(legacy) == expected


def test_source_owned_props_include_source_comment() -> None:
    assert "source_comment" in _SOURCE_OWNED[Labels.TABLE]
    assert "source_comment" in _SOURCE_OWNED[Labels.COLUMN]
    assert "description" not in _SOURCE_OWNED[Labels.TABLE]
    assert "description" not in _SOURCE_OWNED[Labels.COLUMN]


def test_schema_reads_select_source_comment(monkeypatch) -> None:
    """P0-3: the diff only sees what these queries return."""
    statements: list[str] = []

    class _FakeStore:
        def query_read(self, statement):
            statements.append(str(statement))
            return []

    monkeypatch.setattr(
        "auto_ontology.catalog.store.schemas.store", lambda: _FakeStore()
    )
    get_schema_columns("db", "raw")
    get_schema_tables("db", "raw")

    assert "catalog_column.source_comment" in statements[0]
    assert "catalog_table.source_comment" in statements[1]
