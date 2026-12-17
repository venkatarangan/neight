"""Refuse a Windows folder build that is not safe to ship in the Microsoft Store.

    python packaging/check_package_layout.py dist/Neight

Run by buildme.bat straight after the onedir build and again by build_msix.ps1
on the folder it is about to pack, so a bad layout is stopped at two places.

Why this exists
---------------
2026.089 went to the Store as a onefile exe.  Microsoft's signature covers what
is in the package; a onefile exe unpacks ~115 DLLs and .pyd files into %TEMP%
on every launch, and Smart App Control refuses to load those unsigned strangers:

    ImportError: DLL load failed while importing unicodedata:
    An Application Control policy has blocked this file.

It passed every test on a machine with that protection off.  So the rule is
checked mechanically, not remembered.  Exit status is non-zero on any failure.

What it checks
--------------
1. The exe is a launcher, not a onefile bundle (size).
2. ``_internal`` holds the Python runtime and the modules that matter, i.e.
   everything is a real file inside the folder that will be signed.
3. On Windows, with ``pefile`` (a PyInstaller dependency there): every DLL and
   .pyd in the folder imports only libraries that are also in the folder or in
   System32.  This is what catches an over-eager exclusion in the spec -- a
   missing DLL is a crash at launch that nothing else would notice before the
   Store did.

It is plain Python with no third-party import at module level, so the test
suite can import and exercise it on Linux.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# A onefile exe holds the whole app (~50 MB).  A onedir launcher is a few MB.
MAX_LAUNCHER_BYTES = 15 * 1024 * 1024
MIN_FILE_COUNT = 60

# Things the spec drops on purpose.  Present = the trim silently stopped working.
# Neight keeps settings.json and an autosave log beside its exe.  A stray copy in
# the package is read-only, yet it WINS over the writable AppData location, so
# settings would silently stop saving -- and it would publish the builder's paths.
USER_DATA = ("settings.json", "config.json", ".write_test")

SHOULD_BE_ABSENT = ("opengl32sw", "qt6quick", "qt6qml", "qt6pdf", "qt6virtualkeyboard")


def _is_windows_build(root: Path) -> bool:
    return (root / "Neight.exe").exists()


def find_problems(root: Path, system_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for the onedir folder at ``root``."""
    errors: list[str] = []
    warnings: list[str] = []

    if not root.is_dir():
        return [f"{root} is not a folder -- build the onedir layout first "
                f"(NEIGHT_LAYOUT=onedir pyinstaller packaging/Neight.windows.spec)"], warnings

    windows = _is_windows_build(root)
    exe = root / ("Neight.exe" if windows else "Neight")
    if not exe.exists():
        errors.append(f"{exe.name} is missing from {root}")
    elif exe.stat().st_size > MAX_LAUNCHER_BYTES:
        errors.append(
            f"{exe.name} is {exe.stat().st_size / 1e6:.0f} MB.  A onedir launcher is a few MB; "
            "this is a onefile bundle, which unpacks unsigned DLLs into %TEMP% at every "
            "launch and is blocked by Smart App Control.  Build with NEIGHT_LAYOUT=onedir."
        )

    internal = root / "_internal"
    if not internal.is_dir():
        errors.append("_internal\\ is missing: the Python runtime and Qt are not beside the exe")
        return errors, warnings

    files = [p for p in root.rglob("*") if p.is_file()]
    if len(files) < MIN_FILE_COUNT:
        errors.append(f"only {len(files)} files in the package; expected well over {MIN_FILE_COUNT}")

    names = {p.name.lower() for p in files}
    runtime = [n for n in names
               if n.startswith(("python3", "libpython3")) and (n.endswith((".dll", ".so")) or ".so." in n)]
    if not runtime:
        errors.append("no python3xx runtime library found under _internal")

    must_have = (
        ["unicodedata.pyd", "qwindows.dll", "neight.ico", "base_library.zip"] if windows
        else ["base_library.zip"]
    )
    for needed in must_have:
        if needed not in names:
            errors.append(f"{needed} is missing from the package")

    for stray in [root / n for n in USER_DATA] + sorted(root.glob("neight_autosave_*.log")):
        if stray.exists():
            errors.append(f"{stray.name} sits beside the exe.  It is the builder's own data, and inside "
                          "the read-only package it would override the writable settings location.")

    for p in files:
        low = p.name.lower()
        if any(tok in low for tok in SHOULD_BE_ABSENT):
            warnings.append(f"{p.relative_to(root)} is present; the spec is meant to drop it "
                            "(bigger package, not a failure)")
    if windows:
        errors.extend(_unresolved_imports(root, files, system_dir))
    return errors, warnings


def _unresolved_imports(root: Path, files: list[Path], system_dir: Path | None) -> list[str]:
    """Every bundled DLL/.pyd must import only what the folder or Windows supplies."""
    try:
        import pefile  # PyInstaller depends on it on Windows, so it is present there
    except ImportError:
        return []   # not an error: this extra check just cannot run here

    if system_dir is None:
        windir = os.environ.get("SystemRoot")
        system_dir = Path(windir) / "System32" if windir else None
    available = {p.name.lower() for p in files}
    problems: list[str] = []
    for p in files:
        if p.suffix.lower() not in (".dll", ".pyd"):
            continue
        try:
            pe = pefile.PE(str(p), fast_load=True)
            pe.parse_data_directories(directories=[
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
            ])
        except Exception:
            continue          # not a PE file we can read; nothing to conclude
        wanted = set()
        for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
            for entry in getattr(pe, attr, []):
                wanted.add(entry.dll.decode("ascii", "replace").lower())
        pe.close()
        for dll in sorted(wanted):
            if dll in available or dll.startswith(("api-ms-win-", "ext-ms-win-")):
                continue
            if system_dir is not None and (system_dir / dll).exists():
                continue
            problems.append(f"{p.relative_to(root)} imports {dll}, which is neither in the "
                            "package nor in System32")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.split("\n\n")[0])
        print("usage: check_package_layout.py <folder>")
        return 2
    root = Path(argv[1])
    errors, warnings = find_problems(root)
    for w in warnings:
        print(f"  warning: {w}")
    if errors:
        print(f"PACKAGE LAYOUT CHECK FAILED for {root}:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"Package layout OK: {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
