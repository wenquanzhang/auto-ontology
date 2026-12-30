# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Output language for LLM-generated semantic layer content.

The deployment-level switch lives in ``frontend.configurations`` under the key
``semantic_output_language`` (``en`` or ``zh-CN``); the environment variable
``SEMANTIC_OUTPUT_LANGUAGE`` is the fallback and ``en`` is the default. The
value is resolved on every call so a configuration change takes effect on the
next generation without restarting a service, and existing content is never
translated retroactively.

English prompts stay byte-identical: :func:`with_output_language` returns the
prompt unchanged when the language resolves to ``en``. In Chinese mode the
prompts only get the shared output contract (and optional task constraints)
appended; physical names, SQL and JSON keys are explicitly left untouched.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Literal

from auto_ontology.infra import feature_flags

logger = logging.getLogger(__name__)

Language = Literal["en", "zh-CN"]

#: Language of an answer/fallback message shown to the user: the UI locale is
#: ``en`` or ``zh``, unlike the semantic-generation ``Language`` above.
AnswerLanguage = Literal["en", "zh"]

LANGUAGE_CONFIG_KEY = "semantic_output_language"
LANGUAGE_ENV_VAR = "SEMANTIC_OUTPUT_LANGUAGE"
DEFAULT_LANGUAGE: Language = "en"

_EN: Language = "en"
_ZH: Language = "zh-CN"

#: Accepted spellings for each language ("zh" / "zh-cn" normalise to "zh-CN").
_EN_VALUE_ALIASES = frozenset({"en", "en-us", "en-gb"})
_ZH_VALUE_ALIASES = frozenset({"zh", "zh-cn", "zh_cn", "zh-hans", "zh-hans-cn"})

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_OUTPUT_CONTRACT_BASE = """【输出语言：简体中文】
只把自然语言字段写成简体中文：名称、描述、同义词、理由/说明、示例问题。
以下内容保持原样，不得翻译或改写：JSON key、枚举值、表名、列名、schema 名、SQL 语句与表达式、物理标识符、数字、日期、代码、中文以外的业务缩写（VAT、GMV、KYC、ODS、DW 等）。
- 所有名称/标签不要包含空格、括号、引号、顿号、破折号等标点；Term 名 2–20 个汉字，保持业务可读。
- 描述使用简体中文全角标点（，。；），不出现 "with spaces between words" 之类英文构词要求。
- 引用列/表时必须使用给定数据中的原始物理名（英文），不要为 SQL 需要而翻译物理名。
- 中文为主，除约定的英文缩写与物理名外不要中英混排。"""

#: Task-specific constraints appended after the shared contract. Tasks not
#: listed here (including ``default``) only get the shared contract.
_TASK_CONSTRAINTS: dict[str, str] = {
    "term": (
        "本任务：Term 名 2–20 个汉字，不含空格与任何标点，保持业务可读；列标签"
        "（display_name）简洁（≤ 12 个汉字）、必须用中文且不含空格与标点，不得照抄 "
        "source_column，也不得返回纯英文驼峰/下划线标识（customerId、customer_id 均"
        "不合格）：ID 类列写成「客户ID」「产品ID」「合同ID」，编码类列写成「产品编码」"
        "「部门编码」「渠道编码」，其余按业务含义写成中文（如 appl_seq →「申请流水号」）；"
        "description 用 1–2 句中文；允许保留英文业务缩写（如 ID、CRM、GMV、SKU、VIN）。"
        "中文模式下忽略字段说明与规则中 "
        '"with spaces between words" 的要求；规则 5 的变体前缀使用中文限定词。'
    ),
    "column_label": (
        "本任务：为给定数据库列生成中文显示标签（display_name）——简洁（≤ 12 个汉字）、"
        "必须用中文且不含空格与标点，不得照抄 source_column，也不得返回纯英文驼峰/"
        "下划线标识（customerId、customer_id 均不合格）：ID 类列写成「客户ID」「产品ID」"
        "「合同ID」，编码类列写成「产品编码」「部门编码」「渠道编码」，其余按业务含义"
        "写成中文（如 appl_seq →「申请流水号」）；允许保留英文业务缩写（如 ID、CRM、"
        "GMV、SKU、VIN）。"
    ),
    "synonyms": (
        '本任务：输出中文别名/常见简称（可保留英文别名，如 "GMV"）；每条不超过 '
        "10 个字；只输出描述中明确写出的别名，不臆造。"
    ),
    "column_description": (
        "本任务：一句话，不超过 60 个汉字（对齐原英文 30 words 的限制）；说明业务"
        "含义，不重复列名；用自己的话表述；每个列给出一条描述。"
    ),
    "attribute_description": (
        "本任务：一句话，不超过 60 个汉字（对齐原英文 30 words 的限制）；说明业务"
        "含义，不重复列名；用自己的话表述；每个列给出一条描述。"
    ),
    "fk_rationale": (
        "本任务：理由/说明用中文；判断外键时允许使用中文线索词（“引用”“指向”"
        "“标识”“外键”“无业务含义”）；判断规则不变。"
    ),
    "sql_attribute": (
        "本任务：名称用表示业务概念的简洁中文，不超过 12 个汉字，不含空格与标点"
        "（Title Case 英文命名规则不适用，中文模式下忽略字段说明中 "
        '"with spaces between words" 的要求）；描述不超过 60 个汉字；示例问题用'
        "中文口语问法；SQL 保持英文物理名，不翻译。"
    ),
    "join_default": "本任务：理由用中文；判断规则不变。",
    "containment": "本任务：理由用中文；判断规则不变。",
    "meaning": "本任务：理由用中文；判断规则不变。",
    "extension": (
        "本任务：扩展表的名称、描述与判定理由（rationale）均用中文；判断规则不变。"
    ),
    "description_suggestion": (
        "本任务：保持独立预算——最多 3 句、不超过 500 个字符（不使用其他任务的"
        "短描述字数/句数限制）；使用简体中文与全角标点（，。；）；不要包含属性名、"
        "SQL 语句或原始数据。"
    ),
    "default": "",
}

_TASK_LENGTH_HINTS: dict[str, str] = {
    "term": "Term 名 2–20 个汉字；列标签不超过 12 个汉字；description 1–2 句中文。",
    "column_label": "列标签不超过 12 个汉字。",
    "synonyms": "每条同义词不超过 10 个字。",
    "column_description": "一句话，不超过 60 个汉字。",
    "attribute_description": "一句话，不超过 60 个汉字。",
    "fk_rationale": "理由简明扼要，用中文。",
    "sql_attribute": "名称不超过 12 个汉字；描述不超过 60 个汉字。",
    "join_default": "理由简明扼要，用中文。",
    "containment": "理由简明扼要，用中文。",
    "meaning": "理由简明扼要，用中文。",
    "extension": "名称、描述与理由用中文。",
    "description_suggestion": "最多 3 句，不超过 500 个字符。",
    "default": "自然语言字段用简洁的简体中文。",
}

#: Chinese replacements for the inline prompts' "Title Case label" bullets.
_NAME_STYLE_HINTS: dict[str, str] = {
    "sql_attribute": (
        "  • name — 中文友好标签，不含空格与标点，与 ColumnAttribute 命名风格一致"
        "（如 “活跃客户筛选”“收入高于阈值”“近90天活跃”）"
    ),
    "bridge": "  • name — 中文友好标签，不含空格与标点（如 “订单商品”“也买了”）",
}


def _read_configuration_row(key: str) -> tuple[object, ...] | None:
    """Read one ``frontend.configurations`` row (indirection for tests)."""
    return feature_flags._read_configuration_row(key)


def normalize_language(value: object | None) -> Language | None:
    """Normalise a configured language value.

    ``None`` and blank values mean "not configured" and let the next source
    answer. A non-blank, unrecognised value logs a warning and resolves to
    ``en`` so a typo never leaves generation in an undefined language.
    """
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text in _EN_VALUE_ALIASES:
        return _EN
    if text in _ZH_VALUE_ALIASES:
        return _ZH
    logger.warning(
        "Unsupported semantic output language %r; falling back to 'en'", value
    )
    return _EN


def output_language() -> Language:
    """Resolve the semantic generation language: DB > env > ``en``."""
    try:
        row = _read_configuration_row(LANGUAGE_CONFIG_KEY)
    except Exception:
        logger.warning(
            "Failed to read %s from frontend.configurations; falling back to "
            "the environment/default",
            LANGUAGE_CONFIG_KEY,
            exc_info=True,
        )
        row = None
    if row:
        resolved = normalize_language(row[0])
        if resolved is not None:
            return resolved
    from_env = normalize_language(os.environ.get(LANGUAGE_ENV_VAR))
    if from_env is not None:
        return from_env
    return DEFAULT_LANGUAGE


def is_zh() -> bool:
    """Whether semantic generation should produce Simplified Chinese."""
    return output_language() == _ZH


def has_cjk(text: str | None) -> bool:
    """Whether *text* contains at least one CJK unified ideograph."""
    return bool(text and _CJK_RE.search(text))


def looks_chinese(text: str | None) -> bool:
    """Whether *text* looks Chinese; same predicate as :func:`has_cjk`."""
    return has_cjk(text)


def parse_answer_locale(locale: str | None) -> AnswerLanguage | None:
    """Three-state parse of a UI locale: ``en`` / ``zh`` / ``None``.

    ``None`` means "not given or not recognised" (blank, ``"fr"`` ...), so the
    caller falls back to the question language and then the deployment
    configuration. Unknown values are deliberately not coerced to ``en``:
    unlike :func:`normalize_language` (which serves compiled content and
    resolves anything unknown to ``en`` with a warning), a UI locale is user
    input and an unknown value must not override the question's language.
    """
    value = (locale or "").strip().lower().replace("_", "-")
    if value in _EN_VALUE_ALIASES:
        return "en"
    if value in _ZH_VALUE_ALIASES:
        return "zh"
    return None


def answer_language(
    question: str | None = None, locale: str | None = None
) -> AnswerLanguage:
    """Language for an answer/fallback message in one turn.

    Priority: explicit UI locale > the language of the question > the
    deployment's ``semantic_output_language`` > English. Pure and
    deterministic; reads the configuration on every call through
    :func:`output_language`.
    """
    explicit = parse_answer_locale(locale)
    if explicit is not None:
        return explicit
    if has_cjk(question or ""):
        return "zh"
    return "zh" if is_zh() else "en"


def length_hint(task: str = "default") -> str:
    """Return the Chinese length hint for *task*.

    The hint is always Chinese text because it is only embedded in the Chinese
    output contract; callers decide whether Chinese mode is active.
    """
    return _TASK_LENGTH_HINTS.get(task, _TASK_LENGTH_HINTS["default"])


def output_language_instruction(task: str = "default") -> str:
    """Return the Chinese output contract for *task*, or ``""`` in English mode.

    ``task`` selects task-specific constraints appended after the shared
    contract; unknown tasks get the shared contract only.
    """
    if not is_zh():
        return ""
    constraint = _TASK_CONSTRAINTS.get(task, "")
    if not constraint:
        return _OUTPUT_CONTRACT_BASE
    return f"{_OUTPUT_CONTRACT_BASE}\n{constraint}"


def with_output_language(system_prompt: str, task: str = "default") -> str:
    """Append the Chinese output contract to *system_prompt* in Chinese mode.

    In English mode the prompt is returned unchanged (byte-identical), so
    existing prompts and snapshots do not drift.
    """
    instruction = output_language_instruction(task)
    if not instruction:
        return system_prompt
    return f"{system_prompt}\n\n{instruction}"


def name_style_hint(kind: str = "sql_attribute") -> str:
    """Chinese replacement for an inline prompt's "Title Case label" bullet.

    English mode returns ``""``; callers keep the original English sentence
    when :func:`is_zh` is false.
    """
    if not is_zh():
        return ""
    return _NAME_STYLE_HINTS.get(kind, _NAME_STYLE_HINTS["sql_attribute"])
