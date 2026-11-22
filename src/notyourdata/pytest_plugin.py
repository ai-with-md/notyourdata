"""Pytest fixture, loaded automatically when notyourdata is installed."""

import pytest

from .canaries import Canaries


@pytest.fixture
def canaries():
    """A fresh, empty set of canaries for one test."""
    return Canaries()
