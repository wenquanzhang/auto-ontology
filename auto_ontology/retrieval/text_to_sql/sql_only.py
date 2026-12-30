# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Recognise questions that ask for the SQL only, without running it.

A user who says "只写 SQL，不用查数据" (or "just write the SQL, don't run it")
wants the query, not its result.  Handing them rows wastes a warehouse query
and answers a question they did not ask, so the episode is run in *SQL-only*
mode: the query is validated against the schema and returned unexecuted.

The detection is deliberately shallow: the patterns below are what a phrase
asking for the SQL alone looks like, and a question that starts with "why"
is never one (it asks about a query, not for it).  ``None`` from an explicit
API parameter overrides both.  When in doubt the answer is no: an ordinary
question keeps its normal, executed answer.
"""

from __future__ import annotations

import re

__all__ = ["detect_sql_only", "effective_sql_only"]

#: "为什么.../why ..." asks about a query, not for one.  Checked first.
_WHY_PREFIX = re.compile(r"^\s*(?:为什么|为何|为啥|why\b)", re.IGNORECASE)

#: Chinese: only / just + a write/give verb + up to a few characters + SQL.
_ZH_ONLY_VERB = re.compile(
    r"(?:只|仅|光|单)\s*"
    r"(?:需要|要|需|想|用|给我|输出|提供|返回|写|生成|帮我写|帮我生成|给出|给|出)"
    r"\s*[^。；;!?\n]{0,8}(?:sql|查询语句|查询脚本)",
    re.IGNORECASE,
)
#: Chinese: "只 SQL" / "仅查询语句" with no verb in between.
_ZH_ONLY_DIRECT = re.compile(
    r"(?:只|仅|光|单)\s*(?:sql|查询语句|查询脚本)", re.IGNORECASE
)
#: Chinese: "写SQL就行" / "提供查询语句即可".
_ZH_JUST_WRITE = re.compile(
    r"(?:写|给|提供|输出|返回|生成)\s*[^。；;!?\n]{0,8}(?:sql|查询语句|查询脚本)"
    r"\s*(?:就行|即可|就好|便可)",
    re.IGNORECASE,
)
#: Chinese: do not run / no need to run / don't query.  "不用写SQL" asks for
#: no SQL at all and is not matched (the verb after 不用 is 写, not 执行).
_ZH_NO_RUN = re.compile(
    r"(?:不用|不要|无需|不需要|不必|先别|先不|勿|(?<![特区分类性])别)"
    r"\s*(?:再|去|实际|真正|真的)?\s*"
    r"(?:执行|运行|跑|查|查询|取数)(?!权限|功能|能力|按钮)"
)

#: English: "SQL only" / "the SQL only".
_EN_SQL_ONLY = re.compile(r"\bsql\s+only\b", re.IGNORECASE)
#: English: "only the SQL" / "just the sql please" / "only need the SQL".
_EN_ONLY_NOUN = re.compile(
    r"\b(?:only|just)\s+"
    r"(?:(?:need|want|give|provide|write|show|return|output|generate|produce)\s+){0,2}"
    r"(?:the\s+)?(?:sql|query|statement)\b"
    r"(?=\s*(?:[.,;!?]|$|please\b|thanks\b|thank\s+you\b|for\s+now\b))",
    re.IGNORECASE,
)
#: English: "only write the SQL" / "just give me the query".
_EN_ONLY_VERB = re.compile(
    r"\b(?:only|just)\s+(?:write|give|provide|return|show|output|generate|produce)"
    r"\b[^.\n]{0,40}\b(?:sql|query|statement)\b",
    re.IGNORECASE,
)
#: English: "write only the SQL".
_EN_VERB_ONLY = re.compile(
    r"\b(?:write|give|provide|return|show|output|generate|produce)\s+only\s+"
    r"(?:the\s+)?(?:sql|query|statement)\b",
    re.IGNORECASE,
)
#: English: "don't run it" / "do not execute" / "without running" / "never execute".
_EN_NO_RUN = re.compile(
    r"\b(?:don'?t|do\s+not|no\s+need\s+to|no\s+need|never|without)\s+"
    r"(?:actually\s+|really\s+)?(?:run|running|execute|executing|execution)\b",
    re.IGNORECASE,
)

_PATTERNS = (
    _ZH_ONLY_VERB,
    _ZH_ONLY_DIRECT,
    _ZH_JUST_WRITE,
    _ZH_NO_RUN,
    _EN_SQL_ONLY,
    _EN_ONLY_NOUN,
    _EN_ONLY_VERB,
    _EN_VERB_ONLY,
    _EN_NO_RUN,
)


def detect_sql_only(question: str | None) -> bool:
    """Whether *question* asks for the SQL alone, without running it.

    Empty or non-string input, and a question that opens with "why", are
    always False.
    """
    if not isinstance(question, str):
        return False
    text = question.strip()
    if not text:
        return False
    if _WHY_PREFIX.match(text):
        return False
    return any(pattern.search(text) for pattern in _PATTERNS)


def effective_sql_only(
    question: str | None,
    processing_question: str | None,
    explicit: bool | None = None,
) -> bool:
    """The episode's SQL-only flag from the request and the two question forms.

    *explicit* (the API's ``sql_only``) wins when given: True forces it, False
    forbids it even when the wording asks for it.  Otherwise the original
    question and the follow-up-resolved *processing_question* are both tested,
    so "同上，只写SQL" is caught after the rewrite and "只写SQL，不用查" before it.
    """
    if explicit is not None:
        return bool(explicit)
    return detect_sql_only(question) or detect_sql_only(processing_question)
