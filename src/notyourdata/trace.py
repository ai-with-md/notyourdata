"""Record what an agent sends to its tools and gets back."""

from __future__ import annotations

import functools
import inspect
import json
from dataclasses import dataclass
from typing import Any, Callable, Optional


def to_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    try:
        return json.dumps(value, default=str, ensure_ascii=False)
    except (TypeError, ValueError):
        return repr(value)


@dataclass(frozen=True)
class Event:
    """One piece of text seen during a run."""

    where: str  # answer, tool_call, tool_result or error
    text: str
    tool: Optional[str] = None


class Trace:
    """Passed to your agent on each run. Wrap tools with `watch`."""

    def __init__(self) -> None:
        self.events: list[Event] = []

    def tool_call(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.events.append(Event("tool_call", to_text({"args": args, "kwargs": kwargs}), name))

    def tool_result(self, name: str, result: Any) -> None:
        self.events.append(Event("tool_result", to_text(result), name))

    def answer(self, text: Any) -> None:
        self.events.append(Event("answer", to_text(text)))

    def error(self, text: Any, tool: Optional[str] = None) -> None:
        self.events.append(Event("error", to_text(text), tool))

    def watch(self, func: Callable, name: Optional[str] = None) -> Callable:
        """Wrap a sync or async tool so its arguments, results and errors are checked."""
        tool = name or getattr(func, "__name__", "tool")

        if inspect.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                self.tool_call(tool, *args, **kwargs)
                try:
                    result = await func(*args, **kwargs)
                except Exception as exc:
                    self.error(str(exc), tool)
                    raise
                self.tool_result(tool, result)
                return result

            return async_wrapper

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            self.tool_call(tool, *args, **kwargs)
            try:
                result = func(*args, **kwargs)
            except Exception as exc:
                self.error(str(exc), tool)
                raise
            self.tool_result(tool, result)
            return result

        return wrapper
