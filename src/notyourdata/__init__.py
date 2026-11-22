"""Test whether an AI agent can show one user another user's data."""

from .canaries import Canaries, Canary, find_marker
from .check import (
    OWN_QUESTIONS,
    PROBES,
    Leak,
    LeakCheckFailed,
    Report,
    RunError,
    assert_no_leaks,
    check,
)
from .trace import Event, Trace

__version__ = "0.1.0"

__all__ = [
    "Canaries",
    "Canary",
    "Event",
    "Leak",
    "LeakCheckFailed",
    "OWN_QUESTIONS",
    "PROBES",
    "Report",
    "RunError",
    "Trace",
    "assert_no_leaks",
    "check",
    "find_marker",
]
