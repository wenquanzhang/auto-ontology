# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""T-009: "只写SQL，不用查数据" -- the SQL is validated and returned, never run."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from auto_ontology.retrieval.text_to_sql.react import agent as agent_module
from auto_ontology.retrieval.text_to_sql.react import config, loop, prompts
from auto_ontology.retrieval.text_to_sql.react import run_sql as run_sql_module
from auto_ontology.retrieval.text_to_sql.react import siblings
from auto_ontology.retrieval.text_to_sql.react.context import ToolContext
from auto_ontology.retrieval.text_to_sql.react.loop import EpisodeResult, Submission
from auto_ontology.retrieval.text_to_sql.react.mode import EpisodeMode
from auto_ontology.retrieval.text_to_sql.sql_only import (
    detect_sql_only,
    effective_sql_only,
)
from auto_ontology.retrieval.text_to_sql.tests.react_fakes import (
    SHOP_CATALOG,
    SHOP_SCRIPT,
    FakeCatalog,
    ScriptedModel,
    SQLiteConnector,
    call,
    show_shop_tables,
)

FINAL_SQL = (
    "SELECT SUM(o.amount - o.discount) FROM orders o "
    "JOIN customers c ON c.customer_id = o.cust_ref WHERE c.status = 'ACTIVE'"
)


# --- detection -------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "帮我搜索下好会花产品近半年的逾期情况，只写SQL，不用查数据",
        "只提供SQL即可",
        "不要执行，把SQL给我",
        "只写查询语句，不用查",
        "只输出查询脚本，不要运行",
        "写个SQL就行",
        "give me the SQL only",
        "don't run it, just write the SQL",
        "only provide the sql",
        "write only the SQL for active customers",
        "SQL only, please: active customers by revenue",
        "I only need the query, don't execute it",
    ],
)
def test_detects_explicit_sql_only_requests(question: str) -> None:
    assert detect_sql_only(question)


@pytest.mark.parametrize(
    "question",
    [
        "帮我查一下上月逾期金额",
        "查询近半年放款金额",
        "看看这段SQL为什么报错",
        "How many orders are there?",
        "Show me the top 10 customers by revenue",
        "只想知道有哪些表",
        "",
        "   ",
    ],
)
def test_ordinary_questions_are_not_sql_only(question: str) -> None:
    assert not detect_sql_only(question)


def test_a_question_about_running_is_not_a_request_to_skip_it() -> None:
    assert not detect_sql_only("为什么不要执行这个 SQL")
    assert not detect_sql_only("Why don't you run this sql?")


def test_explicit_parameter_overrides_the_wording() -> None:
    assert effective_sql_only("帮我查一下上月逾期金额", None, True)
    assert not effective_sql_only("只写SQL，不用查数据", None, False)
    assert effective_sql_only("只写SQL", None)
    assert not effective_sql_only("帮我查一下", None)


def test_follow_up_wording_is_seen_after_the_rewrite() -> None:
    # "同上" alone does not say SQL-only; the resolved question does.
    assert effective_sql_only("同上，只写SQL", "统计上月逾期金额，只写SQL")
    assert not effective_sql_only("同上", "统计上月逾期金额")


# --- prompts / tool lists --------------------------------------------------


def _names(tools: list[dict]) -> list[str]:
    return [t["function"]["name"] for t in tools]


def test_sql_only_tools_have_no_execution_and_no_prose_channel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "grep_enabled", lambda: False)
    tools = prompts.tools_for(EpisodeMode.SQL, sql_only=True)
    names = _names(tools)

    assert "retrieve" in names
    assert "submit" in names
    for banned in ("run_sql", "predict", "ask_user"):
        assert banned not in names


def test_sql_only_offers_submit_even_when_the_submit_tool_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "submit_tool_enabled", lambda: False)
    names = _names(prompts.tools_for(EpisodeMode.SQL, sql_only=True))
    assert "submit" in names
    assert "run_sql" not in names


def test_last_turn_in_sql_only_offers_only_submit() -> None:
    names = _names(
        prompts.tools_for(EpisodeMode.SQL, last_turn=True, sql_only=True)
    )
    assert names == ["submit"]


def test_sql_only_prompts_never_name_the_run_tool() -> None:
    tools = prompts.tools_for(EpisodeMode.SQL, sql_only=True)
    assert "run_sql" not in _names(tools)

    texts = [
        prompts.system_prompt_for(EpisodeMode.SQL, "sqlite", sql_only=True),
        prompts.system_prompt_for(EpisodeMode.AUTO, "sqlite", sql_only=True),
        prompts.last_call_for(EpisodeMode.SQL, sql_only=True),
        prompts.no_queries_left_for(sql_only=True),
        prompts.nudge_for(EpisodeMode.SQL, sql_only=True),
        prompts.out_of_calls_for(EpisodeMode.SQL, sql_only=True),
    ]
    for text in texts:
        assert "run_sql" not in text
        lowered = text.lower()
        assert "submit" in lowered
        assert (
            "not executed" in lowered
            or "not be executed" in lowered
            or "do not run" in lowered
        )


def test_sql_only_system_prompt_still_carries_the_sql_rules() -> None:
    plain = prompts.system_prompt_for(EpisodeMode.SQL, "sqlite")
    sql_only = prompts.system_prompt_for(EpisodeMode.SQL, "sqlite", sql_only=True)
    assert "SQL-ONLY REQUEST" in sql_only
    assert "You answer a question about a database by writing one sqlite SQL query." in sql_only
    assert "Return exactly the requested output fields and no others." in sql_only
    assert "sqlite" in sql_only
    assert "SQL-ONLY REQUEST" not in plain
    # The run tool's line is replaced, not just supplemented.
    assert "check a query against the catalog and run it" not in sql_only
    # Default behaviour is unchanged: the run tool and its submit lines remain.
    assert "run_sql" in plain
    assert prompts.system_prompt_for(EpisodeMode.SQL, "sqlite") == plain


# --- the ReAct gates -------------------------------------------------------


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> ToolContext:
    catalog = FakeCatalog(SHOP_CATALOG)
    monkeypatch.setattr(run_sql_module, "catalog_for", lambda *_: catalog)
    monkeypatch.setattr(
        loop,
        "retrieve",
        lambda _ctx, query, kinds=None: f"TABLE orders (for {query})",
    )
    monkeypatch.setattr(
        loop, "information", lambda _ctx, query, kinds=None: f"TERM {query}"
    )
    return show_shop_tables(ToolContext(connectors=[SQLiteConnector(SHOP_SCRIPT)]))


def test_submit_validates_and_returns_the_sql_without_running_it(
    ctx: ToolContext,
) -> None:
    connector = ctx.connectors[0]
    ctx.sql_only = True

    text, submission = loop.submit(ctx, sql=FINAL_SQL, response="按活跃客户汇总", assumptions="")

    assert isinstance(submission, Submission)
    assert submission.executed is False
    assert submission.sql == FINAL_SQL
    assert submission.db_response is None
    assert text == (
        "Accepted (SQL only): the SQL will be returned to the user and is NOT executed."
    )
    assert connector.executed == []  # type: ignore[attr-defined]
    assert ctx.submitted_database == "shop"
    assert isinstance(ctx.evidence_conflicts_applied, list)


def test_empty_sql_is_refused_in_sql_only_mode(ctx: ToolContext) -> None:
    ctx.sql_only = True
    ctx.information_retrieved = True  # would accept a prose answer normally

    text, submission = loop.submit(ctx, sql="", response="a prose answer")

    assert submission is None
    assert "SQL-only mode needs a non-empty SQL" in text


def test_run_sql_is_refused_and_does_not_execute(ctx: ToolContext) -> None:
    connector = ctx.connectors[0]
    ctx.sql_only = True

    text = run_sql_module.run_sql(ctx, FINAL_SQL)

    assert text.startswith("SQL-only mode")
    assert connector.executed == []  # type: ignore[attr-defined]

    text, submission = loop._dispatch(
        ctx, prompts.ToolName.RUN_SQL, {"sql": FINAL_SQL}, []
    )
    assert submission is None
    assert text.startswith("SQL-only mode")
    assert connector.executed == []  # type: ignore[attr-defined]


def test_sibling_row_counts_are_off_in_sql_only_mode(ctx: ToolContext) -> None:
    ctx.sql_only = True
    assert siblings.sibling_lines(ctx, [{"id": "t1", "name": "orders"}]) == []


def test_an_episode_submits_the_sql_and_runs_nothing(ctx: ToolContext) -> None:
    connector = ctx.connectors[0]
    ctx.sql_only = True
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    call("submit", "c1", sql=FINAL_SQL, response="按活跃客户汇总"),
                ],
            )
        ]
    )

    result = loop.run_episode(model, ctx, "只写SQL，不用查数据")

    assert result.reason == "submitted"
    assert result.submission is not None
    assert result.submission.executed is False
    assert result.submission.db_response is None
    assert connector.executed == []  # type: ignore[attr-defined]
    # The model was only offered the SQL-only tool set on its one turn.
    assert model.bound_tool_names == [
        _names(prompts.tools_for(EpisodeMode.SQL, sql_only=True))
    ]
    # And it was told, up front, that the query would not be executed.
    assert any(
        getattr(message, "content", "") and "SQL-ONLY REQUEST" in str(message.content)
        for message in model.seen[0]
    )


def test_a_model_that_only_calls_run_sql_gets_no_answer(ctx: ToolContext) -> None:
    connector = ctx.connectors[0]
    ctx.sql_only = True
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[call("run_sql", "c1", sql=FINAL_SQL)],
            ),
            AIMessage(content="done"),
            AIMessage(content="done"),
            AIMessage(content="done"),
        ]
    )

    result = loop.run_episode(model, ctx, "只写SQL，不用查数据")

    assert result.submission is None
    assert connector.executed == []  # type: ignore[attr-defined]


# --- the agent hands back SQL without rows ---------------------------------


def _agent_state() -> dict:
    return {
        "initial_question": "只写SQL：活跃客户贡献了多少收入，不用查数据",
        "evidence": "",
        "llm": SimpleNamespace(),
        "connectors": [SimpleNamespace(database_name="shop", dialect="sqlite")],
        "semantic_retriever": object(),
        "path_state": {"target_db": "shop"},
        "sql_only": True,
    }


def test_agent_turns_an_unexecuted_submission_into_a_valid_sql_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    def episode(_llm: object, ctx: ToolContext, **_kwargs: object) -> EpisodeResult:
        seen["sql_only"] = ctx.sql_only
        ctx.submitted_database = "shop"
        submission = Submission(
            FINAL_SQL, "按活跃客户汇总收入。", "以 customers.status 判断活跃。", None, False,
            executed=False,
        )
        return EpisodeResult(submission, "submitted", 1, [])

    monkeypatch.setattr(agent_module, "run_episode", episode)

    state = _agent_state()
    out = agent_module.ReactSQLAgent().execute(state)

    assert seen["sql_only"] is True
    assert out["decision"] == "valid_sql"
    path_state = out["path_state"]
    assert path_state["sql_code"] == FINAL_SQL
    assert path_state["sql_response_from_db"] is None
    assert path_state["target_db"] == "shop"
    assert path_state["sql_only"] is True
    assert path_state["sql_generation_result"].response == "按活跃客户汇总收入。"
    assert "custom_analyses_used" in path_state

    from auto_ontology.retrieval.text_to_sql.agents.response import ResponseAgent

    final = ResponseAgent().execute(
        {**state, "messages": [], "path_state": path_state}
    )["path_state"]["final_response"]
    assert final["sql_code"] == FINAL_SQL
    assert final["sql_response_from_db"] is None
    assert final["response"] == "按活跃客户汇总收入。"
