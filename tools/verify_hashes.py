"""Check the file hashes quoted in the pre-registrations and results documents against this checkout.

    python tools/verify_hashes.py

The hashes were taken on the Windows working copy, where files have CRLF line endings. Git stores LF, so a checkout
on Linux or macOS has different bytes. This script hashes each file with its line endings converted to CRLF, which
reproduces the recorded value whatever the checkout's line endings are.

Two files differ from their registered hash by documented edits (see the documents named below); for those the
script also reports the hash after the edit.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# file: (registered hash prefix, where it is quoted, documented later hash prefix or None)
REGISTERED = {
    "finreport/signals.py": ("81b07870141b89fa", "preregistration-history.md, preregistration-round4.md", None),
    "finreport/metrics.py": ("17dfaeb6ef3d652c", "preregistration-history.md",
                             "910fb9287087a569"),   # validate() only: history-test-results.md, Deviations
    "finreport/pipeline.py": ("a544f3e7f620fad0", "preregistration-history.md, preregistration-round4.md",
                              "a47bb9e45ea2cc22"),   # imports only: round4-results.md, Code changes
    "tools/history_labels.py": ("98dc1fc52eda416b", "history-test-results.md, preregistration-round4.md", None),
    "docs/preregistration-round3.md": ("c066119afffd20b8", "round3-results.md", None),
    "docs/preregistration-round4.md": ("5352bd70c4d322e2", "round4-results.md", None),
    "outputs/round3_model.json": ("84629f07b7319f6f", "round3-results.md", None),
    "outputs/round4_model.json": ("f9ba8c98a827b88f", "round4-results.md", None),
}


def crlf_sha(path: Path) -> str:
    b = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return hashlib.sha256(b).hexdigest()


def main() -> int:
    bad = 0
    for f, (reg, where, later) in REGISTERED.items():
        h = crlf_sha(ROOT / f)[:16]
        if h == reg:
            status = "matches registered"
        elif later and h == later:
            status = f"matches the documented later version (registered {reg}…)"
        else:
            status = f"DIFFERENT (registered {reg}…" + (f", documented later {later}…" if later else "") + ")"
            bad += 1
        print(f"{f:34s} {h}…  {status}  [{where}]")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
