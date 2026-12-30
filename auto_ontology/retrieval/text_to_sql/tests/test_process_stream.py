# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""T-008: ``stream_agent_response`` attaches the process trace to its result."""

import importlib
import time
from types import ModuleType
from typing import Any, Iterator, cast

import pytest

from auto_ontology.retrieval.text_to_sql.state import TextToSQLPayload
from auto_ontology.utils import llm_invoke


@pytest.fixture(name="main")
def main_fixture(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Import the entry point without a configured LLM (see test_stream_sql_events)."""

    monkeypatch.setattr(llm_invoke, "get_llm_client", lambda **_kwargs: None)
    monkeypatch.setattr(
        llm_invoke, "get_non_reasoning_llm_client", lambda **_kwargs: None
    )
    return importlib.import_module("auto_ontology.retrieval.text_to_sql.main")


def _answer_step(sql: str = "SELECT 1") -> dict[str, Any]:
    return {
        "react_sql_agent": {
            "path_state": {"sql_code": sql},
            "decision": "valid_sql",
        }
    }


def _stream_items(steps: list[dict[str, Any]]) -> Iterator[tuple[str, str, Any]]:
    for step in steps:
        for step_name, output in step.items():
            yield ("start", step_name, None)
            yield ("end", step_name, output)


def _use_stream(
    main: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    items: Iterator[tuple[str, str, Any]],
) -> None:
    monkeypatch.setattr(main, "_build_state", lambda payload: {"path_state": {}})
    monkeypatch.setattr(main, "run_steps", lambda _state, _steps: items)


def _run(
    main: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    steps: list[dict[str, Any]],
    *,
    received_at_ns: int | None = None,
) -> list[dict]:
    _use_stream(main, monkeypatch, _stream_items(steps))
    payload: dict[str, Any] = {"question": "how many orders?"}
    if received_at_ns is not None:
        payload["received_at_ns"] = received_at_ns
    return list(main.stream_agent_response(cast(TextToSQLPayload, payload)))


def test_step_end_events_carry_a_duration(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = _run(main, monkeypatch, [_answer_step()])

    ends = [e for e in events if e["type"] == "step" and e.get("phase") == "end"]
    assert len(ends) == 1
    assert isinstance(ends[0]["duration_ms"], int)
    assert ends[0]["duration_ms"] >= 0


def test_result_carries_process_with_understand_and_generate(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    started_ns = time.monotonic_ns() - 20_000_000
    events = _run(main, monkeypatch, [_answer_step()], received_at_ns=started_ns)

    result = next(e for e in events if e["type"] == "result")
    process = result["process"]

    assert process["total_ms"] >= 20
    keys = [stage["key"] for stage in process["stages"]]
    assert keys == ["understand", "generate"]
    assert all(isinstance(stage["duration_ms"], int) for stage in process["stages"])
    assert sum(stage["duration_ms"] for stage in process["stages"]) <= process["total_ms"]


def test_respond_step_adds_the_respond_stage(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = _run(
        main,
        monkeypatch,
        [_answer_step(), {"format_and_respond": {"path_state": {}}}],
    )

    process = next(e for e in events if e["type"] == "result")["process"]
    assert "respond" in [stage["key"] for stage in process["stages"]]


def test_information_answer_has_no_respond_stage(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An information answer already is the answer: no respond step runs."""

    events = _run(
        main,
        monkeypatch,
        [
            {
                "react_sql_agent": {
                    "decision": "information_answer",
                    "path_state": {"sql_code": ""},
                }
            }
        ],
    )

    keys = [
        stage["key"]
        for stage in next(e for e in events if e["type"] == "result")["process"][
            "stages"
        ]
    ]
    assert "generate" in keys
    assert "respond" not in keys
    assert "validate" not in keys and "execute" not in keys


def test_predicted_answer_has_no_respond_stage(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = _run(
        main,
        monkeypatch,
        [
            {
                "react_sql_agent": {
                    "decision": "predicted",
                    "path_state": {"sql_code": ""},
                }
            }
        ],
    )

    keys = [
        stage["key"]
        for stage in next(e for e in events if e["type"] == "result")["process"][
            "stages"
        ]
    ]
    assert "respond" not in keys


def test_unconstructable_step_adds_the_respond_stage(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = _run(
        main,
        monkeypatch,
        [_answer_step(), {"unconstructable_sql_response": {"path_state": {}}}],
    )

    keys = [
        stage["key"]
        for stage in next(e for e in events if e["type"] == "result")["process"][
            "stages"
        ]
    ]
    assert "respond" in keys
    # No submit/run_sql happened in this episode, so the already-answered
    # ``_answer_step`` must not invent validate/execute stages.
    assert "validate" not in keys
    assert "execute" not in keys


def test_without_an_anchor_understand_is_absent_but_generate_is_timed(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = _run(main, monkeypatch, [_answer_step()])

    process = next(e for e in events if e["type"] == "result")["process"]
    keys = [stage["key"] for stage in process["stages"]]
    assert "understand" not in keys
    assert "generate" in keys
    assert process["total_ms"] >= sum(s["duration_ms"] for s in process["stages"])


def test_error_event_has_no_process(
    main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(_state, _steps):
        yield ("start", "react_sql_agent", None)
        raise RuntimeError("model exploded")

    monkeypatch.setattr(main, "_build_state", lambda payload: {"path_state": {}})
    monkeypatch.setattr(main, "run_steps", _boom)

    events = list(
        main.stream_agent_response(cast(TextToSQLPayload, {"question": "q"}))
    )

    error = next(e for e in events if e["type"] == "error")
    assert "process" not in error
