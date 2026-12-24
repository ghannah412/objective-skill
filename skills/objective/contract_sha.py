#!/usr/bin/env python3
"""Contract-section hash for /objective punch lists.

Single source of truth for the freeze hash: the skill stamps it at approval,
the objective-evaluator recomputes it before grading. Checkbox state is
normalized so marking items [x] never changes the hash; any edit to the
criteria, verify steps, or proof fields does.

Usage: contract_sha.py <punchlist.md>   -> prints the sha256 hex digest
Exit 2 if the file has no `## Contract` section.
"""
import hashlib
import re
import sys


def contract_sha(path):
    text = open(path, encoding="utf-8").read()
    m = re.search(r"^## Contract\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        return None
    body = re.sub(r"(?m)^- \[[xX ]\]", "- [ ]", m.group(1))
    body = "\n".join(line.rstrip() for line in body.strip().splitlines())
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: contract_sha.py <punchlist.md>", file=sys.stderr)
        sys.exit(1)
    digest = contract_sha(sys.argv[1])
    if digest is None:
        print("no '## Contract' section found", file=sys.stderr)
        sys.exit(2)
    print(digest)
