# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""T-008: the ReAct loop records tool/step durations into the process trace."""

import pytest

from auto_ontology.retrieval.text_to_sql.process import ProcessTrace
from auto_ontology.retrieval.text_to_sql.react import loop, prompts
from auto_ontology.retrieval.text_to_sql.react import run_sql as run_sql_module
from auto_ontology.retrieval.text_to_sql.react.context import ToolContext
from auto_ontology.retrieval.text_to_sql.tests.react_fakes import (
    SHOP_CATALOG,
    SHOP_SCRIPT,
    FakeCatalog,
    SQLiteConnector,
    show_shop_tables,
)


def _timed_ctx() -> ToolContext:
    ctx = ToolContext(connectors=[])
    ctx.process = ProcessTrace()
    return ctx


def test_dispatch_records_retrieve_time(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _timed_ctx()
    monkeypatch.setattr(loop, "_retrieve", lambda *_a, **_k: "TABLE orders")

    text, submission = loop._dispatch(
        ctx, prompts.ToolName.RETRIEVE, {"query": "orders"}, [prompts.ToolName.RETRIEVE]
    )

    assert (text, submission) == ("TABLE orders", None)
    assert ctx.process.retrieve_ns > 0
    assert ctx.process.other_tool_ns == 0


def test_dispatch_records_submit_time(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _timed_ctx()
    submission = loop.Submission(
        sql="SELECT 1", response="one", assumptions="", db_response=None
    )
    monkeypatch.setattr(loop, "submit", lambda _ctx, **_kw: ("checked", submission))
    monkeypatch.setattr(loop, "_graded", lambda *_a, **_k: ("graded", submission))

    text, result = loop._dispatch(
        ctx,
        prompts.ToolName.SUBMIT,
        {"sql": "SELECT 1", "response": "one"},
        [prompts.ToolName.SUBMIT],
    )

    assert text == "graded"
    assert result is submission
    assert ctx.process.submit_ns > 0
    assert ctx.process.run_sql_ns == 0


def test_dispatch_records_submit_time_for_a_final_run_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the submit tool, ``run_sql(final=true)`` is the answer path."""

    ctx = _timed_ctx()
    submission = loop.Submission(
        sql="SELECT 1", response="one", assumptions="", db_response=None
    )
    monkeypatch.setattr(loop.config, "submit_tool_enabled", lambda: False)
    monkeypatch.setattr(loop, "submit", lambda _ctx, **_kw: ("checked", submission))
    monkeypatch.setattr(loop, "_graded", lambda *_a, **_k: ("graded", submission))

    text, result = loop._dispatch(
        ctx,
        prompts.ToolName.RUN_SQL,
        {"sql": "SELECT 1", "final": True},
        [prompts.ToolName.RUN_SQL],
    )

    assert text == "graded"
    assert result is submission
    assert ctx.process.submit_ns > 0
    assert ctx.process.run_sql_ns == 0


def test_dispatch_records_run_sql_time(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _timed_ctx()

    def _ran(_ctx, sql: str) -> str:
        _ctx.sql_runs += 1
        return "rows"

    monkeypatch.setattr(loop, "run_sql", _ran)

    text, submission = loop._dispatch(
        ctx, prompts.ToolName.RUN_SQL, {"sql": "SELECT 1"}, [prompts.ToolName.RUN_SQL]
    )

    assert (text, submission) == ("rows", None)
    assert ctx.process.run_sql_ns > 0
    assert ctx.process.retrieve_ns == 0


def test_dispatch_does_not_count_a_refused_run_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A run_sql refused before execution is tool overhead, not "execute"."""

    ctx = _timed_ctx()
    monkeypatch.setattr(loop, "run_sql", lambda _ctx, sql: "Error: sql is empty.")

    text, submission = loop._dispatch(
        ctx, prompts.ToolName.RUN_SQL, {"sql": ""}, [prompts.ToolName.RUN_SQL]
    )

    assert text == "Error: sql is empty."
    assert submission is None
    assert ctx.process.run_sql_ns == 0
    assert ctx.process.other_tool_ns > 0
    assert "execute" not in [s["key"] for s in ctx.process.stages()]


def test_dispatch_records_a_prose_submit_as_other(monkeypatch: pytest.MonkeyPatch) -> None:
    """An information answer is submitted with no SQL: no validate stage."""

    ctx = _timed_ctx()
    submission = loop.Submission("", "an answer", "", None)
    monkeypatch.setattr(loop, "submit", lambda _ctx, **_kw: ("Accepted.", submission))
    monkeypatch.setattr(loop, "_graded", lambda *_a, **_k: ("graded", submission))

    text, result = loop._dispatch(
        ctx,
        prompts.ToolName.SUBMIT,
        {"response": "an answer"},
        [prompts.ToolName.SUBMIT],
    )

    assert text == "graded"
    assert result is submission
    assert ctx.process.submit_ns == 0
    assert ctx.process.other_tool_ns > 0
    keys = [s["key"] for s in ctx.process.stages()]
    assert "validate" not in keys
    assert "execute" not in keys


def test_dispatch_records_other_tools_and_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _timed_ctx()

    def _boom(*_a, **_k):
        raise RuntimeError("catalog down")

    monkeypatch.setattr(loop, "_retrieve", _boom)

    text, submission = loop._dispatch(
        ctx, prompts.ToolName.RETRIEVE, {"query": "orders"}, [prompts.ToolName.RETRIEVE]
    )

    assert "catalog down" in text
    assert submission is None
    assert ctx.process.retrieve_ns > 0


def test_real_submit_times_the_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    catalog = FakeCatalog(SHOP_CATALOG)
    monkeypatch.setattr(run_sql_module, "catalog_for", lambda *_: catalog)
    ctx = show_shop_tables(ToolContext(connectors=[SQLiteConnector(SHOP_SCRIPT)]))
    ctx.process = ProcessTrace()

    observation, submission = loop._dispatch(
        ctx,
        prompts.ToolName.SUBMIT,
        {"sql": "SELECT COUNT(*) AS n FROM orders", "response": "the order count"},
        [prompts.ToolName.SUBMIT],
    )

    assert submission is not None, observation
    assert ctx.process.submit_ns > 0
    assert 0 < ctx.process.submit_execute_ns <= ctx.process.submit_ns
