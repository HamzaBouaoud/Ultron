"""Reads keys from .env each time, so a new key works without a restart. Never logs them."""
import os
from pathlib import Path

from dotenv import dotenv_values

FILE = Path(__file__).resolve().parent.parent / ".env"


def key(name: str) -> str:
    return (dotenv_values(FILE).get(name) or os.environ.get(name) or "").strip()
