#!/bin/bash
# Build script for Neight on macOS
#
# Usage:
#   chmod +x buildme_mac_app.sh
#   ./buildme_mac_app.sh                 # bump version, build, keep it local
#   ./buildme_mac_app.sh --publish       # ...and make it the public download
#   ./buildme_mac_app.sh --no-bump       # rebuild at the committed VERSION
#   ./buildme_mac_app.sh --allow-floor-raise
#                                        # accept a bundle that needs a newer
#                                        # macOS than the spec declares
#
# **Publishing is opt-in.**  It used to be the unconditional last step, so
# every local build -- a test build, a build for the signer, a build to check
# that a change compiles -- instantly replaced the unsigned download that the
# website and README link to, with no staging step between finishing and a
# stranger downloading it.  That is a fine default for the one build a month
# that is meant to go out and a bad one for every other build, so it now has
# to be asked for.  buildme.bat takes the same flag for the same reason.

set -euo pipefail

PUBLISH=0
SKIP_BUMP=0
ALLOW_FLOOR_RAISE=0
while [ $# -gt 0 ]; do
    case "$1" in
        --publish)  PUBLISH=1 ;;
        --no-bump)  SKIP_BUMP=1 ;;
        --allow-floor-raise) ALLOW_FLOOR_RAISE=1 ;;
        -h|--help)
            sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *)
            echo "Error: unknown option: $1"
            echo "Usage: ./buildme_mac_app.sh [--publish] [--no-bump] [--allow-floor-raise]"
            exit 1 ;;
    esac
    shift
done

echo "========================================"
echo "Neight macOS .app Build Script"
echo "========================================"
echo ""

ARCH="$(uname -m)"
echo "Host architecture: ${ARCH}"
if [ "${ARCH}" != "arm64" ]; then
    echo "Error: This build supports Apple Silicon (arm64) only."
    echo "       Current architecture: ${ARCH}"
    exit 1
fi
echo "Build target: Apple Silicon (arm64)"
echo ""

# uv manages the environment (see pyproject.toml).  `uv sync --group build`
# creates .venv holding the runtime dependencies and PyInstaller and nothing
# else, which matters more here than convenience: PyInstaller's hooks bundle
# whatever they can import, so anything extra in this environment ends up
# inside the shipped app.
PYTHON_BIN="${PYTHON_BIN:-}"
if [ -z "${PYTHON_BIN}" ]; then
    if [ -x ".venv/bin/python" ]; then
        PYTHON_BIN="$PWD/.venv/bin/python"
    else
        echo "Error: no build environment found at .venv/"
        echo "       Run: uv sync --group build"
        echo "       (install uv from https://docs.astral.sh/uv/ -- see DEVELOPER.md)"
        exit 1
    fi
fi
if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1 && [ ! -x "${PYTHON_BIN}" ]; then
    echo "Error: Python command not found: ${PYTHON_BIN}"
    exit 1
fi

if ! "${PYTHON_BIN}" -c 'import sys; raise SystemExit(0 if sys.prefix != sys.base_prefix else 1)'; then
    echo "Error: ${PYTHON_BIN} is not a virtual environment."
    echo "       Run: uv sync --group build"
    exit 1
fi

if ! "${PYTHON_BIN}" -c 'import PyInstaller' >/dev/null 2>&1; then
    echo "Error: PyInstaller is not installed in ${PYTHON_BIN}."
    echo "       Run: uv sync --group build"
    exit 1
fi

echo "Python: $("${PYTHON_BIN}" -c 'import sys; print(sys.executable)')"
echo ""

# The Store signing step lives on another machine and reads this file over the
# repository, so a broken one is not discovered until a submission fails.  Check
# it here, where the cost is a second.
#
# Both checks earn their place.  plutil accepts a plist whose XML is malformed
# in ways codesign's parser rejects -- notably a double hyphen inside a comment,
# which is illegal XML and cost a build already (a36b9a6, same mistake in the
# MSIX manifest).  xmllint is what catches that; codesign reports only
# "AMFIUnserializeXML: syntax error near line N".
ENTITLEMENTS="packaging/Neight.entitlements"
echo "Validating ${ENTITLEMENTS}..."
if [ ! -f "${ENTITLEMENTS}" ]; then
    echo "Error: ${ENTITLEMENTS} is missing."
    echo "       It is the source of truth for the Mac App Store sandbox entitlements."
    exit 1
fi
if ! plutil -lint "${ENTITLEMENTS}" >/dev/null; then
    echo "Error: ${ENTITLEMENTS} is not a valid property list."
    plutil -lint "${ENTITLEMENTS}"
    exit 1
fi
if command -v xmllint >/dev/null 2>&1; then
    if ! xmllint --noout "${ENTITLEMENTS}"; then
        echo "Error: ${ENTITLEMENTS} is not well-formed XML; codesign will reject it."
        exit 1
    fi
fi
echo "  OK (not applied to this build -- see DEVELOPER.md)"
echo ""

# Bump the build number, unless this is a rebuild of a committed version.
# --no-bump is what the second platform uses: a Windows build of the same
# commit must carry the same version number, not one of its own.
if [ "${SKIP_BUMP}" -eq 1 ]; then
    echo "Skipping the version bump (--no-bump)."
else
    "${PYTHON_BIN}" increment_version.py
fi

echo ""
echo "Cleaning old build artifacts..."
rm -rf build
# Both PyInstaller outputs, not just the bundle: the spec's COLLECT step writes
# dist/Neight alongside dist/Neight.app, and PyInstaller refuses to reuse a
# non-empty output directory.  Leaving it behind failed every rebuild after the
# first with "The output directory is not empty".
rm -rf dist/Neight dist/Neight.app
rm -rf __pycache__ .pytest_cache tests/__pycache__

echo ""
echo "Starting PyInstaller .app build from packaging/Neight.macos.spec..."

# Run PyInstaller using the committed spec file (preserves info_plist, argv_emulation,
# file associations and the BUNDLE step).  This previously pointed at an untracked
# Neight.spec that a clean clone did not have.
if ! "${PYTHON_BIN}" -m PyInstaller packaging/Neight.macos.spec; then
    echo ""
    echo "Error: PyInstaller command failed."
    exit 1
fi

if [ ! -d "dist/Neight.app" ]; then
    echo "Error: dist/Neight.app was not created."
    echo "PyInstaller may have encountered issues. Check output above."
    exit 1
fi

echo ""
echo "Checking the declared macOS floor against what the bundle actually needs..."
# LSMinimumSystemVersion in the spec is a claim.  Every Mach-O carries the real
# answer in LC_BUILD_VERSION's minos field, and the bundle can only run on the
# highest of them.  Claiming lower than the truth is the damaging direction:
# macOS lets the app install and it then fails to launch, which is exactly what
# 2026.081 shipped -- a Homebrew Python built for macOS 26 inside a bundle
# declaring 12.0.  So: measure, and stop.
#
# This used to print a warning, raise the claim and carry on signing and
# zipping, which turned out to be the wrong default twice over.  A raised floor
# is never a detail: it means some number of users can no longer run Neight,
# and the warning that says so arrives in the middle of several hundred lines
# of PyInstaller output.  2026.089 nearly shipped a bundle requiring macOS 26,
# because PySide6 6.12 is built against the 26 SDK -- every test passed, the
# bundle built cleanly, and only this line knew.  It now refuses, and
# --allow-floor-raise is how you say the new floor is intended.
DECLARED="$(/usr/libexec/PlistBuddy -c 'Print :LSMinimumSystemVersion' dist/Neight.app/Contents/Info.plist 2>/dev/null || echo '0.0')"
REQUIRED="$(
    find dist/Neight.app -type f -print0 \
        | xargs -0 file 2>/dev/null \
        | grep 'Mach-O' \
        | sed 's/:.*//' \
        | while read -r bin; do
              otool -l "$bin" 2>/dev/null \
                  | awk '/LC_BUILD_VERSION/{f=1} f&&/minos/{print $2; exit}'
          done \
        | sort -t. -k1,1n -k2,2n \
        | tail -1
)"
REQUIRED="${REQUIRED:-0.0}"
echo "  Declared: ${DECLARED}   Actually required by the binaries: ${REQUIRED}"
HIGHEST="$(printf '%s\n%s\n' "${DECLARED}" "${REQUIRED}" | sort -t. -k1,1n -k2,2n | tail -1)"
if [ "${HIGHEST}" != "${DECLARED}" ]; then
    echo ""
    echo "  The bundle cannot run on the macOS version it claims."
    echo "  It needs ${REQUIRED}; packaging/Neight.macos.spec declares ${DECLARED}."
    echo ""
    echo "  Two things cause this, and they want opposite responses:"
    echo ""
    echo "  1. The build interpreter.  Homebrew's Python is compiled for the"
    echo "     macOS running it and drags the floor up with it; uv's managed"
    echo "     interpreters (minos 11.0) and python.org's installers do not."
    echo "     Check yours with:"
    echo "       otool -l \"\$(${PYTHON_BIN} -c 'import sys,os;print(os.path.realpath(sys.executable))')\" \\"
    echo "         | awk '/LC_BUILD_VERSION/{f=1} f&&/minos/{print;exit}'"
    echo "     If this is the cause, fix the interpreter -- do not accept it."
    echo ""
    echo "  2. A dependency upgrade.  PySide6's bindings carry the floor of the"
    echo "     SDK they were built with; 6.12 moved it to 26.0.  If that is"
    echo "     what happened, the question is whether dropping every macOS"
    echo "     below ${REQUIRED} is intended -- it is a product decision, not a"
    echo "     build detail."
    echo ""
    echo "  Which binaries require ${REQUIRED}:"
    find dist/Neight.app -type f -print0 \
        | xargs -0 file 2>/dev/null \
        | grep 'Mach-O' \
        | sed 's/:.*//' \
        | while read -r bin; do
              m="$(otool -l "$bin" 2>/dev/null \
                  | awk '/LC_BUILD_VERSION/{f=1} f&&/minos/{print $2; exit}')"
              [ "$m" = "${REQUIRED}" ] && echo "    ${bin#dist/Neight.app/}"
          done | head -12
    echo ""
    if [ "${ALLOW_FLOOR_RAISE}" -eq 0 ]; then
        echo "  REFUSING to go further.  dist/Neight.app is left in place for"
        echo "  inspection, unsigned and unzipped, so it cannot be handed to"
        echo "  anyone or published by accident."
        echo ""
        echo "  If the new floor is intended, say so and update the spec:"
        echo "    ./buildme_mac_app.sh --allow-floor-raise"
        echo "  and set LSMinimumSystemVersion to ${REQUIRED} in"
        echo "  packaging/Neight.macos.spec, so the next build needs no flag."
        exit 1
    fi
    echo "  --allow-floor-raise given: raising LSMinimumSystemVersion to ${REQUIRED}"
    echo "  so the Store and Finder refuse the install rather than letting it"
    echo "  crash.  Update packaging/Neight.macos.spec to match."
    /usr/libexec/PlistBuddy -c "Set :LSMinimumSystemVersion ${REQUIRED}" dist/Neight.app/Contents/Info.plist
fi

echo ""
echo "Applying ad-hoc signature (no Apple Developer account required)..."
# Ad-hoc signing improves consistency but is not notarization.  Deliberately no
# --entitlements: packaging/Neight.entitlements asks for com.apple.security.
# app-sandbox, and applying that to the direct-download build would sandbox an
# app that has no provisioning profile to make the sandbox workable.  The Store
# signing step, which runs elsewhere, is the one that passes them.
#
# --deep is gone: Apple deprecated it years ago and it signs nested code with
# the *outer* options, which is wrong for any bundle that carries entitlements.
# Signing the bundle plainly lets codesign walk it the supported way.
codesign --force --sign - dist/Neight.app

echo "Verifying code signature..."
codesign --verify --strict --verbose=2 dist/Neight.app

echo ""
echo "Creating release zip for distribution..."
ZIP_NAME="Neight-mac-${ARCH}-unsigned.app.zip"
rm -f "dist/${ZIP_NAME}"
ditto -c -k --sequesterRsrc --keepParent dist/Neight.app "dist/${ZIP_NAME}"

echo ""
echo "========================================"
echo "Build completed successfully!"
echo "App bundle: dist/Neight.app"
echo "Release zip: dist/${ZIP_NAME}"
echo "========================================"
echo ""

# ── Publish the unsigned build to the 'dist-latest' branch ──────────────────
#
# dist/ is gitignored on main on purpose (see knownbugs/MACOS-VALIDATION-RESULTS.md,
# decision C4) so ordinary clones stay small.  An external code-signing workflow
# still needs to fetch the unsigned build over a plain raw.githubusercontent.com
# URL, which only works for a file that is actually committed to *some* branch.
# dist-latest is that branch: unrelated to main's history, holding only the
# current Mac and Windows artifacts.  It is force-pushed as a single amended
# commit every time so it never accumulates old binaries — always exactly one
# commit, always just replaced.  A Windows build publishing here later adds its
# own file alongside this one without touching it; this step only ever touches
# the macOS artifact.
#
# Runs in a throwaway temporary clone so the real working tree (checked out on
# main) is never touched.  Best-effort: a failure here (no network, no remote,
# nothing configured) is reported but does not fail the build — the app is
# already built and signed at this point regardless.
DIST_LATEST_BRANCH="dist-latest"

publish_to_dist_latest() {
    local artifact_path="$1"
    local artifact_name
    artifact_name="$(basename "${artifact_path}")"
    local repo_root
    repo_root="$(pwd)"
    local remote_url
    remote_url="$(git config --get remote.origin.url || true)"

    if [ -z "${remote_url}" ]; then
        echo "  No 'origin' remote configured; skipping."
        return 1
    fi

    local stage
    stage="$(mktemp -d "${TMPDIR:-/tmp}/neight-dist-latest.XXXXXX")"
    (
        cd "${stage}"
        git init -q
        git remote add origin "${remote_url}"
        if git fetch -q origin "${DIST_LATEST_BRANCH}" 2>/dev/null; then
            git checkout -q -b "${DIST_LATEST_BRANCH}" "origin/${DIST_LATEST_BRANCH}"
        else
            git checkout -q --orphan "${DIST_LATEST_BRANCH}"
        fi
        mkdir -p dist
        cp "${repo_root}/${artifact_path}" "dist/${artifact_name}"
        git add dist
        # No prior commit to amend on the very first run (the orphan branch has
        # none yet) -- fall back to a plain commit only in that case, so the
        # branch is left with exactly one commit either way.
        git commit -q --amend --no-edit >/dev/null 2>&1 \
            || git commit -q -m "Latest unsigned build artifacts"
        git push -q --force origin "HEAD:${DIST_LATEST_BRANCH}"
    )
    local rc=$?
    rm -rf "${stage}"
    return ${rc}
}

if [ "${PUBLISH}" -eq 0 ]; then
    PUBLISHED=0
    echo "Not publishing (pass --publish to replace the public download)."
elif publish_to_dist_latest "dist/${ZIP_NAME}"; then
    PUBLISHED=1
    echo "Published ${ZIP_NAME} to '${DIST_LATEST_BRANCH}'."
    echo "Raw URL: https://raw.githubusercontent.com/venkatarangan/neight/${DIST_LATEST_BRANCH}/dist/${ZIP_NAME}"
else
    PUBLISHED=0
    echo "Warning: could not publish to '${DIST_LATEST_BRANCH}' (see above)."
    echo "The local build in dist/ is unaffected; re-run this script to retry."
fi
echo ""

echo "Friend install instructions (unsigned app):"
echo "1) Download and unzip ${ZIP_NAME}"
echo "2) Drag Neight.app to Applications"
echo "3) First launch: right-click Neight.app -> Open -> Open"
echo "4) If blocked, run: xattr -dr com.apple.quarantine /Applications/Neight.app"
echo ""
# Keyed on whether the publish actually happened.  This banner used to print
# unconditionally, so a build whose publish was skipped -- no network, no
# remote, a deliberate build in a clone with origin removed -- still ended by
# announcing it had gone live, three lines below the warning saying it had not.
# Of the two ways to be wrong here, telling someone a private build is public
# is the harmless one; telling them a public one is private is not.  Both are
# avoidable.
echo "========================================"
if [ "${PUBLISHED}" -eq 1 ]; then
    echo "This build is now the public macOS download."
    echo "dist-latest is what the website and README"
    echo "link to, so it went live the moment it was"
    echo "published above."
else
    echo "NOT published.  The public macOS download is"
    echo "unchanged -- dist-latest still holds whatever"
    echo "it held before this run.  dist/ here is a"
    echo "local artifact only."
    echo ""
    echo "To publish it:  ./buildme_mac_app.sh --publish"
    echo "To hand it to the signer, zip dist/${ZIP_NAME}"
    echo "with packaging/HANDOVER-MAC-APP-STORE.md and"
    echo "packaging/Neight.entitlements -- see DEVELOPER.md."
fi
echo ""
echo "For the Mac App Store, hand the signer:"
echo "  dist/${ZIP_NAME}"
echo "  packaging/HANDOVER-MAC-APP-STORE.md"
echo "  packaging/Neight.entitlements"
echo "Refresh the artifact hash in that document"
echo "first -- this build just changed it."
echo "========================================"
