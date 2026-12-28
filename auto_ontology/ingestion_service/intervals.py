# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Cadence constants shared by the ingest and semantic schedulers.

Both schedulers used to hardcode ``timedelta(hours=24)``, and the query-history
window in :func:`auto_ontology.catalog.extract.create_dataframe` was hardcoded to
the same 24h. The window has to move with the cadence: a pass that runs every N
hours but only reads the last 24h of SQL silently drops every query that ran in
between, and those queries are the evidence behind the JOIN/UNION edges and the
SqlAttribute rows derived from them.

Seven days suits a catalog that does not change often. Metadata freshness is not
worth a daily embedding bill for tens of thousands of rows, and the window is
wide enough that a weekly pass still sees every query. Deployments that want the
previous behaviour can override the hours through the environment — which is
what ``INGEST_INTERVAL_HOURS`` in ``.env.example`` always implied but no code
ever read.
"""

from __future__ import annotations

import os

# Seven days. Chosen rather than "as long as possible" so a missed pass is still
# recovered within a week without anyone having to think about it.
DEFAULT_INTERVAL_HOURS = 168
# One year; keeps the next-run datetime well inside its representable range.
# Matches MAX_INGEST_INTERVAL_HOURS in data_scheduler.py so an out-of-range
# override falls back to the same default in both places.
MAX_INTERVAL_HOURS = 24 * 366


def _hours(name: str, default: int) -> int:
    """Read a positive integer hour count from the environment.

    Values outside ``1..MAX_INTERVAL_HOURS`` fall back to *default*, so the
    query-history window stays in step with the scheduler's own validation.
    """
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if 1 <= value <= MAX_INTERVAL_HOURS else default


INGEST_INTERVAL_HOURS = _hours("INGEST_INTERVAL_HOURS", DEFAULT_INTERVAL_HOURS)
SEMANTIC_INTERVAL_HOURS = _hours("SEMANTIC_INTERVAL_HOURS", DEFAULT_INTERVAL_HOURS)

# Defaults to the ingest cadence: the window must cover the gap between passes,
# or queries that ran in that gap never reach the graph.
QUERY_WINDOW_HOURS = _hours("QUERY_WINDOW_HOURS", INGEST_INTERVAL_HOURS)
