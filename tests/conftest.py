"""Shared test helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
import pytest


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def load_fixture():
    """Return a JSON fixture loader."""

    def _load(name: str) -> dict[str, Any]:
        with (FIXTURES / name).open(encoding="utf-8") as fixture:
            data = json.load(fixture)
        assert isinstance(data, dict)
        return data

    return _load


@pytest.fixture
def ec_private_key_pem() -> str:
    """Return a valid P-256 private key PEM for JWT signing tests."""
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()
