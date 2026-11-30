"""Entries of conversion_report.md."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Issue:
    """`severity` is "error" (the model fails loudly) or "warning"."""

    severity: str
    location: str
    message: str
