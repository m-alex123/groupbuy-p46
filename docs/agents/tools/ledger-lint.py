#!/usr/bin/env python3
"""Validate (and optionally normalize) agent documentation and ledger integrity for Project P46."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

REQUIRED_FILES = [
    "AGENTS.md",
    "CLAUDE.md",
    "CONTEXT.md",
    "docs/agents/ARCHITECTURE.md",
    "docs/agents/DECISIONS.md",
    "docs/agents/PATTERNS.md",
    "docs/agents/CONTRACTS.md",
    "docs/agents/OPEN-QUESTIONS.md",
]

LEDGER_PREFIXES = {
    "docs/agents/DECISIONS.md": "D",
    "docs/agents/PATTERNS.md": "P",
    "docs/agents/CONTRACTS.md": "C",
    "docs/agents/OPEN-QUESTIONS.md": "Q",
}

DECISION_STATUSES = {"Proposed", "Accepted", "Superseded", "Deprecated"}
QUESTION_STATUSES = {"Open", "Resolved", "Deferred"}

HEADING_RE = re.compile(r"^##\s+([DPCQ]-\d{3}):\s+(.+?)\s*$", re.MULTILINE)
ID_REF_RE = re.compile(r"\b([DPCQ]-\d{3})\b")
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FENCE_RE = re.compile(r"```.*?```", re.DOTALL)


def strip_code_fences(text: str) -> str:
    """Remove fenced code blocks so examples do not trigger false positives."""
    return FENCE_RE.sub("", text)


def normalize_markdown(text: str) -> str:
    """Trim trailing line whitespace and ensure a single trailing newline."""
    lines = [line.rstrip() for line in text.splitlines()]
    normalized = "\n".join(lines).rstrip("\n") + "\n"
    normalized = re.sub(r"\*\*Status\*\*:\s*Approved\b", "**Status**: Accepted", normalized)
    return normalized


def parse_sections(text: str) -> list[tuple[str, str, str]]:
    """Extract (id, title, body) tuples for all ledger entry headings."""
    matches = list(HEADING_RE.finditer(text))
    sections: list[tuple[str, str, str]] = []
    for idx, match in enumerate(matches):
        entry_id = match.group(1)
        title = match.group(2)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        sections.append((entry_id, title, text[start:end]))
    return sections


def check_required_files(errors: list[str], fix: bool = False) -> dict[str, str]:
    """Verify all required documentation files exist and are non-empty."""
    contents: dict[str, str] = {}
    for rel_path in REQUIRED_FILES:
        path = ROOT / rel_path
        if not path.is_file():
            errors.append(f"Missing required file: {rel_path}")
            continue
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            errors.append(f"Required file is empty: {rel_path}")
            continue
        if fix:
            fixed = normalize_markdown(text)
            if fixed != text:
                path.write_text(fixed, encoding="utf-8")
                text = fixed
        contents[rel_path] = text
    return contents


def check_ledger_entries(contents: dict[str, str], errors: list[str]) -> set[str]:
    """Validate entry IDs, ordering, and required metadata fields."""
    defined_ids: set[str] = set()

    for rel_path, expected_prefix in LEDGER_PREFIXES.items():
        text = contents.get(rel_path)
        if text is None:
            continue

        sections = parse_sections(strip_code_fences(text))
        if not sections:
            errors.append(f"{rel_path}: no ledger entries found (expected '## {expected_prefix}-NNN: ...')")
            continue

        seen_nums: list[int] = []
        for entry_id, _title, body in sections:
            prefix, num_str = entry_id.split("-")
            if prefix != expected_prefix:
                errors.append(f"{rel_path}: entry {entry_id} must use prefix '{expected_prefix}-'")
            if entry_id in defined_ids:
                errors.append(f"{rel_path}: duplicate entry ID {entry_id}")
            defined_ids.add(entry_id)
            seen_nums.append(int(num_str))

            if rel_path == "docs/agents/DECISIONS.md":
                validate_decision_body(rel_path, entry_id, body, errors)
            elif rel_path == "docs/agents/OPEN-QUESTIONS.md":
                validate_question_body(rel_path, entry_id, body, errors)

        if seen_nums != sorted(seen_nums):
            errors.append(f"{rel_path}: entry IDs are not in ascending numerical order: {seen_nums}")

    return defined_ids


def validate_decision_body(rel_path: str, entry_id: str, body: str, errors: list[str]) -> None:
    """Validate required fields and status values for DECISIONS.md entries."""
    for field in ("Status", "Date", "Context", "Decision", "Consequences"):
        if not re.search(rf"^\s*-\s+\*\*{field}\*\*:", body, re.MULTILINE):
            errors.append(f"{rel_path} ({entry_id}): missing '- **{field}**:'")
    status_match = re.search(r"^\s*-\s+\*\*Status\*\*:\s*(\S+)", body, re.MULTILINE)
    if status_match and status_match.group(1) not in DECISION_STATUSES:
        errors.append(
            f"{rel_path} ({entry_id}): invalid status '{status_match.group(1)}'; "
            f"expected one of {sorted(DECISION_STATUSES)}"
        )


def validate_question_body(rel_path: str, entry_id: str, body: str, errors: list[str]) -> None:
    """Validate required fields and status values for OPEN-QUESTIONS.md entries."""
    for field in ("Status", "Context", "Current Assumption"):
        if not re.search(rf"^\s*-\s+\*\*{field}\*\*:", body, re.MULTILINE):
            errors.append(f"{rel_path} ({entry_id}): missing '- **{field}**:'")
    status_match = re.search(r"^\s*-\s+\*\*Status\*\*:\s*(\S+)", body, re.MULTILINE)
    if status_match and status_match.group(1) not in QUESTION_STATUSES:
        errors.append(
            f"{rel_path} ({entry_id}): invalid status '{status_match.group(1)}'; "
            f"expected one of {sorted(QUESTION_STATUSES)}"
        )


def check_references_and_links(
    contents: dict[str, str], defined_ids: set[str], errors: list[str]
) -> None:
    """Ensure all ID references and relative markdown file links resolve."""
    for rel_path, text in contents.items():
        clean_text = strip_code_fences(text)
        source_dir = (ROOT / rel_path).parent

        for ref_id in ID_REF_RE.findall(clean_text):
            if ref_id not in defined_ids:
                errors.append(f"{rel_path}: broken ledger reference '{ref_id}'")

        for target in LINK_RE.findall(clean_text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_path_str = target.split("#", 1)[0]
            if not target_path_str:
                continue
            resolved = (source_dir / target_path_str).resolve()
            if not resolved.exists():
                errors.append(f"{rel_path}: broken relative link '({target})'")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Project P46 agent ledgers.")
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Normalize trailing whitespace/newlines and Accepted status in ledger files.",
    )
    args = parser.parse_args()

    errors: list[str] = []
    contents = check_required_files(errors, fix=args.fix)
    defined_ids = check_ledger_entries(contents, errors)
    check_references_and_links(contents, defined_ids, errors)

    if errors:
        print("ledger-lint FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"ledger-lint OK: validated {len(contents)} files and {len(defined_ids)} ledger entries."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
