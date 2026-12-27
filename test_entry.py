#!/usr/bin/env python3
"""Judge-style gate test: fresh output dir, twice, byte-identical."""

import hashlib
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def run_once():
    out = tempfile.mkdtemp(prefix="penguin-gate-")
    env = dict(os.environ, MAKEFUN_OUTPUT_DIR=out)
    subprocess.run([sys.executable, os.path.join(HERE, "main.py")],
                   check=True, env=env, cwd=HERE)
    path = os.path.join(out, "entry.png")
    assert os.path.isfile(path), "entry.png missing"
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (1024, 1024), f"size {width}x{height}"
    assert len(data) <= 1024 * 1024, f"too big: {len(data)} bytes"
    return data


def main():
    first, second = run_once(), run_once()
    assert first == second, "two runs differ (not deterministic)"
    digest = hashlib.sha256(first).hexdigest()[:16]
    print(f"OK entry.png 1024x1024 {len(first)} bytes sha256:{digest} deterministic")


if __name__ == "__main__":
    main()
