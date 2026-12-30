# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""T-010 connector tests: source table/column comments reach ``description``.

Kyuubi/Spark and Hive both report column comments in the third DESCRIBE column
and the table comment in ``SHOW CREATE TABLE``; MySQL reports both in
``information_schema``. The frames keep the connector-level name
``description`` — :mod:`auto_ontology.catalog.normalize` renames it to
``source_comment`` before it reaches the graph.
"""

from __future__ import annotations

import pandas as pd

from auto_ontology.connectors.hive import HiveDatabase
from auto_ontology.connectors.kyuubi import (
    KyuubiDatabase,
    _ddl_text,
    _top_level_table_comment,
    _unescape_ddl_literal,
)


def _kyuubi() -> KyuubiDatabase:
    return KyuubiDatabase(
        "kyuubi://user:secret@host:10000?catalog=nvdp&auth=token&ssl=false"
    )


def _stub_execute(db, responses: dict[str, pd.DataFrame]) -> list[str]:
    issued: list[str] = []

    def fake_execute(sql: str, parameters=None) -> pd.DataFrame:
        issued.append(sql)
        for fragment, frame in responses.items():
            if fragment in sql:
                return frame
        return pd.DataFrame()

    db.execute = fake_execute  # type: ignore[method-assign]
    return issued


# ----------------------------------------------------------------------
# DDL comment parsing
# ----------------------------------------------------------------------


def test_top_level_table_comment_basic() -> None:
    ddl = "CREATE TABLE `t` (\n  `id` bigint COMMENT '编号',\n  `name` string COMMENT '名称'\n)\nCOMMENT '订单表'"
    assert _top_level_table_comment(ddl) == "订单表"


def test_top_level_table_comment_ignores_column_comment_with_parentheses() -> None:
    """A column comment containing ')' must not be taken for the table comment."""
    ddl = (
        "CREATE TABLE t (a string COMMENT '字段(含括号)描述', b int) "
        "COMMENT '统计表（含括号）' PARTITIONED BY (dt string)"
    )
    assert _top_level_table_comment(ddl) == "统计表（含括号）"


def test_top_level_table_comment_without_table_comment_returns_none() -> None:
    ddl = "CREATE TABLE t (a string COMMENT '列注释') PARTITIONED BY (dt string)"
    assert _top_level_table_comment(ddl) is None


def test_top_level_table_comment_unescapes_quotes() -> None:
    """Hive writes an apostrophe inside a COMMENT as a doubled quote."""
    ddl = "CREATE TABLE t (a string COMMENT 'x') COMMENT '客户''订单''表'"
    assert _top_level_table_comment(ddl) == "客户'订单'表"


def test_top_level_table_comment_empty_literal_is_none() -> None:
    assert _top_level_table_comment("CREATE TABLE t (a string) COMMENT ''") is None


def test_unescape_ddl_literal_handles_backslash_and_doubled_quote() -> None:
    assert _unescape_ddl_literal(r"it\'s", "'") == "it's"
    assert _unescape_ddl_literal("it''s", "'") == "it's"


def test_ddl_text_joins_one_row_per_line_hive_output() -> None:
    """Hive emits SHOW CREATE TABLE as one row per DDL line."""
    frame = pd.DataFrame(
        {
            "createtab_stmt": [
                "CREATE TABLE `t`(",
                "  `id` bigint COMMENT '编号')",
                "COMMENT '订单表'",
                "PARTITIONED BY (dt string)",
            ]
        }
    )
    ddl = _ddl_text(frame)
    assert "订单表" in ddl
    assert _top_level_table_comment(ddl) == "订单表"


# ----------------------------------------------------------------------
# Kyuubi
# ----------------------------------------------------------------------


def test_kyuubi_columns_carry_describe_comment() -> None:
    db = _kyuubi()
    _stub_execute(
        db,
        {
            "SHOW DATABASES": pd.DataFrame({"namespace": ["raw"]}),
            "SHOW TABLES": pd.DataFrame({"namespace": ["raw"], "tableName": ["t"]}),
            "SHOW VIEWS": pd.DataFrame(),
            "DESCRIBE TABLE": pd.DataFrame(
                {
                    "col_name": ["id", "name", ""],
                    "data_type": ["bigint", "string", ""],
                    "comment": ["编号", "名称", ""],
                }
            ),
            "SHOW CREATE TABLE": pd.DataFrame(
                {"createtab_stmt": ["CREATE TABLE `nvdp`.`raw`.`t` (`id` bigint) COMMENT '订单表'"]}
            ),
        },
    )

    columns = db.get_columns()
    tables = db.get_tables()

    assert list(columns["description"]) == ["编号", "名称"]
    assert list(tables["description"]) == ["订单表"]


def test_kyuubi_describe_without_comment_column_keeps_two_column_output() -> None:
    """A DESCRIBE that returns only name/type (older engine) still works."""
    db = _kyuubi()
    _stub_execute(
        db,
        {
            "SHOW DATABASES": pd.DataFrame({"namespace": ["raw"]}),
            "SHOW TABLES": pd.DataFrame({"namespace": ["raw"], "tableName": ["t"]}),
            "SHOW VIEWS": pd.DataFrame(),
            "DESCRIBE TABLE": pd.DataFrame(
                {"col_name": ["id"], "data_type": ["bigint"]}
            ),
            "SHOW CREATE TABLE": pd.DataFrame(),
        },
    )

    columns = db.get_columns()

    assert list(columns["column_name"]) == ["id"]
    assert list(columns["description"]) == [""]


def test_kyuubi_missing_table_comment_degrades_to_empty_description() -> None:
    db = _kyuubi()
    _stub_execute(
        db,
        {
            "SHOW DATABASES": pd.DataFrame({"namespace": ["raw"]}),
            "SHOW TABLES": pd.DataFrame({"namespace": ["raw"], "tableName": ["t"]}),
            "SHOW VIEWS": pd.DataFrame(),
            "DESCRIBE TABLE": pd.DataFrame(
                {"col_name": ["id"], "data_type": ["bigint"], "comment": [""]}
            ),
            "SHOW CREATE TABLE": pd.DataFrame(
                {"createtab_stmt": ["CREATE TABLE `nvdp`.`raw`.`t` (`id` bigint)"]}
            ),
        },
    )

    assert list(db.get_tables()["description"]) == [""]


# ----------------------------------------------------------------------
# Hive
# ----------------------------------------------------------------------


def _hive() -> HiveDatabase:
    return HiveDatabase("hive://hive:hive@host:10000/conn?schemas=raw")


def test_hive_describe_reads_comment_and_uses_two_part_name() -> None:
    db = _hive()
    issued = _stub_execute(
        db,
        {
            "SHOW DATABASES": pd.DataFrame({"database_name": ["raw"]}),
            "SHOW TABLES IN": pd.DataFrame({"tab_name": ["t"]}),
            "SHOW VIEWS IN": pd.DataFrame(),
            "DESCRIBE ": pd.DataFrame(
                {
                    "col_name": ["id", "name", "# Partition Information", "dt"],
                    "data_type": ["bigint", "string", "", "string"],
                    "comment": ["编号", "名称", "", ""],
                }
            ),
            "SHOW CREATE TABLE": pd.DataFrame(),
        },
    )

    columns = db.get_columns()

    assert list(columns["column_name"]) == ["id", "name"]
    assert list(columns["description"]) == ["编号", "名称"]
    assert "DESCRIBE `raw`.`t`" in issued
    assert not any("`conn`" in sql for sql in issued)


def test_hive_table_comment_comes_from_show_create_table() -> None:
    db = _hive()
    _stub_execute(
        db,
        {
            "SHOW DATABASES": pd.DataFrame({"database_name": ["raw"]}),
            "SHOW TABLES IN": pd.DataFrame({"tab_name": ["t"]}),
            "SHOW VIEWS IN": pd.DataFrame(),
            "DESCRIBE ": pd.DataFrame(
                {"col_name": ["id"], "data_type": ["bigint"], "comment": [""]}
            ),
            "SHOW CREATE TABLE": pd.DataFrame(
                {
                    "createtab_stmt": [
                        "CREATE TABLE `t`(",
                        "  `id` bigint COMMENT '编号')",
                        "COMMENT '订单表'",
                        "PARTITIONED BY (dt string)",
                    ]
                }
            ),
        },
    )

    assert list(db.get_tables()["description"]) == ["订单表"]
