# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""An unanswered question still reaches the user with an explanation."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.retrieval.text_to_sql.agents.sql_unconstructable import (
    SQLUnconstructableAgent,
)

_EXPLANATION = "I couldn't reach the database, so the query never ran."


def _state(**overrides: Any) -> dict:
    state = {
        "path_state": {},
        "connectors": [],
        "messages": [],
        "decision": "",
    }
    state.update(overrides)
    return state


def test_the_explanation_reaches_the_final_response() -> None:
    """``_extract_answer`` reads ``final_response``; ``messages`` was a dead end."""
    state = _state(path_state={"unconstructable_explanation": _EXPLANATION})

    result = SQLUnconstructableAgent().execute(state)

    final = result["path_state"]["final_response"]
    assert final["response"] == _EXPLANATION
    # A non-empty response is what makes the server persist the turn at all.
    assert final["response"].strip()
    assert isinstance(result["messages"], list), "a dict here replaces the list"
    assert result["messages"][-1].content == _EXPLANATION


def test_falls_back_to_a_generic_explanation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from auto_ontology.semantic import output_language as ol

    # Pin the deployment language so the assertion does not depend on whichever
    # database configuration the suite happens to point at.
    monkeypatch.setattr(ol, "_read_configuration_row", lambda key: None)
    monkeypatch.delenv(ol.LANGUAGE_ENV_VAR, raising=False)

    final = SQLUnconstructableAgent().execute(_state())["path_state"]["final_response"]

    assert final["response"] == "SQL can't be constructed from the data."


def test_the_generic_explanation_follows_the_ui_locale() -> None:
    state = _state(locale="zh")
    final = SQLUnconstructableAgent().execute(state)["path_state"]["final_response"]

    assert final["response"].startswith("根据现有数据无法构造出可执行的 SQL。")

    state = _state(locale="en", initial_question="订单表有多少条记录？")
    final = SQLUnconstructableAgent().execute(state)["path_state"]["final_response"]

    assert final["response"] == "SQL can't be constructed from the data."
