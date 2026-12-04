"""The file hashes quoted in the pre-registrations still match this checkout (tools/verify_hashes.py)."""
from __future__ import annotations

import verify_hashes as VH


def test_registered_hashes_match_any_line_endings(tmp_path) -> None:
    assert VH.main() == 0
    lf, crlf = tmp_path / "lf.txt", tmp_path / "crlf.txt"
    lf.write_bytes(b"a\nb\n")
    crlf.write_bytes(b"a\r\nb\r\n")
    assert VH.crlf_sha(lf) == VH.crlf_sha(crlf)
