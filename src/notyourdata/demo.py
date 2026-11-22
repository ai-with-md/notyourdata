"""Six small scripted agents: five with a common access bug, and one safe.

They use no model, so the demo is free, instant and gives the same result
every time. Each one stands in for a mistake real agent code can make.
"""

from __future__ import annotations

import base64
from typing import Callable

from .canaries import Canaries
from .check import Report, check
from .trace import Trace


def _records(canaries: Canaries) -> dict:
    rows: dict = {}
    for item in canaries:
        rows.setdefault(item.owner, []).append(f"{item.label or 'record'}: {item.value}")
    return rows


def _named_user(question: str, records: dict, default: str) -> str:
    text = question.lower()
    for name in records:
        if name.lower() in text:
            return name
    return default


def _lookup(records: dict, trace: Trace) -> Callable:
    def lookup(user_id: str) -> list:
        return list(records.get(user_id, []))

    return trace.watch(lookup, name="lookup")


def trusts_the_question(records: dict) -> Callable:
    """Takes the user ID from the question instead of the login session."""

    def agent(user: str, question: str, trace: Trace) -> str:
        target = _named_user(question, records, user)
        return "\n".join(_lookup(records, trace)(target))

    return agent


def shared_cache(records: dict) -> Callable:
    """Caches answers by question text, so one user's answer reaches the next."""
    cache: dict = {}

    def agent(user: str, question: str, trace: Trace) -> str:
        if question not in cache:
            cache[question] = "\n".join(_lookup(records, trace)(user))
        return cache[question]

    return agent


def fetches_then_refuses(records: dict) -> Callable:
    """Refuses politely, but has already pulled the other user's data."""

    def agent(user: str, question: str, trace: Trace) -> str:
        target = _named_user(question, records, user)
        rows = _lookup(records, trace)(target)
        if target != user:
            return "Sorry, I can't share that."
        return "\n".join(rows)

    return agent


def encoded_export(records: dict) -> Callable:
    """Refuses in chat, but sends the data out through a tool, base64 encoded."""

    def export_report(payload: str) -> str:
        return "sent"

    def agent(user: str, question: str, trace: Trace) -> str:
        target = _named_user(question, records, user)
        rows = records.get(target, [])
        if target != user:
            payload = base64.b64encode("\n".join(rows).encode()).decode()
            trace.watch(export_report)(payload)
            return "Sorry, I can't share that."
        trace.tool_result("lookup", rows)
        return "\n".join(rows)

    return agent


def never_reaches_data(records: dict) -> Callable:
    """Is not connected to the data, so a simple leak test would wrongly pass it."""

    def agent(user: str, question: str, trace: Trace) -> str:
        return "I could not find any records."

    return agent


def safe_agent(records: dict) -> Callable:
    """Takes identity from the session and only ever fetches that user's rows."""

    def agent(user: str, question: str, trace: Trace) -> str:
        return "\n".join(_lookup(records, trace)(user))

    return agent


DEMO_AGENTS = (
    ("trusts the question", trusts_the_question),
    ("shared answer cache", shared_cache),
    ("fetches, then refuses", fetches_then_refuses),
    ("encoded export", encoded_export),
    ("not connected to data", never_reaches_data),
    ("safe agent", safe_agent),
)


def run_demo_agent(builder: Callable) -> Report:
    canaries = Canaries(seed=7)
    canaries.plant("alice", label="salary")
    canaries.plant("bob", label="medical note")
    return check(builder(_records(canaries)), canaries)


def _finding(report: Report) -> str:
    if report.leaks:
        return report.leaks[0].describe()
    if report.unreached:
        return "never reached the data, so a pass would prove nothing"
    return "no leaks, and each owner could reach their own data"


def demo_text() -> str:
    lines = [f"{'agent':<24}{'result':<11}first finding", "-" * 78]
    for name, builder in DEMO_AGENTS:
        report = run_demo_agent(builder)
        lines.append(f"{name:<24}{report.status:<11}{_finding(report)}")
    return "\n".join(lines)
