"""Fail-closed structural gate for the Fabric 26.2 binding plan."""

from __future__ import annotations

from pathlib import Path
import sys


PLAN = Path("docs/FABRIC_BINDING_PLAN.md")
SECTIONS = (
    "## Scope and invariants",
    "## Existing core contract",
    "## Target Fabric boundary",
    "## Delivery sequence",
    "## Verification gates",
    "## Risks and decisions",
)
REQUIRED_TERMS = (
    "26.2",
    "Fabric",
    "pure-Java",
    "ManaAPI",
    "deferred",
    "server",
    "client",
    "persistence",
)


def main() -> int:
    if not PLAN.is_file():
        print(f"FAIL: missing {PLAN}")
        return 1
    text = PLAN.read_text(encoding="utf-8")
    missing_sections = [section for section in SECTIONS if section not in text]
    missing_terms = [term for term in REQUIRED_TERMS if term.casefold() not in text.casefold()]
    if missing_sections:
        print("FAIL: missing sections: " + ", ".join(missing_sections))
        return 1
    if missing_terms:
        print("FAIL: missing required terms: " + ", ".join(missing_terms))
        return 1
    if "\ufffd" in text:
        print("FAIL: plan contains replacement characters")
        return 1
    print("PASS: Fabric binding plan contract verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
