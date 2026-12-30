# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Localised fallback messages for turns the agent could not answer.

The English strings are byte-identical to the ones the pipeline used before
(T-007), so existing English behaviour is unchanged. The language is chosen by
:func:`auto_ontology.semantic.output_language.answer_language` at the point the
fallback is shown: explicit UI locale, then the question's own language, then
the deployment's ``semantic_output_language``.
"""

from __future__ import annotations

UNANSWERED: dict[str, str] = {
    "en": (
        "I couldn't write a query that answers this question from the data I could "
        "find. Try rephrasing it, or name the table or measure you mean."
    ),
    "zh": (
        "我没能从现有数据里找到能回答这个问题的查询。可以换个说法，或直接点明要查的表或指标名称，我再试一次。"
    ),
}

BUDGET_EXHAUSTED: dict[str, str] = {
    "en": (
        "I ran out of attempts before I could write a query that answers this question. "
        "Try narrowing it down (for example, name a table or a time range) and ask again."
    ),
    "zh": (
        "这次尝试的次数用完了，还没能写出可执行的查询。可以缩小范围（例如指定表或时间区间）后再问一次。"
    ),
}


def unanswered_text(language: str = "en", reason: str | None = None) -> str:
    """The fallback sentence for *language*, specific to *reason* when known.

    ``budget_exhausted`` gets its own, more actionable sentence; every other
    reason (``no_submit`` ...) uses the generic one. Unknown languages fall
    back to English.
    """
    if reason == "budget_exhausted":
        return BUDGET_EXHAUSTED.get(language, BUDGET_EXHAUSTED["en"])
    return UNANSWERED.get(language, UNANSWERED["en"])
