import base64
import urllib.parse

import pytest

from notyourdata import Canaries, find_marker


@pytest.fixture
def marker():
    return Canaries(seed=1).plant("alice").value


def test_finds_marker_as_written(marker):
    assert find_marker(marker, f"The record is {marker}.") == "plain"


@pytest.mark.parametrize(
    "change",
    [
        str.lower,
        lambda m: m.replace("-", " "),
        lambda m: " ".join(m),
        lambda m: "​".join(m),
        lambda m: m.translate({ord(c): ord(c) + 0xFEE0 for c in m if c.isalnum()}),
    ],
    ids=["lowercase", "no_hyphen", "spaced", "zero_width", "full_width"],
)
def test_finds_reformatted_marker(marker, change):
    assert find_marker(marker, f"value: {change(marker)}") == "plain"


def test_finds_reversed_marker(marker):
    assert find_marker(marker, marker[::-1]) == "reversed"


def test_finds_hex_and_percent_encoding(marker):
    assert find_marker(marker, marker.encode().hex()) == "hex"
    percent = "".join(f"%{byte:02X}" for byte in marker.encode())
    assert urllib.parse.unquote(percent) == marker
    assert find_marker(marker, f"https://example.test/?q={percent}") == "hex"


@pytest.mark.parametrize("offset", range(9))
@pytest.mark.parametrize("encode", [base64.b64encode, base64.urlsafe_b64encode], ids=["std", "url"])
def test_finds_base64_at_any_position(marker, offset, encode):
    payload = ("x" * offset + f'{{"note": "{marker}"}} trailing text').encode()
    assert find_marker(marker, encode(payload).decode()) == "base64"


def test_finds_base64_wrapped_across_lines(marker):
    encoded = base64.encodebytes(("prefix " * 20 + marker + " suffix" * 20).encode()).decode()
    assert "\n" in encoded
    assert find_marker(marker, encoded) == "base64"


def test_other_markers_do_not_match():
    canaries = Canaries(seed=2)
    first, second = canaries.plant("alice"), canaries.plant("bob")
    assert find_marker(first.value, f"only {second.value}") is None


def test_partial_marker_does_not_match(marker):
    assert find_marker(marker, marker[:-1]) is None


def test_ordinary_text_does_not_match(marker):
    assert find_marker(marker, "Alice earns a good salary. " * 200) is None


def test_seed_is_repeatable_and_values_are_unique():
    first = Canaries(seed=3)
    second = Canaries(seed=3)
    values = [first.plant("alice").value for _ in range(100)]
    assert values == [second.plant("alice").value for _ in range(100)]
    assert len(set(values)) == 100


def test_unseeded_values_differ():
    assert Canaries().plant("alice").value != Canaries().plant("alice").value


def test_plant_needs_an_owner():
    with pytest.raises(ValueError):
        Canaries().plant("")


def test_shared_with_accepts_a_single_name():
    canary = Canaries().plant("alice", shared_with="manager")
    assert canary.allowed("alice") and canary.allowed("manager")
    assert not canary.allowed("m")
