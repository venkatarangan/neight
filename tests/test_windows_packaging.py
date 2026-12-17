"""Windows Store packaging: the layout that Smart App Control allows must stay.

2026.089 shipped to the Microsoft Store as a PyInstaller *onefile* exe.  That exe
unpacks ~115 DLLs and .pyd files into %TEMP% on every launch.  Microsoft's
signature covers the files in the package, not those, so on a PC with Smart App
Control on, Windows refused them and the app died at start-up:

    ImportError: DLL load failed while importing unicodedata:
    An Application Control policy has blocked this file.

Nothing here can run a Windows build -- CI is Linux only -- so this guards the
*rules that prevent it*, each of which has been broken by an innocent edit
before:

  * the Store build is onedir, never onefile, and UPX stays off;
  * build_msix.ps1 packages that whole folder and runs the layout check;
  * the layout check itself behaves (rejects onefile, a missing runtime, and any
    bundled DLL importing something that is not there -- the over-trim crash);
  * start-up does not import ssl / urllib.request / webbrowser, which cost four
    DLL loads on every launch in the frozen build and are needed only by rare
    actions.
"""
import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import check, report

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# -- 1. The spec ------------------------------------------------------------------------
spec = read("packaging/Neight.windows.spec")
check('os.environ.get("NEIGHT_LAYOUT", "onedir")' in spec,
      "the spec must default to the onedir layout, which is the only Store-safe one")
check("exclude_binaries=True" in spec and "COLLECT(" in spec,
      "the onedir branch of the spec must use exclude_binaries=True and COLLECT")
check("upx=True" not in spec and "upx=False" in spec,
      "UPX must stay off: it breaks vendor signatures and slows every launch")

# -- 2. The scripts that drive it ------------------------------------------------------
bat = read("buildme.bat")
first_build = bat.index("pyinstaller --noconfirm")
check('set "NEIGHT_LAYOUT=onedir"' in bat[:first_build],
      "buildme.bat must build onedir FIRST (NEIGHT_LAYOUT=onedir before the first pyinstaller call)")
check("check_package_layout.py dist\\Neight" in bat,
      "buildme.bat must run the layout check on dist\\Neight right after the onedir build")
check("--store-only" in bat, "buildme.bat lost its --store-only option")

msix = read("build_msix.ps1")
check('$AppDir = "dist\\Neight"' in msix, "build_msix.ps1 must take the onedir folder dist\\Neight")
check('Copy-Item "$AppDir\\*" $Staging -Recurse' in msix,
      "build_msix.ps1 must stage the whole folder, not just Neight.exe")
check("check_package_layout.py" in msix, "build_msix.ps1 must run the layout check before packing")
check('"settings.json"' in msix and "neight_autosave_*.log" in msix,
      "build_msix.ps1 must strip settings.json and the autosave log that running the app in dist\\Neight leaves")
check('Copy-Item $Exe "$Staging\\Neight.exe"' not in msix,
      "build_msix.ps1 is staging a lone exe again -- that is the 2026.089 mistake")
check('"dist\\Neight.exe"' not in msix,
      "build_msix.ps1 must not read the single-file dist\\Neight.exe")

store = ROOT / "build_store.ps1"
check(store.exists(), "build_store.ps1 (the one-command Store build) is missing")
if store.exists():
    raw = store.read_bytes()
    check(all(b < 128 for b in raw), "build_store.ps1 must stay ASCII: Windows PowerShell 5.1 misreads "
          "BOM-less UTF-8")
    check(b"\r\n" in raw, "build_store.ps1 must keep CRLF line endings (see .gitattributes)")

# -- 3. The layout checker ---------------------------------------------------------------
loader = importlib.util.spec_from_file_location(
    "check_package_layout", ROOT / "packaging" / "check_package_layout.py")
cpl = importlib.util.module_from_spec(loader)
loader.loader.exec_module(cpl)


def make_layout(root: pathlib.Path, *, exe_mb=2, internal=True, runtime=True, unicodedata=True,
                extra=(), beside_exe=()):
    root.mkdir(parents=True, exist_ok=True)
    for name in beside_exe:
        (root / name).write_text("{}")
    with open(root / "Neight.exe", "wb") as f:
        f.truncate(exe_mb * 1024 * 1024)
    if internal:
        d = root / "_internal"
        (d / "PySide6" / "plugins" / "platforms").mkdir(parents=True, exist_ok=True)
        (d / "PySide6" / "plugins" / "platforms" / "qwindows.dll").write_bytes(b"x")
        (d / "neight.ico").write_bytes(b"x")
        (d / "base_library.zip").write_bytes(b"x")
        if runtime:
            (d / "python314.dll").write_bytes(b"x")
        if unicodedata:
            (d / "unicodedata.pyd").write_bytes(b"x")
        for i in range(70):
            (d / f"filler{i}.pyd").write_bytes(b"x")
        for name in extra:
            (d / name).write_bytes(b"x")


def problems(**kw):
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t) / "Neight"
        make_layout(root, **kw)
        return cpl.find_problems(root)


errs, warns = problems()
check(errs == [], f"a correct onedir layout was rejected: {errs}")

errs, _ = problems(exe_mb=50)
check(any("onefile" in e for e in errs), "a 50 MB launcher (onefile) must be rejected")

errs, _ = problems(internal=False)
check(any("_internal" in e for e in errs), "a missing _internal folder must be rejected")

errs, _ = problems(runtime=False)
check(any("python3" in e for e in errs), "a missing Python runtime library must be rejected")

errs, _ = problems(unicodedata=False)
check(any("unicodedata.pyd" in e for e in errs),
      "a missing unicodedata.pyd (the module that failed in 2026.089) must be rejected")

for stray in ("settings.json", "neight_autosave_2026-12-17.log", ".write_test"):
    errs, _ = problems(beside_exe=(stray,))
    check(any(stray in e for e in errs),
          f"{stray} left beside the exe by running the app must be rejected: it would shadow the "
          "writable settings in the read-only package")

errs, warns = problems(extra=("opengl32sw.dll",))
check(errs == [] and any("opengl32sw" in w for w in warns),
      "a dropped-on-purpose DLL reappearing should warn, not fail")

errs, _ = cpl.find_problems(pathlib.Path(tempfile.gettempdir()) / "definitely-not-here-neight")
check(len(errs) == 1, "a missing folder must give one clear error")

# -- 4. The "did the trim drop something that is needed" check, with a fake PE reader -----
IMPORTS = {}


class FakePE:
    def __init__(self, path, fast_load=True):
        name = os.path.basename(path).lower()
        self._imports = IMPORTS.get(name, [])

    def parse_data_directories(self, directories=None):
        self.DIRECTORY_ENTRY_IMPORT = [types.SimpleNamespace(dll=n.encode()) for n in self._imports]

    def close(self):
        pass


fake = types.ModuleType("pefile")
fake.PE = FakePE
fake.DIRECTORY_ENTRY = {"IMAGE_DIRECTORY_ENTRY_IMPORT": 1, "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT": 13}
real = sys.modules.get("pefile")
sys.modules["pefile"] = fake
try:
    with tempfile.TemporaryDirectory() as t:
        root = pathlib.Path(t) / "Neight"
        sysdir = pathlib.Path(t) / "System32"
        sysdir.mkdir()
        (sysdir / "kernel32.dll").write_bytes(b"x")
        make_layout(root, extra=("qt6widgets.dll", "qt6gui.dll"))
        files = [p for p in root.rglob("*") if p.is_file()]

        IMPORTS.clear()
        IMPORTS.update({"qt6widgets.dll": ["qt6gui.dll", "kernel32.dll", "api-ms-win-crt-heap-l1-1-0.dll"],
                        "qt6gui.dll": ["kernel32.dll"]})
        check(cpl._unresolved_imports(root, files, sysdir) == [],
              "imports satisfied by the folder, System32 and api-ms-win-* must pass")

        IMPORTS["qt6widgets.dll"] = ["qt6gui.dll", "qt6quick.dll"]
        found = cpl._unresolved_imports(root, files, sysdir)
        check(len(found) == 1 and "qt6quick.dll" in found[0],
              f"a DLL importing one that was trimmed away must be reported: {found}")

        IMPORTS["qt6widgets.dll"] = ["d3d99.dll"]
        found = cpl._unresolved_imports(root, files, sysdir)
        check(any("d3d99.dll" in f for f in found), "an import found nowhere must be reported")
finally:
    if real is None:
        sys.modules.pop("pefile", None)
    else:
        sys.modules["pefile"] = real

# -- 5. Start-up stays light ---------------------------------------------------------------
probe = (
    "import sys, neight\n"
    "heavy = [m for m in ('ssl', 'urllib.request', 'http.client', 'webbrowser') if m in sys.modules]\n"
    "print('HEAVY:' + ','.join(heavy))\n"
)
env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(ROOT))
out = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, env=env,
                     cwd=str(ROOT), timeout=120, check=False)
line = next((ln for ln in out.stdout.splitlines() if ln.startswith("HEAVY:")), None)
check(line is not None, f"the import probe did not run: {out.stderr[-300:]}")
if line is not None:
    check(line == "HEAVY:",
          f"importing neight pulls in {line[6:]} at start-up; import it inside the action that "
          "needs it (see the comment near the top of neight.py)")

sys.exit(report("Windows packaging"))
