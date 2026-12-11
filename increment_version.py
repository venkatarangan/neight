"""
Version Incrementer for Neight
Automatically increments the build number in neight.py before building, and
carries the same number into pyproject.toml so the two cannot disagree.
Format: YYYY.NNN where NNN is a 3-digit build number (e.g., 2025.002 -> 2025.003)
"""

import re
import sys
from pathlib import Path
from datetime import datetime


def increment_version(version_str: str) -> str:
    """
    Increment the version number.
    Format: YYYY.NNN (e.g., 2025.002 -> 2025.003)
    If the year changes, reset to .001
    """
    match = re.match(r'(\d{4})\.(\d{3})', version_str)
    if not match:
        print(f"Error: Invalid version format: {version_str}")
        print("Expected format: YYYY.NNN (e.g., 2025.002)")
        sys.exit(1)
    
    year = int(match.group(1))
    build = int(match.group(2))
    current_year = datetime.now().year
    
    # If year is different from current year, reset to .001
    if year != current_year:
        new_version = f"{current_year}.001"
        print(f"Year changed: Resetting version to {new_version}")
    else:
        # Increment build number
        new_build = build + 1
        if new_build > 999:
            print("Warning: Build number exceeds 999. Consider resetting for new year.")
        new_version = f"{year}.{new_build:03d}"
    
    return new_version


def update_version_in_file(file_path: Path) -> tuple[str, str]:
    """
    Update the VERSION variable in neight.py
    Returns: (old_version, new_version)
    """
    if not file_path.exists():
        print(f"Error: File not found: {file_path}")
        sys.exit(1)
    
    # newline="" preserves the file's existing line endings on every platform.
    with file_path.open("r", encoding="utf-8", newline="") as file:
        content = file.read()
    
    # Find the VERSION line
    version_pattern = r'^VERSION = "(\d{4}\.\d{3})"'
    match = re.search(version_pattern, content, re.MULTILINE)
    
    if not match:
        print("Error: Could not find VERSION variable in neight.py")
        print("Expected format: VERSION = \"YYYY.NNN\"")
        sys.exit(1)
    
    old_version = match.group(1)
    new_version = increment_version(old_version)
    
    # Replace the version
    new_content = re.sub(
        version_pattern,
        f'VERSION = "{new_version}"',
        content,
        count=1,
        flags=re.MULTILINE
    )
    
    with file_path.open("w", encoding="utf-8", newline="") as file:
        file.write(new_content)
    
    return old_version, new_version


def update_pyproject(file_path: Path, new_version: str) -> bool:
    """
    Carry the same version into pyproject.toml's [project] table.

    neight.py's VERSION is the one users see, and the only one the app reads.
    This exists so a reader is never told two different numbers -- and because
    `version` is not optional in [project], so leaving it stale was the only
    other outcome.  A missing or unreadable pyproject is not worth failing a
    build over, so this reports rather than exits.
    """
    if not file_path.exists():
        print(f"Note: {file_path.name} not found; skipped.")
        return False

    with file_path.open("r", encoding="utf-8", newline="") as file:
        content = file.read()

    # Anchored to the start of a line so a version constraint inside a
    # dependency string can never match.
    pattern = r'^version = "(\d{4}\.\d{3})"'
    if not re.search(pattern, content, re.MULTILINE):
        print(f"Note: no version line found in {file_path.name}; skipped.")
        return False

    with file_path.open("w", encoding="utf-8", newline="") as file:
        file.write(re.sub(pattern, f'version = "{new_version}"',
                          content, count=1, flags=re.MULTILINE))
    return True


def main():
    script_dir = Path(__file__).parent
    neight_file = script_dir / "neight.py"

    print("Incrementing version number...")
    print(f"File: {neight_file}")
    print()

    try:
        old_version, new_version = update_version_in_file(neight_file)
        print(f"Version updated: {old_version} -> {new_version}")
        if update_pyproject(script_dir / "pyproject.toml", new_version):
            print(f"pyproject.toml set to {new_version}")
        return 0
    except Exception as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
