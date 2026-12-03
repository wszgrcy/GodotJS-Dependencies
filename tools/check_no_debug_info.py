#!/usr/bin/env python3
"""Check that a generated ninja build compiles nothing with C++ debug information.

Usage: python3 check_no_debug_info.py <build_dir>

The published bundles are static libraries that nothing ever debugs, and debug
information is the largest thing in them (the block that removes the flags in
prepare_node_build.sh has the measurements). The flags come from four different
places in Node's build files, so instead of trusting that all four were patched,
this reads what `./configure` actually generated and fails when any compiler call
still asks for debug information. Run it right after configure: it costs a second,
and the alternative is finding out from the asset-size guard two hours later.

Exits 1 and lists every statement that asks for debug information.
"""

import pathlib
import re
import sys

# Each entry is (regular expression for one command-line token, what to call it).
DEBUG_FLAGS = [
    (re.compile(r"^-g$"), "-g"),
    (re.compile(r"^-gdwarf"), "-gdwarf..."),
    (re.compile(r"^-g(coff|xcoff)$"), "-gcoff/-gxcoff"),
    (re.compile(r"^/Z[7iI]$"), "/Z7, /Zi or /ZI"),
]


def read_text(path):
    # Opened rather than Path.read_text() so the line endings stay exactly as the
    # build wrote them, which is what the statement join below depends on.
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def statements(text):
    """Yield (line_number, statement) with ninja's $-continuations joined back together."""
    joined = re.sub(r"(?<!\$)\$\s*\r?\n\s*", " ", text)
    for number, line in enumerate(joined.splitlines(), 1):
        yield number, line


def debug_tokens_in(line):
    found = []
    for token in line.split():
        for pattern, label in DEBUG_FLAGS:
            if pattern.match(token):
                found.append(label)
                break
    return found


def main(build_dir):
    root = pathlib.Path(build_dir)
    if not root.is_dir():
        print(f"check_no_debug_info: {root} is not a directory", file=sys.stderr)
        return 1

    ninja_files = sorted(root.rglob("*.ninja"))
    if not ninja_files:
        print(f"check_no_debug_info: no .ninja files under {root}", file=sys.stderr)
        return 1

    offenders = []
    for path in ninja_files:
        for number, line in statements(read_text(path)):
            labels = debug_tokens_in(line)
            if labels:
                offenders.append((path.relative_to(root), number, labels, line.strip()))

    print(
        f"check_no_debug_info: {len(ninja_files)} ninja file(s) read; "
        f"{len(offenders)} statement(s) ask for C++ debug information"
    )
    for where, number, labels, line in offenders[:40]:
        print(f"  {where}:{number}: {', '.join(sorted(set(labels)))}")
        print(f"      {line[:200]}")
    if len(offenders) > 40:
        print(f"  ... and {len(offenders) - 40} more")
    if offenders:
        print(
            "check_no_debug_info: the archives would ship with debug information in "
            "them. prepare_node_build.sh removes those flags from Node's build files; "
            "either it did not run, or this Node version moved the flags and its "
            "'no C++ debug information' block needs updating.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
