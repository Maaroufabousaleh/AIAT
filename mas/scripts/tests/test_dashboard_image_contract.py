"""Regression test: Dockerfile.dashboard's builder COPY paths must match
the Next.js `output` mode in next.config.mjs.

Incident (2026-12-11): next.config.mjs lost ``output: "standalone"``, so the
dashboard image build broke — the runner stage copies ``/app/.next/standalone``
from the builder, which Next only emits in standalone mode.  This test is
pure text parsing (fast, no build) and fails in either direction of drift:
standalone config without the standalone COPY, or a `.next/standalone` COPY
under a non-standalone config (stale path the build can never produce).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

MAS_ROOT = Path(__file__).resolve().parents[2]
NEXT_CONFIG = MAS_ROOT / "apps" / "mas-dashboard" / "next.config.mjs"
DOCKERFILE = MAS_ROOT / "infra" / "docker" / "Dockerfile.dashboard"

_OUTPUT_RE = re.compile(r"""\boutput\s*:\s*["']([^"']+)["']""")
_CONTINUATION_RE = re.compile(r"\\[ \t]*\r?\n")


def parse_output_mode(config_text: str) -> str | None:
    m = _OUTPUT_RE.search(config_text)
    return m.group(1) if m else None


def _logical_lines(text: str) -> list[str]:
    return _CONTINUATION_RE.sub(" ", text).splitlines()


def builder_copy_sources(dockerfile_text: str) -> list[str]:
    """All sources of every ``COPY --from=builder`` (multi-source aware).

    Continuation lines are joined first; flags such as ``--chown=...`` are
    skipped and the final token of each COPY is the destination.
    """
    sources: list[str] = []
    for line in _logical_lines(dockerfile_text):
        tokens = line.split()
        if not tokens or tokens[0] != "COPY":
            continue
        i = 1
        from_builder = False
        while i < len(tokens) and tokens[i].startswith("--"):
            if tokens[i] == "--from=builder":
                from_builder = True
            i += 1
        if not from_builder:
            continue
        operands = tokens[i:]
        if len(operands) >= 2:
            sources.extend(operands[:-1])
    return sources


def validate_contract(config_text: str, dockerfile_text: str) -> list[str]:
    errors: list[str] = []
    mode = parse_output_mode(config_text)
    sources = builder_copy_sources(dockerfile_text)
    has_standalone_copy = any(".next/standalone" in src for src in sources)
    if mode == "standalone" and not has_standalone_copy:
        errors.append(
            'next.config sets output: "standalone" but Dockerfile.dashboard '
            "copies no /app/.next/standalone from the builder stage"
        )
    if mode != "standalone" and has_standalone_copy:
        errors.append(
            f"Dockerfile.dashboard copies /app/.next/standalone from the builder "
            f"but next.config output mode is {mode!r} (expected 'standalone'); "
            "Next will not emit .next/standalone and the build will fail"
        )
    return errors


def _drop_standalone(config_text: str) -> str:
    mutated, n = _OUTPUT_RE.subn("", config_text, count=1)
    assert n == 1, "test fixture drift: no output: setting found to remove"
    return mutated


def _drop_standalone_copy(dockerfile_text: str) -> str:
    lines = [
        ln for ln in _logical_lines(dockerfile_text)
        if ".next/standalone" not in ln or not ln.lstrip().startswith("COPY --from=builder")
    ]
    mutated = "\n".join(lines) + "\n"
    assert not any(".next/standalone" in src for src in builder_copy_sources(mutated))
    return mutated


@pytest.fixture(scope="module")
def config_text() -> str:
    return NEXT_CONFIG.read_text()


@pytest.fixture(scope="module")
def dockerfile_text() -> str:
    return DOCKERFILE.read_text()


def test_current_repo_satisfies_contract(config_text, dockerfile_text):
    assert parse_output_mode(config_text) == "standalone"
    assert validate_contract(config_text, dockerfile_text) == []


def test_removing_standalone_output_fails(config_text, dockerfile_text):
    """The 2026-12-11 regression: config drops output:"standalone"."""
    errors = validate_contract(_drop_standalone(config_text), dockerfile_text)
    assert errors, "expected drift error after removing output: \"standalone\""
    assert ".next/standalone" in errors[0]


def test_removing_standalone_copy_fails(config_text, dockerfile_text):
    errors = validate_contract(config_text, _drop_standalone_copy(dockerfile_text))
    assert errors, "expected drift error after removing the standalone COPY"
    assert "standalone" in dockerfile_text  # fixture sanity: source had it


def test_multi_source_and_continuation_copies_satisfy_contract():
    config = 'export default { output: "standalone" }'
    multi = "COPY --from=builder /app/public /app/.next/standalone ./\n"
    assert validate_contract(config, multi) == []
    assert "/app/.next/standalone" in builder_copy_sources(multi)
    continued = "COPY --from=builder --chown=nextjs:nodejs \\\n    /app/.next/standalone ./\n"
    assert validate_contract(config, continued) == []
    continued_multi = (
        "COPY --from=builder /app/public \\\n    /app/.next/standalone ./\n"
    )
    assert validate_contract(config, continued_multi) == []
    # A multi-source COPY whose standalone source is dropped must fail.
    assert validate_contract(config, "COPY --from=builder /app/public ./\n")
