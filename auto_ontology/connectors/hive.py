# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Native Apache Hive connector (HiveServer2 over the Thrift protocol).

The bundled Kyuubi connector speaks the same wire protocol, but assumes Spark's
three-level ``catalog.schema.table`` namespace plus NVIDIA SSA/TLS credentials.
A stock HiveServer2 has only ``schema.table``, usually runs with
``hive.server2.authentication=NONE`` on a plaintext port, and rejects Spark
syntax such as ``SHOW DATABASES IN x`` at parse time.

This connector reuses Kyuubi's transport, session keep-alive and async polling
(that part is protocol-level and works verbatim) and overrides only the
namespace, introspection and identity methods. It is registered under the
``hive`` connection-string scheme.

Connection string
-----------------
::

    hive://USER:PASSWORD@HOST:10000/CONNECTION_NAME?schemas=db1;db2

* ``CONNECTION_NAME`` is the name shown in the Data tree (the connector's
  ``database_name``), not a Hive database. Hive databases become schemas.
* ``schemas`` optionally restricts ingestion to those Hive databases. Separate
  names with ``;`` or ``%2C``: a literal comma is the separator the
  ``CONNECTION_STRINGS`` env var uses between whole connections.
* SASL PLAIN needs a non-empty username/password, but an HS2 with
  authentication=NONE ignores their values, so any pair works.
"""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import parse_qs, quote, unquote, urlparse

import pandas as pd

from auto_ontology.connectors.kyuubi import (
    KyuubiDatabase,
    _DESCRIBE_TERMINATORS,
    _qualified,
    _quoted_identifier,
)

logger = logging.getLogger(__name__)

DEFAULT_PORT = 10000
_VIEW_SCHEMA = ["table_schema", "table_name", "view_definition"]


def _translate(connection_string: str) -> tuple[str, list[str]]:
    """Turn a ``hive://`` URL into the ``kyuubi://`` URL the parent expects."""
    parsed = urlparse(connection_string)
    if parsed.scheme.split("+", 1)[0].lower() != "hive":
        raise ValueError(f"Not a Hive URL: {connection_string}")
    if not parsed.hostname:
        raise ValueError("Hive connection string requires a host")
    name = unquote(parsed.path.lstrip("/"))
    if not name:
        raise ValueError("Hive connection string requires a name in the path")

    schemas: list[str] = []
    for value in parse_qs(parsed.query).get("schemas", []):
        for item in value.replace(";", ",").split(","):
            if item.strip():
                schemas.append(item.strip())

    user = unquote(parsed.username or "hive") or "hive"
    secret = unquote(parsed.password or "hive") or "hive"
    port = parsed.port or DEFAULT_PORT
    # auth=token avoids the SSA token endpoint; ssl=false selects plaintext
    # thrift, which is what a local HiveServer2 listens on.
    kyuubi_url = (
        f"kyuubi://{quote(user, safe='')}:{quote(secret, safe='')}"
        f"@{parsed.hostname}:{port}/{quote(name, safe='')}?auth=token&ssl=false"
    )
    return kyuubi_url, schemas


class HiveDatabase(KyuubiDatabase):
    """SQLDatabase for a native HiveServer2, using two-level identifiers."""

    def __init__(
        self, connection_string: str, schemas: list[str] | None = None
    ) -> None:
        kyuubi_url, url_schemas = _translate(connection_string)
        effective = schemas or url_schemas or None
        super().__init__(kyuubi_url, schemas=effective)
        self._name = unquote(urlparse(connection_string).path.lstrip("/"))
        if effective:
            logger.info("Hive ingestion restricted to schemas: %s", sorted(effective))

    @property
    def dialect(self) -> str:
        return "hive"

    @property
    def database_name(self) -> str:
        return self._name

    def qualify(self, schema: Optional[str], table: str) -> str:
        if not schema:
            raise ValueError(f"Hive requires a schema to qualify {table!r}")
        return _qualified(schema, table)

    def _relation_ref(self, schema: str, table: str) -> str:
        """Hive names are two-level: ``schema.table`` (no catalog prefix)."""
        return _qualified(schema, table)

    def get_schemas(self) -> list[str]:
        frame = self.execute("SHOW DATABASES")
        return [] if frame.empty else [str(n) for n in frame.iloc[:, 0].tolist()]

    def ping(self) -> None:
        self.execute("SHOW DATABASES")

    def _table_names(self, schema: str) -> list[str]:
        try:
            frame = self.execute(f"SHOW TABLES IN {_quoted_identifier(schema)}")
        except Exception:
            logger.exception("Failed to list Hive tables in %s", schema)
            return []
        # Hive returns a single ``tab_name`` column, not Spark's
        # (namespace, tableName, isTemporary) triple.
        return [] if frame.empty else [str(n) for n in frame.iloc[:, 0].tolist()]

    def _view_names(self, schema: str) -> set[str]:
        try:
            frame = self.execute(f"SHOW VIEWS IN {_quoted_identifier(schema)}")
        except Exception:
            logger.debug("SHOW VIEWS unsupported in %s", schema, exc_info=True)
            return set()
        return set() if frame.empty else {str(n) for n in frame.iloc[:, 0].tolist()}

    def _describe(self, schema: str, table: str) -> list[tuple[str, str, str]]:
        try:
            # Hive's grammar is DESCRIBE [FORMATTED] db.table; "DESCRIBE
            # TABLE ..." is Spark SQL and raises a ParseException on HS2.
            frame = self.execute(f"DESCRIBE {self._relation_ref(schema, table)}")
        except Exception as exc:
            reason = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
            logger.warning(
                "Cannot describe Hive table %s.%s, skipping it: %s",
                schema,
                table,
                reason[:300],
            )
            return []
        if frame.empty:
            return []
        columns: list[tuple[str, str, str]] = []
        for record in frame.itertuples(index=False):
            values = list(record)
            name = str(values[0] or "").strip()
            # DESCRIBE appends partition / detailed-information sections.
            if name.startswith(_DESCRIBE_TERMINATORS[0]) or not name:
                break
            data_type = str(values[1] or "").strip() if len(values) > 1 else ""
            comment = ""
            if len(values) > 2 and not pd.isna(values[2]):
                comment = str(values[2]).strip()
            columns.append((name, data_type, comment))
        return columns

    def get_views(self) -> pd.DataFrame:
        rows: list[dict[str, str]] = []
        for schema, views in self._introspect()[2].items():
            for view in sorted(views):
                definition = ""
                try:
                    frame = self.execute(
                        f"SHOW CREATE TABLE {_qualified(schema, view)}"
                    )
                    if not frame.empty:
                        # Hive emits SHOW CREATE TABLE as one row per line.
                        definition = "\n".join(
                            str(value) for value in frame.iloc[:, 0].tolist()
                        )
                except Exception:
                    logger.exception(
                        "Failed to read Hive view definition for %s.%s", schema, view
                    )
                rows.append(
                    {
                        "table_schema": schema,
                        "table_name": view,
                        "view_definition": definition,
                    }
                )
        if not rows:
            return pd.DataFrame(columns=_VIEW_SCHEMA)
        return pd.DataFrame(rows)
