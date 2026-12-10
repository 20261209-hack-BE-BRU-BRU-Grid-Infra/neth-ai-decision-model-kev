"""Emit public PyPI coordinates for every hash-pinned Linux runtime requirement."""

import re
import sys
from pathlib import Path
from urllib.parse import unquote


PIN = re.compile(r"([a-z0-9][a-z0-9.-]*)==([0-9][a-zA-Z0-9.!-]*)")
CPU_WHEEL = re.compile(
    r"torch @ https://download(?:-r2)?\.pytorch\.org/whl/cpu/"
    r"torch-([0-9]+(?:\.[0-9]+)+)\+cpu-[A-Za-z0-9_.-]+\.whl"
)
HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")


def coordinates(lines):
    packages = {}
    for line_number, row in enumerate(lines, 1):
        line = row.strip()
        if not line or line.startswith("#"):
            continue
        requirement, _, checksum = line.rpartition(" ")
        if not HASH.fullmatch(checksum):
            raise ValueError(f"Invalid or absent SHA-256 on line {line_number}")
        if direct := CPU_WHEEL.fullmatch(unquote(requirement)):
            name, version = "torch", direct[1]
        elif pin := PIN.fullmatch(requirement):
            name, version = pin.groups()
        else:
            raise ValueError(f"Unsupported dependency on line {line_number}")
        if name in packages:
            raise ValueError(f"Duplicate dependency on line {line_number}")
        packages[name] = version
    if not packages:
        raise ValueError("Expected at least one locked package")
    return [f"{name}=={version}" for name, version in packages.items()]


if __name__ == "__main__":
    pins = coordinates(Path(sys.argv[1]).read_text(encoding="utf-8").splitlines())
    print("\n".join(pins))
