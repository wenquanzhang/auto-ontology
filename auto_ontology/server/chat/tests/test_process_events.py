# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""T-008: the router persists the process trace and adds the visualize stage."""

import asyncio
import threading
import time
import uuid
from typing import Any, Iterator

import pytest
from starlette.requests import Request

from auto_ontology.server.chat import router
from auto_ontology.server.chat.helpers import ChatRequest


def _slot(*, received_ns: int | None = None) -> router._Slot:
    return router._Slot(
        key="user:conv",
        worker=None,  # type: ignore[arg-type]
        user_id="user",
        conversation_id=uuid.uuid4(),
        analytics_id="analytics",
        question="how many orders?",
        client_alive=threading.Event(),
        cancelled=threading.Event(),
        released=threading.Event(),
        received_ns=received_ns,
    )


class _FakeWorker:
    def __init__(self, events: list[dict[str, Any]]) -> None:
        self._events = events

    def events(self) -> Iterator[dict[str, Any]]:
        return iter(self._events)


def _process() -> dict[str, Any]:
    return {
        "total_ms": 900,
        "stages": [
            {
                "key": "understand",
                "label": "Understanding the question",
                "duration_ms": 100,
            }
        ],
    }


@pytest.fixture(name="captured")
def captured_fixture(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    captured: dict[str, Any] = {
        "persisted": [],
        "result_messages": [],
        "updates": [],
    }
    monkeypatch.setattr(router, "_release", lambda _slot: None)
    monkeypatch.setattr(
        router,
        "persist_assistant_result",
        lambda **kwargs: captured["persisted"].append(kwargs) or "message-1",
    )
    monkeypatch.setattr(
        router,
        "persist_result_message",
        lambda **kwargs: captured["result_messages"].append(kwargs),
    )
    monkeypatch.setattr(
        router,
        "build_result_message",
        lambda sql_response, charts: ("chart or table content", sql_response),
    )
    monkeypatch.setattr(
        router,
        "update_message_process",
        lambda message_id, process: captured["updates"].append(
            (message_id, process)
        ),
    )
    monkeypatch.setattr(router, "_non_reasoning_llm", None)
    monkeypatch.setattr(router, "_reasoning_llm", None)
    return captured


def test_a_result_persists_its_process_and_the_charts_event_gets_visualize(
    captured: dict[str, Any],
) -> None:
    received_ns = time.monotonic_ns() - 1_000_000_000
    slot = _slot(received_ns=received_ns)
    process = _process()
    slot.worker = _FakeWorker(
        [
            {
                "type": "result",
                "answer": {
                    "response": "42 orders.",
                    "sql_code": "SELECT COUNT(*) FROM orders",
                    "sql_response_from_db": '[{"count": 42}]',
                },
                "target_db": "open_admin",
                "process": process,
            }
        ]
    )

    router._pump(slot)

    assert [event["type"] for event in slot.buffer] == ["result", "charts"]
    assert slot.answer_message_id == "message-1"
    assert slot.received_ns == received_ns
    assert slot.result_seen_ns is not None

    persisted = captured["persisted"][0]
    assert persisted["process"] == process
    assert persisted["sql_code"] == "SELECT COUNT(*) FROM orders"
    assert persisted["target_db"] == "open_admin"

    charts = slot.buffer[1]
    chart_process = charts["process"]
    assert [stage["key"] for stage in chart_process["stages"]] == [
        "understand",
        "visualize",
    ]
    assert chart_process["stages"][-1]["label"] == "Building charts"
    assert chart_process["total_ms"] >= 1000
    assert captured["updates"] == [("message-1", chart_process)]
    assert captured["result_messages"][0]["content"] == "chart or table content"


def test_an_error_persists_without_a_process(captured: dict[str, Any]) -> None:
    slot = _slot()
    slot.worker = _FakeWorker([{"type": "error", "message": "Agent stream failed"}])

    router._pump(slot)

    assert [event["type"] for event in slot.buffer] == ["error"]
    persisted = captured["persisted"][0]
    assert persisted["process"] is None
    assert persisted["target_db"] is None
    assert slot.answer_message_id == "message-1"
    assert captured["updates"] == []
    assert slot.buffer[0] == {"type": "error", "message": "Agent stream failed"}


def test_a_result_without_a_process_keeps_the_charts_event_unstaged(
    captured: dict[str, Any],
) -> None:
    slot = _slot(received_ns=time.monotonic_ns())
    slot.worker = _FakeWorker(
        [
            {
                "type": "result",
                "answer": {
                    "response": "42 orders.",
                    "sql_code": "SELECT COUNT(*) FROM orders",
                    "sql_response_from_db": '[{"count": 42}]',
                },
                "target_db": "open_admin",
            }
        ]
    )

    router._pump(slot)

    assert [event["type"] for event in slot.buffer] == ["result", "charts"]
    assert "process" not in slot.buffer[1]
    assert captured["updates"] == []
    assert captured["persisted"][0]["process"] is None


def test_chat_completions_anchors_received_ns_and_passes_it_to_the_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The process clock starts at the first line of the handler."""

    submitted: dict[str, Any] = {}
    slots: list[router._Slot] = []

    class _FakeWorker:
        def submit(self, *args: Any, **kwargs: Any) -> None:
            submitted["args"] = args
            submitted["kwargs"] = kwargs

    class _FakePool:
        def acquire(self) -> _FakeWorker:
            return _FakeWorker()

        def return_alive(self, _worker: Any) -> None:
            pass

    async def _watch_noop(_request: Any, _slot: Any) -> None:
        return None

    monkeypatch.setattr(router, "semantic_layer_calculated", lambda: True)
    monkeypatch.setattr(router, "_resolve_chat_target_db", lambda _target: None)
    monkeypatch.setattr(router, "resolve_internal_user", lambda *_a, **_k: "user-1")
    monkeypatch.setattr(router, "_subject_token", lambda _request: None)
    monkeypatch.setattr(router, "get_pool", lambda: _FakePool())
    monkeypatch.setattr(router, "create_stateless_analytics", lambda **_k: "analytics-1")
    monkeypatch.setattr(router, "_pump", lambda slot: slots.append(slot))
    monkeypatch.setattr(router, "_watch_disconnect", _watch_noop)

    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/chat/completions",
            "headers": [],
        }
    )
    before_ns = time.monotonic_ns()
    asyncio.run(
        router.chat_completions(
            ChatRequest(question="how many orders?"), request
        )
    )
    after_ns = time.monotonic_ns()

    try:
        received_at_ns = submitted["kwargs"]["received_at_ns"]
        assert before_ns <= received_at_ns <= after_ns
        assert len(slots) == 1
        assert slots[0].received_ns == received_at_ns
        assert submitted["kwargs"]["user_id"] == "user-1"
        assert router._active_slots[slots[0].key] is slots[0]
    finally:
        for slot in slots:
            router._active_slots.pop(slot.key, None)


def test_build_charts_event_is_none_for_a_stateless_slot(
    captured: dict[str, Any],
) -> None:
    slot = _slot(received_ns=time.monotonic_ns())
    slot.conversation_id = None
    slot.result_seen_ns = time.monotonic_ns()

    event = router._build_charts_event(
        slot, {"sql_response_from_db": '[{"n": 1}]'}, _process()
    )

    assert event is None
    assert captured["updates"] == []


def test_build_charts_event_is_none_when_cancelled(
    captured: dict[str, Any],
) -> None:
    slot = _slot(received_ns=time.monotonic_ns())
    slot.result_seen_ns = time.monotonic_ns()
    slot.cancelled.set()

    event = router._build_charts_event(
        slot, {"sql_response_from_db": '[{"n": 1}]'}, _process()
    )

    assert event is None
    assert captured["updates"] == []
    assert captured["result_messages"] == []


def test_build_charts_event_is_none_without_an_executed_result(
    captured: dict[str, Any],
) -> None:
    slot = _slot(received_ns=time.monotonic_ns())
    slot.result_seen_ns = time.monotonic_ns()

    event = router._build_charts_event(slot, {"sql_response_from_db": ""}, _process())

    assert event is None
    assert captured["updates"] == []
