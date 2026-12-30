"""Unit tests for the T-008 processing trace (``process.py``)."""

from auto_ontology.retrieval.text_to_sql.process import (
    STAGE_LABELS,
    ProcessTrace,
    with_visualize,
)

_MS = 1_000_000


def test_stage_labels_and_order():
    assert list(STAGE_LABELS) == [
        "understand",
        "retrieve",
        "generate",
        "validate",
        "execute",
        "respond",
        "visualize",
    ]


def test_empty_trace_has_no_stages_and_zero_total():
    trace = ProcessTrace()
    assert trace.to_dict(now_ns=123 * _MS) == {"total_ms": 0, "stages": []}


def test_only_happened_stages_are_emitted():
    trace = ProcessTrace(received_ns=1_000 * _MS, pipeline_start_ns=1_100 * _MS)
    trace.record_step("react_sql_agent", 800 * _MS)
    out = trace.to_dict(now_ns=2_000 * _MS)
    assert [s["key"] for s in out["stages"]] == ["understand", "generate"]
    # validate/execute need submit_ns; respond needs a respond step.
    keys = {s["key"] for s in out["stages"]}
    assert {"validate", "execute", "respond"} & keys == set()


def test_full_stage_breakdown():
    trace = ProcessTrace(received_ns=0, pipeline_start_ns=200 * _MS)
    trace.record_step("react_sql_agent", 10_000 * _MS)
    trace.record_tool("retrieve", 1_000 * _MS)
    trace.record_tool("submit", 500 * _MS)
    trace.submit_execute_ns = 300 * _MS
    trace.record_tool("run_sql", 100 * _MS)
    trace.record_tool("grep", 50 * _MS)
    trace.record_step("format_and_respond", 400 * _MS)

    stages = {s["key"]: s["duration_ms"] for s in trace.stages()}
    assert stages == {
        "understand": 200,
        "retrieve": 1000,
        "generate": 8350,  # 10000 - 1000 - 500 - 100 - 50
        "validate": 200,  # 500 - 300
        "execute": 400,  # 300 + 100
        "respond": 400,
    }
    assert [s["key"] for s in trace.stages()] == list(STAGE_LABELS)[:6]


def test_generate_is_clamped_to_zero():
    trace = ProcessTrace(received_ns=0, pipeline_start_ns=0)
    trace.record_step("react_sql_agent", 100 * _MS)
    trace.record_tool("retrieve", 300 * _MS)
    trace.record_tool("run_sql", 200 * _MS)
    stages = {s["key"]: s["duration_ms"] for s in trace.stages()}
    assert stages["generate"] == 0
    assert "generate" in [s["key"] for s in trace.stages()]


def test_total_takes_wall_clock_when_larger_than_sum():
    trace = ProcessTrace(received_ns=1_000 * _MS, pipeline_start_ns=1_100 * _MS)
    trace.record_step("react_sql_agent", 1_000 * _MS)
    out = trace.to_dict(now_ns=3_500 * _MS)
    summed = sum(s["duration_ms"] for s in out["stages"])
    assert summed == 1_100  # 100 understand + 1000 generate
    assert out["total_ms"] == 2_500  # 3500 - 1000


def test_total_falls_back_to_sum_without_received_ns():
    trace = ProcessTrace()
    trace.record_step("react_sql_agent", 1_500 * _MS)
    out = trace.to_dict(now_ns=99_000 * _MS)
    assert out["total_ms"] == 1_500


def test_durations_are_rounded_to_non_negative_ms():
    trace = ProcessTrace(received_ns=0, pipeline_start_ns=1_400_000)  # 1.4ms
    trace.record_tool("retrieve", 2_600_000)  # 2.6ms
    trace.record_step("react_sql_agent", 2_600_000)
    stages = {s["key"]: s["duration_ms"] for s in trace.stages()}
    assert stages["understand"] == 1
    assert stages["retrieve"] == 3
    assert stages["generate"] == 0


def test_record_tool_other_bucket_and_negative_guard():
    trace = ProcessTrace()
    trace.record_tool("grep", 10 * _MS)
    trace.record_tool("read_turn", 5 * _MS)
    assert trace.other_tool_ns == 15 * _MS
    trace.record_tool("retrieve", -10)
    assert trace.retrieve_ns == 0


def test_record_step_respond_variants():
    for name in ("format_and_respond", "unconstructable_sql_response"):
        trace = ProcessTrace()
        trace.record_step(name, 300 * _MS)
        assert trace.saw_respond is True
        assert trace.respond_ns == 300 * _MS
        stages = {s["key"]: s["duration_ms"] for s in trace.stages()}
        assert stages["respond"] == 300


def test_charts_stage_when_with_charts_and_chart_ns_set():
    trace = ProcessTrace(received_ns=0, pipeline_start_ns=0)
    trace.record_step("react_sql_agent", 100 * _MS)
    trace.chart_ns = 250 * _MS
    assert "visualize" not in {s["key"] for s in trace.stages()}
    out = trace.to_dict(now_ns=500 * _MS, with_charts=True)
    assert [s["key"] for s in out["stages"]] == ["understand", "generate", "visualize"]
    assert out["stages"][-1]["duration_ms"] == 250
    assert out["total_ms"] >= sum(s["duration_ms"] for s in out["stages"])


def test_with_visualize_appends_and_retotals():
    base = {
        "total_ms": 1_000,
        "stages": [
            {"key": "understand", "label": STAGE_LABELS["understand"], "duration_ms": 100},
            {"key": "generate", "label": STAGE_LABELS["generate"], "duration_ms": 900},
        ],
    }
    out = with_visualize(base, visual_ms=2_110, total_ms=3_120)
    assert out["stages"][-1] == {
        "key": "visualize",
        "label": "Building charts",
        "duration_ms": 2_110,
    }
    assert out["total_ms"] == 3_120
    # base is not mutated
    assert len(base["stages"]) == 2
    # never decreases below the previous total
    assert with_visualize(base, visual_ms=10, total_ms=50)["total_ms"] == 1_000
    assert with_visualize(None, visual_ms=10, total_ms=50) is None
