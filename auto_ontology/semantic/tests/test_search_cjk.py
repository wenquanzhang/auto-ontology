# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Chinese query tokenization and synonym matching, without a database.

The pure functions decide what a Chinese query means before Postgres sees it,
and the compiled SQL is checked separately so the Python and SQL readings of a
synonym cannot drift apart.
"""

from __future__ import annotations

from sqlalchemy.dialects import postgresql

from auto_ontology.dal.search import (
    matching_id_selects,
    search_tokens,
    synonym_matches_tokens,
    synonym_word_tokens,
)
from auto_ontology.semantic.constants import LABEL_TERM


def test_chinese_synonym_matches_in_both_directions() -> None:
    # The short form finds the full synonym, and the full query finds the short
    # synonym: 「营收」<->「营业收入」.
    assert synonym_matches_tokens("营业收入", ["营收"]) is True
    assert synonym_matches_tokens("营收", ["营业收入"]) is True


def test_chinese_synonym_matches_through_the_query_tokenizer() -> None:
    tokens = synonym_word_tokens("营业收入")

    assert tokens == ["营业收入"]
    assert synonym_matches_tokens("营收", tokens) is True
    assert synonym_matches_tokens("营业总收入", tokens) is True


def test_chinese_synonym_requires_every_token() -> None:
    assert synonym_matches_tokens("营业收入", ["营收", "利润"]) is False
    assert synonym_matches_tokens("营业收入和利润", ["营收", "利润"]) is True


def test_chinese_synonym_does_not_match_an_unrelated_english_synonym() -> None:
    assert synonym_matches_tokens("revenue", ["营业收入"]) is False
    assert synonym_matches_tokens("营业收入", ["revenue"]) is False


def test_unrelated_chinese_synonym_does_not_match() -> None:
    assert synonym_matches_tokens("营业收入", ["利润总额"]) is False
    assert synonym_matches_tokens("应收账款", ["营收"]) is False


def test_empty_synonym_never_matches() -> None:
    assert synonym_matches_tokens("", ["营业收入"]) is False
    assert synonym_matches_tokens("", ["revenue"]) is False


def test_chinese_phrase_is_one_synonym_token() -> None:
    assert synonym_word_tokens("营业收入") == ["营业收入"]
    assert synonym_word_tokens("营业收入 同比增长") == ["营业收入", "同比增长"]
    # Chinese punctuation splits tokens the same way ASCII punctuation does.
    assert synonym_word_tokens("营收，增长") == ["营收", "增长"]
    # Digits and Chinese are separate runs, as with ASCII words in English.
    assert synonym_word_tokens("近3个月利息收入") == ["近", "3", "个月利息收入"]


def test_search_tokens_split_chinese_on_whitespace_and_punctuation() -> None:
    # A continuous Chinese phrase stays one token for the ILIKE substring match.
    assert search_tokens("营业收入") == ["营业收入"]
    assert search_tokens("营收 增长") == ["营收", "增长"]
    assert search_tokens("营收，增长") == ["营收", "增长"]
    assert search_tokens("营收；增长、利润") == ["营收", "增长", "利润"]
    assert search_tokens("营收。增长：利润！") == ["营收", "增长", "利润"]
    assert search_tokens("营收（同比）增长") == ["营收", "同比", "增长"]


def test_mixed_chinese_and_english_query_tokens() -> None:
    assert search_tokens("近3个月 interest 收入") == ["近3个月", "interest", "收入"]
    assert synonym_word_tokens("2024年营业收入") == ["2024", "年营业收入"]
    assert synonym_matches_tokens("2024年营业收入", ["2024", "营业收入"]) is True


def test_english_search_behavior_is_unchanged() -> None:
    assert search_tokens("annual revenue") == ["annual", "revenue"]
    assert search_tokens("created-at") == ["created", "at"]
    assert search_tokens("total_amount") == ["total_amount"]
    assert synonym_word_tokens("Business Unit") == ["business", "unit"]
    assert synonym_word_tokens("total_amount") == ["total", "amount"]
    assert synonym_matches_tokens("Business Unit", ["unit"]) is True
    assert synonym_matches_tokens("Business Unit", ["uni"]) is False
    assert synonym_matches_tokens("BU", ["b"]) is False
    assert synonym_matches_tokens("Business", ["business", "unit"]) is False


def _term_select(*, tokens: list[str], synonym_tokens: list[str]):
    selects = matching_id_selects(
        tokens,
        {LABEL_TERM},
        include_description=False,
        synonym_tokens=synonym_tokens,
    )
    return selects[LABEL_TERM]


def test_postgres_synonym_sql_matches_cjk_by_characters() -> None:
    compiled = _term_select(
        tokens=search_tokens("营业收入"),
        synonym_tokens=synonym_word_tokens("营业收入"),
    ).compile(dialect=postgresql.dialect())
    sql = str(compiled)

    # Every distinct query character must occur in the synonym...
    assert sql.count("strpos(") == 4
    # ...or the synonym may be made only of query characters (e.g. 营收).
    # The bound char class has the query's characters and nothing else.
    assert "lower(syn.synonym) ~ %(lower_1)s" in sql
    assert compiled.params["lower_1"] == "^[业入收营]+$"


def test_postgres_synonym_sql_keeps_whole_words_for_english() -> None:
    compiled = _term_select(
        tokens=search_tokens("revenue"),
        synonym_tokens=synonym_word_tokens("revenue"),
    ).compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "strpos(" not in sql
    assert "lower(syn.synonym) ~ %(lower_1)s" in sql
    assert compiled.params["lower_1"] == r"(^|[^a-z0-9])revenue([^a-z0-9]|$)"
