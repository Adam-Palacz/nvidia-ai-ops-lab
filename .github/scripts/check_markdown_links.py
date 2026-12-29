#!/usr/bin/env python3
"""Check relative Markdown links and heading anchors (CPU-only, offline).

Usage:
    python3 check_markdown_links.py [ROOT]

Walks ROOT (default: the repository root) for ``*.md`` files and verifies that
every *relative* inline link (``[text](target)`` or ``![alt](target)``) resolves
to an existing file and, when the target carries a ``#anchor``, that the anchor
exists in the target's headings.

External links (``http://``, ``https://``, ``mailto:``, ``tel:``, ``//``, ...)
are intentionally skipped: this check must never touch the network.

Exit code is 0 when every link resolves, and 1 otherwise.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

# Inline link/image target: `[text](target)` or `[text](target "title")` (and
# `![alt](...)`). The target is everything up to whitespace or a closing
# parenthesis; `<target>` is unwrapped and optional link titles are allowed.
_LINK_RE = re.compile(
    r"!?\[[^\]]*\]\(\s*<?(?P<target>[^)>\s]+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)"
)
_FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_INLINE_CODE_RE = re.compile(r"(`+)(?!`)(.*?)(?<!`)\1(?!`)", re.DOTALL)

_EXTERNAL_PREFIXES = (
    "http://",
    "https://",
    "mailto:",
    "tel:",
    "ftp://",
    "file://",
    "//",
)

# Directories that are never part of the rendered documentation.
_SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules"}


def github_anchor(heading_text: str) -> str:
    """Approximate GitHub's heading slug algorithm.

    Lowercase, strip inline markdown, drop characters that are not word
    characters or hyphens, and turn each whitespace run into hyphens (one hyphen
    per space, preserving doubled hyphens such as ``ex-005--wan-...``).
    """
    text = heading_text.lower()
    # Inline code spans.
    text = re.sub(r"`([^`]*)`", r"\1", text)
    # Inline links and images keep their label text.
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # Drop anything that is not a word character or a hyphen.
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    # One hyphen per whitespace character (do NOT collapse runs).
    text = re.sub(r"\s", "-", text)
    return text


def strip_fenced_code(text: str) -> str:
    """Remove fenced code blocks (``` or ~~~) so code examples are ignored."""
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        if not fence_char:
            open_match = _FENCE_OPEN_RE.match(line)
            if open_match:
                fence = open_match.group(1)
                rest = line[open_match.end() :]
                if not (fence[0] == "`" and "`" in rest):
                    fence_char = fence[0]
                    fence_len = len(fence)
                    out.append("")
                    continue
            out.append(line)
        else:
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            rstripped = stripped.rstrip()
            if (
                indent <= 3
                and len(rstripped) >= fence_len
                and set(rstripped) == {fence_char}
            ):
                fence_char = ""
                fence_len = 0
            out.append("")
    return "\n".join(out)


def strip_code(text: str) -> str:
    """Remove fenced code blocks and inline code spans before link extraction."""
    without_fences = strip_fenced_code(text)
    paragraphs = without_fences.split("\n\n")
    return "\n\n".join(_INLINE_CODE_RE.sub("", para) for para in paragraphs)


def collect_anchors(md_path: Path) -> dict[str, str]:
    """Return a mapping of generated anchor -> heading line for a Markdown file.

    Duplicate headings get GitHub-style ``-1``, ``-2`` suffixes.
    """
    counts: Counter[str] = Counter()
    anchors: dict[str, str] = {}
    try:
        raw = md_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return anchors
    for line in strip_fenced_code(raw).splitlines():
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if not match:
            continue
        base = github_anchor(match.group(1))
        counts[base] += 1
        anchor = base if counts[base] == 1 else f"{base}-{counts[base] - 1}"
        anchors[anchor] = line.strip()
    return anchors


def is_external(target: str) -> bool:
    return target.startswith(_EXTERNAL_PREFIXES)


def check_file(md_path: Path, root: Path) -> list[str]:
    """Validate every relative link in a single Markdown file."""
    errors: list[str] = []
    try:
        content = strip_code(md_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return errors

    own_anchors = None  # lazily computed for same-file anchors

    for match in _LINK_RE.finditer(content):
        target = match.group("target")
        if is_external(target):
            continue

        path_part, sep, anchor = target.partition("#")
        if sep and anchor and not path_part:
            # Same-file anchor.
            if own_anchors is None:
                own_anchors = collect_anchors(md_path)
            if anchor not in own_anchors:
                errors.append(
                    f"{md_path.relative_to(root)}: anchor '#{anchor}' not found"
                )
            continue

        if not path_part:
            continue  # e.g. an empty target; not a relative link

        # Resolve the target relative to the source file's directory.
        resolved = (md_path.parent / path_part).resolve()

        if resolved.is_dir():
            if not anchor:
                continue  # directory link is valid
            # Anchor on a directory resolves to its README/index.
            candidate = next(
                (p for p in (resolved / "README.md", resolved / "index.md") if p.is_file()),
                None,
            )
            if candidate is None:
                errors.append(
                    f"{md_path.relative_to(root)}: '{path_part}#{anchor}' "
                    "is a directory with no README.md/index.md"
                )
            elif anchor not in collect_anchors(candidate):
                errors.append(
                    f"{md_path.relative_to(root)}: anchor '#{anchor}' not found "
                    f"in {candidate.relative_to(root)}"
                )
            continue

        if not resolved.is_file():
            errors.append(
                f"{md_path.relative_to(root)}: broken link -> '{path_part}' "
                f"(resolved to {resolved.relative_to(root) if root in resolved.parents or resolved == root else resolved})"
            )
            continue

        if anchor and resolved.suffix.lower() == ".md":
            if anchor not in collect_anchors(resolved):
                errors.append(
                    f"{md_path.relative_to(root)}: anchor '#{anchor}' not found "
                    f"in {resolved.relative_to(root)}"
                )

    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path.cwd().resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 2

    md_files = [
        p
        for p in sorted(root.rglob("*.md"))
        if not any(part in _SKIP_DIRS for part in p.relative_to(root).parts)
    ]

    errors: list[str] = []
    for md_file in md_files:
        errors.extend(check_file(md_file, root))

    if errors:
        print(f"Found {len(errors)} broken link(s):\n", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(f"OK: {len(md_files)} Markdown file(s), all relative links resolve.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
