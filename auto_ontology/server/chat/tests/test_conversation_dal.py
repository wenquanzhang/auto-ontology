# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Unit tests for shaping persisted messages into safe agent context."""

import json
import uuid
from typing import Any

import pytest

from auto_ontology.server.chat import conversation_dal
from auto_ontology.server.chat.conversation_dal import (
    ConversationAccessError,
    _rows_to_history,
    persist_assistant_result,
    update_message_process,
)


def _row(
    role: str,
    content: str,
    *,
    sql_code: str | None = None,
    sql_response: str | None = None,
) -> dict:
    return {
        "role": role,
        "content": content,
        "sql_code": sql_code,
        "sql_response": sql_response,
    }


def test_history_excludes_results_charts_and_errors() -> None:
    rows = [
        _row("user", "Show revenue"),
        _row(
            "assistant",
            "Revenue query",
            sql_code="SELECT SUM(revenue) FROM sales",
        ),
        _row("assistant", "", sql_response='[{"revenue": 10}]'),
        _row("assistant", "```chart\n{}\n```"),
        _row("user", "Broken request"),
        _row("assistant", "Agent failed: unavailable"),
    ]

    history = _rows_to_history(rows)

    assert len(history) == 1
    assert history[0].question == "Show revenue"
    assert history[0].sql_code == "SELECT SUM(revenue) FROM sales"


def test_history_keeps_only_latest_five_completed_turns() -> None:
    rows = []
    for index in range(7):
        rows.extend(
            [
                _row("user", f"question {index}"),
                _row("assistant", f"answer {index}"),
            ]
        )

    history = _rows_to_history(rows)

    assert [turn.question for turn in history] == [
        "question 2",
        "question 3",
        "question 4",
        "question 5",
        "question 6",
    ]


def test_new_user_message_replaces_unanswered_pending_turn() -> None:
    rows = [
        _row("user", "cancelled question"),
        _row("user", "completed question"),
        _row("assistant", "completed answer"),
    ]

    history = _rows_to_history(rows)

    assert len(history) == 1
    assert history[0].question == "completed question"


def test_one_large_turn_is_bounded() -> None:
    history = _rows_to_history(
        [
            _row("user", "q" * 10_000),
            _row("assistant", "a" * 10_000, sql_code="s" * 10_000),
        ]
    )

    turn = history[0]
    assert len(turn.question) + len(turn.response) + len(turn.sql_code or "") <= 12_000


class _FakeCursor:
    """Records statements; answers the ownership check with a row."""

    def __init__(self, log: list[tuple[str, Any]], *, owned: bool = True) -> None:
        self.log = log
        self.owned = owned

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False

    def execute(self, sql: str, params: Any = None) -> None:
        self.log.append((sql, params))

    def fetchone(self) -> tuple[int] | None:
        return (1,) if self.owned else None


class _FakeConnection:
    def __init__(self, log: list[tuple[str, Any]], *, owned: bool = True) -> None:
        self.log = log
        self.owned = owned

    def __enter__(self) -> "_FakeConnection":
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.log, owned=self.owned)


def _fake_connect(log: list[tuple[str, Any]], *, owned: bool = True) -> Any:
    def connect(*_args: Any, **_kwargs: Any) -> _FakeConnection:
        return _FakeConnection(log, owned=owned)

    return connect


def test_persist_assistant_result_stores_the_process_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log: list[tuple[str, Any]] = []
    monkeypatch.setattr(conversation_dal.psycopg, "connect", _fake_connect(log))
    process = {
        "total_ms": 1200,
        "stages": [
            {
                "key": "understand",
                "label": "Understanding the question",
                "duration_ms": 120,
            }
        ],
    }

    message_id = persist_assistant_result(
        conversation_id=uuid.uuid4(),
        user_id="user-1",
        analytics_id="analytics-1",
        response="42 orders.",
        sql_code="SELECT COUNT(*) FROM orders",
        target_db="open_admin",
        process=process,
    )

    assert uuid.UUID(message_id)
    insert_sql, insert_params = next(
        (sql, params) for sql, params in log if "INSERT INTO" in sql
    )
    assert "process" in insert_sql
    assert "RETURNING id" in insert_sql
    assert insert_params[0] == message_id
    assert insert_params[5] == json.dumps(process)
    assert json.loads(insert_params[5]) == process


def test_persist_assistant_result_stores_null_without_a_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log: list[tuple[str, Any]] = []
    monkeypatch.setattr(conversation_dal.psycopg, "connect", _fake_connect(log))

    persist_assistant_result(
        conversation_id=uuid.uuid4(),
        user_id="user-1",
        analytics_id="analytics-1",
        response="error message",
        sql_code=None,
    )

    insert_sql, insert_params = next(
        (sql, params) for sql, params in log if "INSERT INTO" in sql
    )
    assert "process" in insert_sql
    assert insert_params[5] is None


def test_persist_assistant_result_rejects_a_foreign_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        conversation_dal.psycopg, "connect", _fake_connect(log, owned=False)
    )

    with pytest.raises(ConversationAccessError):
        persist_assistant_result(
            conversation_id=uuid.uuid4(),
            user_id="intruder",
            analytics_id="analytics-1",
            response="nope",
            sql_code=None,
        )

    assert [sql for sql, _ in log if "INSERT INTO" in sql] == []


def test_update_message_process_writes_jsonb(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log: list[tuple[str, Any]] = []
    monkeypatch.setattr(conversation_dal.psycopg, "connect", _fake_connect(log))
    process = {
        "total_ms": 1500,
        "stages": [
            {
                "key": "visualize",
                "label": "Building charts",
                "duration_ms": 300,
            }
        ],
    }

    update_message_process("message-1", process)

    sql, params = log[0]
    assert "UPDATE" in sql and "messages" in sql
    assert "process = %s::jsonb" in sql
    assert params == (json.dumps(process), "message-1")
