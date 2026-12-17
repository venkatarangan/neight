# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for the Windows build of Neight.
#
# This file is version-controlled and is the source of truth for Windows builds.
# buildme.bat runs it twice, once per layout, selected by NEIGHT_LAYOUT:
#
#     NEIGHT_LAYOUT=onedir   -> dist\Neight\Neight.exe + dist\Neight\_internal\
#                               THE MICROSOFT STORE BUILD.  build_msix.ps1
#                               packages this whole folder.
#     NEIGHT_LAYOUT=onefile  -> dist\Neight.exe
#                               The unsigned direct download on dist-latest.
#
# Do NOT build with a bare `pyinstaller ... neight.py` command line: that
# regenerates a spec file and silently discards whatever is configured here.
#
# ---------------------------------------------------------------------------
# WHY THE STORE BUILD MUST BE ONEDIR  (2026.089 shipped as onefile and broke)
# ---------------------------------------------------------------------------
# A onefile exe carries ~115 DLLs and .pyd files inside itself and unpacks
# them into %TEMP%\_MEIxxxxxx on every launch.  Microsoft signs the Store
# package, and that signature covers the files *in the package* -- here, just
# the exe.  The unpacked files are new, unsigned and unknown to Windows, so
# Smart App Control (and other App Control policies) refuses to load them and
# the app dies at startup:
#
#     ImportError: DLL load failed while importing unicodedata:
#     An Application Control policy has blocked this file.
#
# On a machine with that protection off, the same package works, which is why
# it passed every test before release.  In onedir every file is part of the
# package and covered by the Store signature, and nothing is unpacked at run
# time.  That also removes the per-launch extraction and the antivirus scan of
# a hundred fresh files, which the onefile build paid for on every launch.
#
# build_msix.ps1 refuses to package anything that is not this layout, and
# tests/test_windows_packaging.py fails if this arrangement is changed.
import os

LAYOUT = os.environ.get("NEIGHT_LAYOUT", "onedir")
if LAYOUT not in ("onedir", "onefile"):
    raise SystemExit(f"NEIGHT_LAYOUT must be 'onedir' or 'onefile', not {LAYOUT!r}")

# ---------------------------------------------------------------------------
# What is deliberately left out
# ---------------------------------------------------------------------------
# PyInstaller's PySide6 hook bundles every Qt library the hooks can reach, and
# the reachable set is far larger than a plain-text editor uses: it pulled in
# the Qt Quick / Qml stack through the on-screen-keyboard input plugin, a 20 MB
# software OpenGL renderer, Qt PDF, and 99 translation files.  Neight draws
# with Qt Widgets on the raster engine, never installs a QTranslator, and
# exports PDF through QPrinter (QtGui's own PDF engine, not Qt PDF), so none of
# it is ever loaded.
#
# Every name below was checked against the PE import tables of the real build:
# no library that is kept imports one that is dropped, normally or delay-loaded.
# That check matters more than it looks -- a wrongly dropped DLL is a crash at
# launch that only a Windows run can reveal.
#
# Matching is by lower-cased substring of the file name, so the same list also
# trims the Linux build used for smoke-testing this spec.
_DROP_BINARIES = (
    "opengl32sw",            # 20 MB software OpenGL; Widgets use the raster engine
    "qt6quick", "qt6qml",    # Qt Quick / Qml, also matches qt6qmlmeta, qmlmodels,
                             # qmlworkerscript -- only reached via the keyboard plugin
    "qt6virtualkeyboard", "qtvirtualkeyboardplugin",   # on-screen keyboard
    "qt6opengl",             # only needed by Qt Quick
    "qt6pdf", "qpdf",        # Qt PDF module and its image plugin (not QPrinter's PDF)
    "qdirect2d",             # alternative platform plugin; qwindows is the default
)
# Translations are only read by an installed QTranslator, which Neight has none of.
# (PySide6/translations on Windows, PySide6/Qt/translations elsewhere.)


def _norm(path):
    return str(path).replace("\\", "/").lower()


def _keep_binary(entry):
    base = _norm(entry[0]).rsplit("/", 1)[-1]
    return not any(token in base for token in _DROP_BINARIES)


def _keep_data(entry):
    name = _norm(entry[0])
    if "pyside6/" in name and "/translations/" in name:
        return False
    # Linux lists shared libraries a second time, as SYMLINK data entries.
    return _keep_binary(entry)


a = Analysis(
    ['../neight.py'],
    pathex=[],
    binaries=[],
    datas=[('../neight.ico', '.')],
    # Pygments is reached only through Markdown's codehilite extension, which is
    # itself loaded by name through entry points.  Naming it here guarantees
    # PyInstaller's bundled hook-pygments runs and collects the lexers and styles
    # it loads dynamically; without them code blocks ship unhighlighted.
    hiddenimports=['pygments'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Standard-library packages nothing here imports, which a hook or an
    # optional import could otherwise drag in.
    excludes=[
        'tkinter', '_tkinter', 'unittest', 'test', 'pydoc_data', 'idlelib',
        'lib2to3', 'turtle', 'turtledemo', 'curses', 'sqlite3', 'distutils',
        'setuptools', 'pkg_resources', 'pip',
    ],
    noarchive=False,
    optimize=0,
)
a.binaries = [b for b in a.binaries if _keep_binary(b)]
a.datas = [d for d in a.datas if _keep_data(d)]

pyz = PYZ(a.pure)

# UPX stays off on purpose.  It rewrites DLLs in place, which breaks the
# vendors' own signatures (the reputation Windows relies on), adds a
# decompression step to every launch, and is a classic antivirus trigger.
_COMMON = dict(
    name='Neight',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['../neight.ico'],
)

if LAYOUT == "onefile":
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        runtime_tmpdir=None,
        **_COMMON,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        **_COMMON,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name='Neight',
    )
