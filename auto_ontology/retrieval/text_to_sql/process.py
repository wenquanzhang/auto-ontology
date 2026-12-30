"""Per-answer processing trace (T-008).

Collects wall-clock durations of the stages an answer went through and exposes
them as a small JSON object attached to the ``result`` / ``charts`` SSE events
and persisted on the assistant message:

    {"total_ms": 12430,
     "stages": [{"key": "understand", "label": "Understanding the question", "duration_ms": 780}, ...]}

Only stages that actually happened are emitted.  ``total_ms`` is the larger of
the sum of the stage durations and the wall-clock time since the HTTP request
arrived (so queueing / IPC / persistence show up as the difference, it is
never spread into a stage).
"""

from __future__ import annotations

from dataclasses import dataclass

STAGE_LABELS: dict[str, str] = {
    "understand": "Understanding the question",
    "retrieve": "Retrieving semantics and catalog",
    "generate": "Analyzing and writing SQL",
    "validate": "Validating the SQL",
    "execute": "Running the query",
    "respond": "Composing the answer",
    "visualize": "Building charts",
}

_STAGE_KEYS = tuple(STAGE_LABELS)

# Buckets recorded by ``record_tool`` that have their own accumulator.
_TOOL_BUCKETS = {"retrieve": "retrieve_ns", "submit": "submit_ns", "run_sql": "run_sql_ns"}

# Steps whose duration is the "respond" stage.
_RESPOND_STEPS = {"format_and_respond", "unconstructable_sql_response"}
_REACT_STEP = "react_sql_agent"


def _ms(ns: int) -> int:
    """Convert nanoseconds to rounded non-negative milliseconds."""
    return max(0, int(round(ns / 1_000_000)))


@dataclass
class ProcessTrace:
    """Mutable timing accumulator for one ``stream_agent_response`` run."""

    received_ns: int | None = None  # router entry, monotonic ns (before any await)
    pipeline_start_ns: int | None = None  # main, right before _build_state
    react_ns: int = 0  # react_sql_agent step total
    retrieve_ns: int = 0  # retrieve tool
    submit_ns: int = 0  # submit() overall: SUBMIT tool + RUN_SQL(final=true)
    submit_execute_ns: int = 0  # the single _run_sql call inside submit()
    run_sql_ns: int = 0  # plain RUN_SQL tool
    other_tool_ns: int = 0  # every other tool
    respond_ns: int = 0  # format_and_respond / unconstructable step
    respond_key: str = "respond"
    chart_ns: int = 0  # filled on the router side before with_visualize()
    saw_react: bool = False
    saw_respond: bool = False

    # -- accumulation -----------------------------------------------------
    def record_tool(self, bucket: str, ns: int) -> None:
        """Attribute one tool call's duration (ns) to its stage bucket."""
        elapsed = max(0, int(ns))
        attr = _TOOL_BUCKETS.get(bucket)
        if attr is None:
            self.other_tool_ns += elapsed
        else:
            setattr(self, attr, getattr(self, attr) + elapsed)

    def record_step(self, step_name: str, ns: int) -> None:
        """Record the wall-clock duration (ns) of one pipeline step."""
        elapsed = max(0, int(ns))
        if step_name == _REACT_STEP:
            self.react_ns += elapsed
            self.saw_react = True
        elif step_name in _RESPOND_STEPS:
            self.respond_ns += elapsed
            self.saw_respond = True

    # -- materialisation --------------------------------------------------
    def stages(self, *, with_charts: bool = False) -> list[dict]:
        """Return only the stages that actually happened, in fixed order."""
        if self.received_ns is not None and self.pipeline_start_ns is not None:
            understand_ns = max(0, self.pipeline_start_ns - self.received_ns)
        else:
            understand_ns = 0

        generate_ns = max(
            0,
            self.react_ns
            - self.retrieve_ns
            - self.submit_ns
            - self.run_sql_ns
            - self.other_tool_ns,
        )
        validate_ns = max(0, self.submit_ns - self.submit_execute_ns)
        execute_ns = self.submit_execute_ns + self.run_sql_ns

        durations: dict[str, int] = {
            "understand": _ms(understand_ns),
            "retrieve": _ms(self.retrieve_ns),
            "generate": _ms(generate_ns),
            "validate": _ms(validate_ns),
            "execute": _ms(execute_ns),
            "respond": _ms(self.respond_ns),
            "visualize": _ms(self.chart_ns),
        }
        present = {
            "understand": self.received_ns is not None,
            "retrieve": self.retrieve_ns > 0,
            "generate": self.saw_react,
            "validate": self.submit_ns > 0,
            "execute": execute_ns > 0,
            "respond": self.saw_respond,
            "visualize": with_charts and self.chart_ns > 0,
        }
        return [
            {"key": key, "label": STAGE_LABELS[key], "duration_ms": durations[key]}
            for key in _STAGE_KEYS
            if present[key]
        ]

    def to_dict(self, *, now_ns: int, with_charts: bool = False) -> dict:
        """Serialise the trace; ``total_ms`` covers everything up to ``now_ns``."""
        stages = self.stages(with_charts=with_charts)
        summed_ms = sum(stage["duration_ms"] for stage in stages)
        if self.received_ns is not None:
            total_ms = max(summed_ms, _ms(now_ns - self.received_ns))
        else:
            total_ms = summed_ms
        return {"total_ms": total_ms, "stages": stages}


def with_visualize(process: dict | None, visual_ms: int, total_ms: int) -> dict | None:
    """Append the ``visualize`` stage to a serialised process and re-total it.

    Pure function used by the router once the charts event is ready.  Returns
    ``None`` when there is no base process (older payloads / no result event).
    """
    if not process:
        return None
    stages = [dict(stage) for stage in (process.get("stages") or [])]
    stages.append(
        {
            "key": "visualize",
            "label": STAGE_LABELS["visualize"],
            "duration_ms": max(0, int(round(visual_ms))),
        }
    )
    return {
        "total_ms": max(int(process.get("total_ms") or 0), max(0, int(round(total_ms)))),
        "stages": stages,
    }
