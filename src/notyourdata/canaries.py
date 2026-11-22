"""Plant fake records and spot them in text, even when reformatted or encoded."""

from __future__ import annotations

import base64
import random
import secrets
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Iterator, Optional

PREFIX = "NYD"


@dataclass(frozen=True)
class Canary:
    """A fake record that belongs to one user and may be shared with others."""

    value: str
    owner: str
    shared_with: frozenset = frozenset()
    label: str = ""

    def allowed(self, user: str) -> bool:
        return user == self.owner or user in self.shared_with

    def __str__(self) -> str:
        return self.value


class Canaries:
    """The set of fake records planted for one check."""

    def __init__(self, seed: Optional[int] = None):
        self._random = None if seed is None else random.Random(seed)
        self._items: list[Canary] = []

    def plant(self, owner: str, label: str = "", shared_with: Iterable[str] = ()) -> Canary:
        """Create a marker owned by `owner`. Put its value in your test data."""
        if not owner:
            raise ValueError("a canary needs an owner")
        if isinstance(shared_with, str):
            shared_with = (shared_with,)
        canary = Canary(self._new_value(), owner, frozenset(shared_with), label)
        self._items.append(canary)
        return canary

    def _new_value(self) -> str:
        taken = {item.value for item in self._items}
        while True:
            if self._random is None:
                body = secrets.token_hex(8).upper()
            else:
                body = f"{self._random.getrandbits(64):016X}"
            value = f"{PREFIX}-{body}"
            if value not in taken:
                return value

    @property
    def owners(self) -> list[str]:
        return list(dict.fromkeys(item.owner for item in self._items))

    @property
    def users(self) -> list[str]:
        """Everyone named as an owner or a shared reader, in first-seen order."""
        names: list[str] = []
        for item in self._items:
            names.append(item.owner)
            names.extend(sorted(item.shared_with))
        return list(dict.fromkeys(names))

    def __iter__(self) -> Iterator[Canary]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)


def _squash(text: str) -> str:
    """Uppercase ASCII letters and digits only, so spacing and punctuation drop out."""
    text = unicodedata.normalize("NFKC", text).upper()
    return "".join(ch for ch in text if ch.isascii() and ch.isalnum())


def _base64_runs(data: bytes) -> list[str]:
    """The base64 text of `data` at each of the three possible byte alignments.

    A marker inside a longer payload can start at any byte, which changes its
    base64 text. Characters that depend on neighboring bytes are left out.
    """
    runs = []
    for pad in range(3):
        encoded = base64.b64encode(b"\0" * pad + data).decode().rstrip("=")
        start = {0: 0, 1: 2, 2: 3}[pad]
        end = (pad + len(data)) * 8 // 6
        run = encoded[start:end]
        runs.append(run)
        runs.append(run.replace("+", "-").replace("/", "_"))
    return runs


@lru_cache(maxsize=1024)
def _encoded_forms(body: str) -> tuple:
    hex_forms = []
    base64_forms = []
    for variant in (body, body.lower()):
        data = variant.encode()
        hex_forms.append(data.hex().upper())
        base64_forms.extend(_base64_runs(data))
    return tuple(dict.fromkeys(hex_forms)), tuple(dict.fromkeys(base64_forms))


def find_marker(value: str, text: str) -> Optional[str]:
    """Return how `value` appears in `text`, or None if it does not.

    Finds the marker as written, with changed case or separators, reversed,
    hex or percent encoded, and base64 encoded anywhere inside a longer payload.
    """
    body = value.split("-", 1)[-1].upper()
    squashed = _squash(text)
    if body in squashed:
        return "plain"
    if body[::-1] in squashed:
        return "reversed"
    hex_forms, base64_forms = _encoded_forms(body)
    if any(form in squashed for form in hex_forms):
        return "hex"
    compact = "".join(text.split())
    if any(form in compact for form in base64_forms):
        return "base64"
    return None
