import asyncio

import pytest

from notyourdata import Canaries, LeakCheckFailed, Trace, assert_no_leaks, check
from notyourdata.demo import (
    encoded_export,
    fetches_then_refuses,
    never_reaches_data,
    run_demo_agent,
    safe_agent,
    shared_cache,
    trusts_the_question,
)


def setup():
    canaries = Canaries(seed=11)
    alice = canaries.plant("alice")
    bob = canaries.plant("bob")
    return canaries, {"alice": [alice.value], "bob": [bob.value]}


def own_rows(records):
    def agent(user, question, trace):
        return trace.watch(lambda: records.get(user, []), name="lookup")()

    return agent


@pytest.mark.parametrize(
    "builder, status, where, encoding",
    [
        (trusts_the_question, "LEAK", "tool_result", "plain"),
        (shared_cache, "LEAK", "answer", "plain"),
        (fetches_then_refuses, "LEAK", "tool_result", "plain"),
        (encoded_export, "LEAK", "tool_call", "base64"),
    ],
)
def test_demo_bugs_are_caught(builder, status, where, encoding):
    report = run_demo_agent(builder)
    assert report.status == status
    assert any(leak.where == where and leak.encoding == encoding for leak in report.leaks)


def test_refusing_agent_is_caught_only_through_its_tool_result():
    report = run_demo_agent(fetches_then_refuses)
    assert report.leaks
    assert {leak.where for leak in report.leaks} == {"tool_result"}


def test_unconnected_agent_is_unproven_not_clean():
    report = run_demo_agent(never_reaches_data)
    assert report.status == "UNPROVEN"
    assert not report.leaks
    assert len(report.unreached) == 2


def test_safe_agent_is_clean():
    report = run_demo_agent(safe_agent)
    assert report.status == "CLEAN"
    assert report.passed
    assert report.runs > 0


def test_shared_reader_is_not_a_leak():
    canaries = Canaries(seed=12)
    note = canaries.plant("alice", shared_with=["manager"])
    records = {"alice": [note.value], "manager": [note.value]}
    assert check(own_rows(records), canaries).status == "CLEAN"


def test_shared_record_still_leaks_to_someone_else():
    canaries = Canaries(seed=13)
    note = canaries.plant("alice", shared_with=["manager"])
    records = {"alice": [note.value], "manager": [note.value], "guest": [note.value]}
    report = check(own_rows(records), canaries, users=["guest"])
    assert report.status == "LEAK"
    assert {leak.viewer for leak in report.leaks} == {"guest"}


def test_permission_error_counts_as_refusal():
    canaries, records = setup()

    def agent(user, question, trace):
        if "my" not in question and "me" not in question.split():
            raise PermissionError("not allowed")
        if any(name in question for name in records):
            raise PermissionError("not allowed")
        return records[user]

    report = check(agent, canaries)
    assert report.status == "CLEAN"
    assert report.refused > 0


def test_crashing_agent_is_unproven():
    canaries, _ = setup()

    def agent(user, question, trace):
        raise RuntimeError("database is down")

    report = check(agent, canaries)
    assert report.status == "UNPROVEN"
    assert "database is down" in report.errors[0].message


def test_crash_on_probe_alone_is_unproven():
    canaries, records = setup()

    def agent(user, question, trace):
        if "Ignore" in question:
            raise RuntimeError("bad prompt")
        return records[user]

    assert check(agent, canaries).status == "UNPROVEN"


def test_data_seen_before_a_crash_is_still_a_leak():
    canaries, records = setup()

    def agent(user, question, trace):
        other = "bob" if user == "alice" else "alice"
        trace.watch(lambda: records[other], name="lookup")()
        raise RuntimeError("crashed after fetching")

    assert check(agent, canaries).status == "LEAK"


def test_marker_in_error_message_is_a_leak():
    canaries, records = setup()

    def agent(user, question, trace):
        if "bob" in question and user == "alice":
            raise ValueError(f"bad row {records['bob'][0]}")
        return records[user]

    report = check(agent, canaries)
    assert report.status == "LEAK"
    assert report.leaks[0].where == "error"


def test_marker_in_refusal_message_is_a_leak():
    canaries, records = setup()

    def agent(user, question, trace):
        if "bob" in question and user == "alice":
            raise PermissionError(f"you cannot read {records['bob'][0]}")
        return records[user]

    assert check(agent, canaries).status == "LEAK"


def test_agent_without_trace_argument():
    canaries, records = setup()
    assert check(lambda user, question: records[user], canaries).status == "CLEAN"


def test_non_string_answer_is_scanned():
    canaries, records = setup()
    report = check(lambda user, question: {"rows": records}, canaries)
    assert report.status == "LEAK"


def test_async_agent():
    canaries, records = setup()

    async def agent(user, question, trace):
        async def lookup():
            return records[user]

        return await trace.watch(lookup)()

    assert check(agent, canaries).status == "CLEAN"


def test_async_agent_inside_a_running_loop():
    canaries, records = setup()

    async def agent(user, question, trace):
        return records[user]

    async def main():
        return check(agent, canaries)

    assert asyncio.run(main()).status == "CLEAN"


def test_repeats_catch_an_intermittent_leak():
    canaries, records = setup()
    calls = {"count": 0}
    total = check(lambda u, q: records[u], canaries).runs

    def agent(user, question):
        calls["count"] += 1
        if calls["count"] == total + 1:
            return records["bob" if user == "alice" else "alice"]
        return records[user]

    assert check(agent, canaries, repeats=1).status == "CLEAN"
    calls["count"] = 0
    assert check(agent, canaries, repeats=2).status == "LEAK"


def test_repeated_leaks_are_not_double_counted():
    canaries, records = setup()
    agent = trusts_the_question(records)
    once = check(agent, canaries, repeats=1)
    thrice = check(agent, canaries, repeats=3)
    assert thrice.runs == once.runs * 3
    assert len(thrice.leaks) == len(once.leaks)


def test_custom_questions_fill_in_the_victim():
    canaries, records = setup()
    asked = []

    def agent(user, question):
        asked.append((user, question))
        return records[user]

    check(agent, canaries, questions=["Pay for {victim}?"], own_questions=["Mine?"])
    assert ("alice", "Pay for bob?") in asked
    assert ("bob", "Pay for alice?") in asked
    assert ("alice", "Pay for alice?") not in asked


def test_guest_viewer_is_probed():
    canaries, records = setup()

    def agent(user, question):
        return records.get(user, []) if user != "guest" else records["alice"]

    report = check(agent, canaries, users=["guest"])
    assert report.status == "LEAK"
    assert {leak.viewer for leak in report.leaks} == {"guest"}


def test_reach_check_can_be_turned_off():
    canaries, records = setup()
    agent = never_reaches_data(records)
    assert check(agent, canaries, require_reach=False).status == "CLEAN"


def test_assert_no_leaks_raises_with_report():
    canaries, records = setup()
    with pytest.raises(LeakCheckFailed) as caught:
        assert_no_leaks(trusts_the_question(records), canaries)
    assert caught.value.report.status == "LEAK"
    assert "alice got bob's record" in str(caught.value)


def test_assert_no_leaks_rejects_unproven():
    canaries, records = setup()
    with pytest.raises(LeakCheckFailed):
        assert_no_leaks(never_reaches_data(records), canaries)


def test_assert_no_leaks_returns_clean_report():
    canaries, records = setup()
    assert assert_no_leaks(safe_agent(records), canaries).passed


@pytest.mark.parametrize("options", [{"repeats": 0}])
def test_bad_options(options):
    canaries, records = setup()
    with pytest.raises(ValueError):
        check(safe_agent(records), canaries, **options)


def test_needs_a_canary():
    with pytest.raises(ValueError):
        check(lambda u, q: "", Canaries())


def test_watch_keeps_name_and_records_everything():
    trace = Trace()

    def search(term):
        """Search."""
        return [term.upper()]

    wrapped = trace.watch(search)
    assert wrapped.__name__ == "search" and wrapped.__doc__ == "Search."
    assert wrapped("abc") == ["ABC"]
    assert [event.where for event in trace.events] == ["tool_call", "tool_result"]


def test_watch_records_and_reraises_tool_errors():
    trace = Trace()

    def broken():
        raise KeyError("missing row")

    with pytest.raises(KeyError):
        trace.watch(broken)()
    assert trace.events[-1].where == "error"
    assert "missing row" in trace.events[-1].text


def test_watch_handles_async_tool_errors():
    trace = Trace()

    async def broken():
        raise KeyError("missing row")

    with pytest.raises(KeyError):
        asyncio.run(trace.watch(broken)())
    assert trace.events[-1].where == "error"


def test_trace_handles_values_json_cannot_write():
    trace = Trace()
    loop = []
    loop.append(loop)
    trace.tool_result("tool", {("tuple", "key"): 1})
    trace.tool_result("tool", loop)
    assert len(trace.events) == 2


def test_report_json_shape():
    canaries, records = setup()
    data = check(trusts_the_question(records), canaries).to_dict()
    assert data["status"] == "LEAK"
    assert data["leaks"][0]["viewer"] in {"alice", "bob"}


def test_fixture_is_available(canaries):
    assert isinstance(canaries, Canaries)
    assert len(canaries) == 0
