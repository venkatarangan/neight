# Neight — Developer Reference

This document covers everything relevant to building, running, and understanding Neight from a developer's perspective: source setup, build scripts, architecture, performance design choices, and implementation notes.

For end-user documentation see [README.md](README.md).
For advanced user features see [ADVANCED.md](ADVANCED.md).

---

## Debug Information Panel

Neight includes a built-in debug info panel (**Help → Debug Info…**). It shows the current version, Python and Qt versions, platform details, font configuration, and key runtime settings — useful when troubleshooting an issue or filing a bug report.

![Neight debug info on macOS](screenshots/macos/2026-May-06-mac-debuginfo-screenshot.jpg)

---

## Running and Building from Source

Neight uses [uv](https://docs.astral.sh/uv/) for its dependencies and for
Python itself, so neither has to be installed first and the commands are the
same on all three platforms:

```bash
git clone https://github.com/venkatarangan/neight.git
cd neight
uv sync                    # fetches the right Python and the locked deps
uv run python neight.py
```

Install uv first if you do not have it — `winget install astral-sh.uv` on
Windows, `brew install uv` or the [installer](https://docs.astral.sh/uv/getting-started/installation/)
elsewhere. `uv sync` creates `.venv/` in the repository; activating it is
optional, since `uv run` uses it either way.

To contribute changes rather than just run the app, add the development group
and activate the git hooks:

```bash
uv sync --group dev
uv run pre-commit install
```

> Without uv: `pip install .` reads the same `pyproject.toml`, but resolves
> fresh rather than from `uv.lock`, so you may link a different Qt build than
> the one Neight is tested against. Fine for running it, not for a release.

> **Important:** `pre-commit install` activates the git hooks defined in `.pre-commit-config.yaml`, including the Tamil spelling guard. Run it once after every fresh clone. Without it the hook is silently inactive. See [Tamil Text Safeguards](#tamil-text-safeguards) for details.

**Building a distributable is a different environment**, deliberately narrower
than this one — see [Building Distributables](#building-distributables) for
Windows and [macOS](#macos) for the Mac.

## Requirements

- Python 3.11+ (`requires-python = ">=3.11,<3.15"`; the upper bound is
  PySide6's). uv installs a matching interpreter itself — **but a macOS release
  build has one extra requirement on it, below.**
- PySide6 / shiboken6 6.11.x (Qt 6) — **not 6.12**, see below
- Markdown 3.11.x, Pygments 2.21.x

Dependencies are declared in [pyproject.toml](pyproject.toml) and pinned
exactly in [uv.lock](uv.lock), which is committed. The constraints in
`pyproject.toml` say which upgrades may be taken automatically — patch releases
of the Qt minor Neight is tested against, and no further — while the lock
records what was actually tested, across the whole transitive tree rather than
the four names someone remembered to pin by hand.

**`uv lock --upgrade` is a deliberate act, not maintenance.** A Qt minor
release can change text layout, cursor geometry and Tamil shaping without a
line of Neight changing, so it is followed by the cross-platform checks, not
merged on the strength of CI alone.

**Qt is held at 6.11 on purpose, and the reason is macOS.** PySide6's binding
libraries carry the macOS floor of the SDK they were built against, and 6.12.0
moved it from 15.0 to 26.0 — read straight out of the published wheels:

| PySide6 | `minos`, both architectures |
|---|---|
| 6.11.1 (what 2026.088 shipped) | 15.0 |
| 6.11.2, 6.11.3 | 15.0 |
| 6.12.0, 6.12.1 | **26.0** |

So taking 6.12 is not a dependency upgrade, it is dropping every macOS below
26. It was tried for 2026.089 — the suite passed on Qt 6.12.1 and the bundle
built cleanly, which is the point: nothing fails, the app simply stops
launching for anyone who has not upgraded macOS. The wheel *tags* do not say
this either (6.12.1's reads `macosx_14_0`); only `LC_BUILD_VERSION` does,
which is why the build script reads it from the finished bundle. 6.11.3, the
last patch of that minor, is where the lock sits.

The groups are kept apart so that no environment carries more than it needs:

| Command | Holds | Use when |
|---|---|---|
| `uv sync` | the runtime dependencies | running Neight from source |
| `uv sync --group dev` | the above plus `pre-commit` and `ruff` | ordinary development |
| `uv sync --group build` | the runtime plus `pyinstaller` | building a distributable |
| `uv sync --group design` | the runtime plus `pillow` | regenerating icons from `design/` |

The split is not tidiness. PyInstaller's hooks bundle whatever they can import,
so a package installed for an unrelated reason ends up inside a shipped binary —
which is exactly what happened, and why `pillow` is in a group of its own and
`dev` is never the environment a release is built from.

> Neight uses **PySide6 exclusively**. All PyQt5 references have been removed. There is no Qt5 fallback.

---

## Building Distributables

### Windows build

See [Windows](#windows) — the clean-build-environment requirement, the build
itself, and the Store package are all covered there.

### macOS build

See [macOS](#macos) — the interpreter requirement, the build itself, signing,
and the App Store path are all covered there.

---

## Publishing a build

**Neight has no GitHub Releases.** Stable installs go through the app stores —
[Mac App Store](https://apps.apple.com/app/neight/id6800348235?mt=12) and
[Microsoft Store](https://apps.microsoft.com/detail/9pj70ndp41lv), both live —
and the direct downloads come from the `dist-latest` branch. The GitHub Releases that used to exist were
deleted once the stores took over, because they were a third channel nobody
used, serving binaries that no longer matched what anyone should install. The
version tags (`v2026.045` … `v2026.065`, `release-2026.077` and
`release-2026.078`) were kept: they cost nothing and
`CHANGELOG.md` refers to those versions.

There is therefore no release script to run. `release_macos.sh`,
`release_windows.ps1` and `release_install_notes.md` were removed for the same
reason; recover them from git history if a GitHub release is ever wanted again.

### Publishing is opt-in

Both build scripts can force-push the artifact they just produced to the
[`dist-latest`](#the-dist-latest-branch) branch, which is what the website and
`README.md` link to — but only when asked:

```bash
./buildme_mac_app.sh --publish                        # macOS, on a Mac
gh workflow run windows-build.yml -f publish=true     # Windows, on GitHub
```

**The Windows download is built on GitHub** (since 2026.090), by
[`windows-build.yml`](.github/workflows/windows-build.yml). It can also be
started from the repository's **Actions** tab: *Windows build*, **Run
workflow**, tick *publish*. It builds the version committed on the branch you
run it from (no bump, so push first), runs the same `buildme.bat`, opens the
built exe once and, only from `main` with *publish* ticked, replaces
`Neight.exe` on `dist-latest`, leaving the Mac zip alone. Without the tick the
exe is just an artifact on the run. Every run also packages the Store `.msix`;
see [Submitting to the Microsoft Store](#submitting-to-the-microsoft-store). `buildme.bat --publish` still works on a PC
that can run the build.

Without the flag the build is a local artifact in `dist/` and the public
download is untouched. The script says which of the two happened, in those
words, as its last line.

> **This was the other way round until 2026.089**, and unconditionally so: the
> publish was simply the last step of every build. That meant a build to check
> that a change compiled, a build for the signer, and a build meant for release
> were indistinguishable to everyone downloading from the website — the
> unverified one went live the moment PyInstaller finished. A release is a
> deliberate act and now has to be spelled that way; everything else stays
> local.

The artifacts, and the URLs they are served from:

| Platform | Artifact | Direct link |
|---|---|---|
| Windows | `Neight.exe` | `https://raw.githubusercontent.com/venkatarangan/neight/dist-latest/dist/Neight.exe` |
| macOS | `Neight-mac-arm64-unsigned.app.zip` | `https://raw.githubusercontent.com/venkatarangan/neight/dist-latest/dist/Neight-mac-arm64-unsigned.app.zip` |

Both are **unsigned**, always the newest build, and carry no version history —
each build replaces the last. These are the links to give a developer or a
technical tester.

### Check your Git identity first

This applies to a publish from your own machine; the GitHub workflow commits as
`github-actions[bot]`. A local publish step makes a commit on `dist-latest`, in a
temporary clone, so it takes your **global** Git identity, and that address is public once pushed.
Each machine has its own, and on Windows `git.exe` and WSL's `git` have
separate ones. Check the one the build will use:

```bash
git config --global user.email       # macOS
git.exe config --global user.email   # Windows, from WSL
```

It should be the GitHub `noreply` address. If a publish has already gone out
with another one, set it and publish again: the branch's single commit is
amended and force-pushed. GitHub may serve the old commit by its ID for a
while afterwards.

### Commit the version bump

The build scripts bump `VERSION` in `neight.py` and leave the tree dirty by
design. Commit and push that bump, so the version a user sees in **Help > About**
corresponds to source that is actually on `main`. `build_msix.ps1` enforces
this — it refuses to package while the tree has uncommitted changes.

Both scripts take `--no-bump` to rebuild at the committed version instead,
which is what the second platform uses: a Windows build of the same commit must
carry the same version number, not one of its own.

### Going to the stores

- **Microsoft Store:** package the `dist\Neight\` folder with `build_msix.ps1` and
  submit through Partner Center. See
  [Microsoft Store (MSIX) Packaging](#microsoft-store-msix-packaging) below.
- **Mac App Store:** signing and submission happen on someone else's machine.
  See [Signing for the Mac App Store](#signing-for-the-mac-app-store).

---

## Windows

Building the `.exe`, the Microsoft Store package, and Explorer's file
associations — the Windows-specific counterpart to [macOS](#macos) below.

### Building the app

**Both Windows builds are made on GitHub**: for the Store package see
[Submitting to the Microsoft Store](#submitting-to-the-microsoft-store), for the
direct download [Publishing is opt-in](#publishing-is-opt-in). What follows is
for building on a Windows PC instead. That PC must have
**Smart App Control off**: with it on, Windows blocks the unsigned Python that
uv installs (`python.exe - Bad Image`, `0xc0e90002`).

**For the Microsoft Store, one local command does everything** — checks the tools,
builds, launch-tests and packages `dist\Neight.msix`:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_store.ps1                 # tools already installed
powershell -ExecutionPolicy Bypass -File .\build_store.ps1 -InstallTools   # installs uv, git, Windows SDK first
```

Python itself is not installed by hand: uv fetches the exact 3.14 the lock
needs. The only tool that is not obvious is the Windows SDK, for `makeappx.exe`.
The script builds the version already committed (no bump), so commit first.

Underneath, `buildme.bat` runs PyInstaller against the checked-in
`packaging\Neight.windows.spec` **twice, for two different layouts**:

| Output | Layout | For |
|---|---|---|
| `dist\Neight\Neight.exe` + `_internal\` | onedir | **the Microsoft Store** — `build_msix.ps1` packages this folder |
| `dist\Neight.exe` | onefile | the unsigned direct download only (`--store-only` skips it) |

```bat
buildme.bat                 # bump VERSION, build both
buildme.bat --no-bump --store-only
```

**The Store build must never be onefile.** A onefile exe unpacks about 115 DLLs
and `.pyd` files into `%TEMP%` on every launch. Microsoft's signature covers the
files *in the package*, so on a PC with **Smart App Control** on, Windows
refuses the unpacked copies and the app dies at start with *DLL load failed
while importing unicodedata: An Application Control policy has blocked this
file* (2026.089 shipped like this). A PC with the protection off runs it fine,
so it passes every ordinary test. The rule is enforced three times:
`packaging\check_package_layout.py` after the build and again inside
`build_msix.ps1`, and `tests/test_windows_packaging.py` in CI. The checker also
reads every bundled DLL's import table and fails if one needs a library that is
neither in the folder nor in System32, which is how an over-trimmed bundle would
show itself. Smart App Control is a Windows setting, so the last proof is manual:
install a Partner Center *package flight* on a PC with it on. (2026.090 was
checked on the public Store release instead, 2026-12-21.)

The spec also leaves out Qt parts a text editor never loads (Qt Quick/Qml, the
on-screen keyboard, software OpenGL, Qt PDF, translations — about half the
bundle) and keeps UPX off. Before dropping any further DLL, check the PE import
tables of what remains, as the spec's comment describes.

**uv has to be installed on the Windows machine** — `winget install astral-sh.uv`
— because the script resolves its interpreter the same way the macOS one does.

For a release build, use an environment holding the runtime dependencies plus
PyInstaller and **nothing else**. This is not theoretical: an ordinary
development environment once produced a **68.2 MB** `Neight.exe` where the same
source built clean gives **50.4 MB** — `pillow` and `python-pptx`, discovered
and bundled by PyInstaller's hooks even though Neight never imports either,
were the culprits. That 68.2 MB build was the public Windows download for three
weeks. The `build` group exists to make that impossible:

```powershell
Remove-Item -Recurse -Force .venv   # if the existing one has drifted
uv sync --group build
buildme.bat
```

Run `uv sync --group dev` **after** the build to get the pre-commit hooks back
— the development environment is fine to have, just not while PyInstaller is
looking. Note that `--group build` *replaces* what is in `.venv` rather than
adding to it, which is the point: `pillow` cannot be bundled by accident if it
is not installed.

`buildme.bat --no-bump` builds the version already committed in `neight.py`
instead of bumping it. Use it when Windows is catching up to a version macOS
already set — the two platforms build on separate machines, so `VERSION`
drifts between them, and bumping again on a catch-up build would leave the
two `dist-latest` artifacts permanently one version apart. It also leaves the
tree clean, so `build_msix.ps1` can run straight afterwards without an
intervening commit.

**From a WSL shell,** with the clone on the Windows drive:

```bash
uv.exe run --locked --group build cmd.exe /c "buildme.bat --no-bump"
powershell.exe -ExecutionPolicy Bypass -File build_msix.ps1
```

If that clone was made with WSL's `git` rather than `git.exe`, `build_msix.ps1`
refuses to run over *"uncommitted changes"* that are not there: the clone
tracks Unix file permissions, which Windows cannot see, so
`buildme_mac_app.sh` looks modified. `git config core.filemode false` in the
repository fixes it.

With `--publish`, the last step force-pushes `dist\Neight.exe` to `dist-latest` —
see [Publishing a build](#publishing-a-build) — and the script points at
`build_msix.ps1` for the Store package afterwards.

### The two channels

**Direct download** — `Neight.exe` on `dist-latest`, unsigned, built on GitHub,
the newest published build:
`https://raw.githubusercontent.com/venkatarangan/neight/dist-latest/dist/Neight.exe`.
It triggers a SmartScreen warning, since it isn't signed by a certificate
with an established reputation.

**Microsoft Store** — live at
[apps.microsoft.com/detail/9pj70ndp41lv](https://apps.microsoft.com/detail/9pj70ndp41lv).
The Store re-signs every package with its own certificate on publish, so a
Store install never shows the SmartScreen prompt the direct download does.

### Microsoft Store (MSIX) Packaging

Packages the **onedir folder `dist\Neight\`** (never the single-file
`dist\Neight.exe`; see above) as a classic Win32 app under the
**Desktop Bridge** (`EntryPoint="Windows.FullTrustApplication"`), not a
native UWP rewrite — no application source changes are needed.

**Account setup is already done.** `packaging/msix_identity.json` holds the
real Partner Center values (`Package/Identity/Name`, `.../Publisher`,
`Properties/PublisherDisplayName`), so a clean clone builds the MSIX with no
setup. They are not secret — they ship inside every installed copy — which is
why they're committed. Rebuilding this from scratch would mean registering a
free individual developer account at
[partner.microsoft.com/dashboard](https://partner.microsoft.com/dashboard),
reserving the `Neight` name under **Apps and games → + New product**, and
copying those three values from that app's **Product identity** page —
byte-for-byte, or the package is rejected.

**Building:**

```powershell
buildme.bat                 # produces dist\Neight\ (Store) and dist\Neight.exe (download)
build_msix.ps1              # produces dist\Neight.msix
```

Use `buildme.bat --no-bump` when repackaging an already-committed version —
`build_msix.ps1` refuses to run while the tree has uncommitted changes, since
a Store submission must always trace back to source on `main`. Build the
build from the clean environment above first — the MSIX packages whatever
is in `dist\Neight\`, so a development-environment build ships the same bloat
to the Store.

`build_msix.ps1` also converts `VERSION` into the 4-part numeric version MSIX
requires (`"2026.086"` → `2026.86.0.0`); stages the whole `dist\Neight\` folder, the logo assets
from `packaging/msix_assets/Assets/` (regenerate from `neight.ico` with
`python design/gen_msix_assets.py`), and a rendered
`packaging/AppxManifest.xml.template` into `dist\msix_staging\`, deleting and
recreating that directory each run so a stray file from a locally-registered
test install can never end up in a shipped package; parses the staged
manifest before packing, since `makeappx` reports any XML problem as the same
opaque *"the package manifest is not valid"* with no line number (a double
hyphen inside an XML comment is enough to trigger it); and runs
`makeappx.exe pack` (Windows SDK — installed with Visual Studio, or
standalone from the
[Windows SDK downloads page](https://developer.microsoft.com/windows/downloads/windows-sdk/))
to produce `dist\Neight.msix`.

**Testing locally**, no signing needed — enable **Settings → Privacy &
security → For developers → Developer Mode** once, then:

```powershell
Add-AppxPackage -Register dist\msix_staging\AppxManifest.xml
```

This installs *from the build folder*, so rebuilding changes the installed
app underneath itself, and registration fails with `0x80073D02` while any
instance is running — close Neight first. It also replaces a Store-installed
copy; reinstall from the listing to get back. It's the only way to test file
associations, which don't exist until the package is installed — see
[File associations](#file-associations) below.

To test the actual signed `.msix` (closer to what Partner Center receives),
run `build_msix.ps1 -Sign`. On first use this creates a throwaway local test
certificate (`packaging\NeightTestCert.pfx`/`.cer`, gitignored — **never
commit these**) and prints the `Import-Certificate` / `Add-AppxPackage`
commands to trust and install it. Local testing only; never uploaded, and has
no bearing on Store submission.

#### Submitting to the Microsoft Store

The package is built on GitHub, so no Windows build tools are needed.

**1. Give it a new version.** Partner Center rejects a version it already has.
Bump, re-lock (the lock file records the project version, and the build refuses
a stale one), commit and push:

```bash
python3 increment_version.py
uv lock                      # no --upgrade
git commit -am "Bump version for a Store release" && git push
```

Add the `CHANGELOG.md` entry in the same push.

**2. Build it.** On github.com open the repository, then **Actions** → **Windows
build** → **Run workflow** (branch `main`) → **Run workflow**. Leave *publish*
unticked unless the direct download should be replaced too. It takes a few
minutes. The same from a terminal: `gh workflow run windows-build.yml`.

**3. Download it.** Signed in to GitHub, open the finished run (green tick) and,
under **Artifacts** at the bottom of the page, click
**Neight-store-msix-<version>**. It arrives as a zip; extract `Neight.msix`
from it. From a terminal instead:

```bash
gh run list --workflow windows-build.yml --limit 1          # note the run ID
gh run download <run-id> -n Neight-store-msix-<version> -D <folder>
```

GitHub deletes run artifacts after 90 days at most; run it again if it is gone.

**4. Submit it.** At
[partner.microsoft.com/dashboard](https://partner.microsoft.com/dashboard):
**Apps and games** → **Neight** → start a new update (submission) →
**Packages**: upload `Neight.msix` → **Store listings**: fill in *What's new in
this version* → **Submit for certification**. Partner Center signs the package
on publish; do not sign it yourself. Screenshots, description and age rating
carry over from the previous submission.

**5. Check it on a Smart App Control PC.** Safest is to send it to a *package
flight* first (a test group holding your own Microsoft account), install from
the Store on a PC with Smart App Control on, confirm it opens and **Help →
About** shows the new version, then submit publicly. The downloaded `.msix` is
unsigned, so it cannot be installed directly for this test.

### File associations

`.txt`, `.md` and `.markdown` are declared in
`packaging/AppxManifest.xml.template` — the only mechanism the shell honours
for a packaged app, and what puts Neight in Explorer's **Open With** menu on
a Store install. The unpackaged `.exe` has no association at all, so neither
a source checkout nor a bare `Neight.exe` can exercise this path; test it by
registering the package locally (above) and checking `.txt`, `.md` and
`.markdown` by hand.

**No application can make itself the default handler on Windows** — the
`UserChoice` registry value has been hash-protected since Windows 8.
Appearing in Open With is the most any app may do; don't accept a "fix" that
claims otherwise. Do not reintroduce registry writes to
`HKCU\Software\Classes`: Neight used to do this and it broke on the move to
the Store, since the writes don't survive and the open command would name a
`WindowsApps` path containing the version number, which disappears at the
next update. `_win_repair_orphaned_associations()` exists to clean up what
that left behind.

---

## macOS

Building the bundle, the two channels it ships through, and the App Sandbox —
which is the only part of `neight.py` where ordinary Python file I/O is wrong.

### Building the app

Apple Silicon only: the spec sets `target_arch='arm64'` and
`buildme_mac_app.sh` refuses to run on an Intel host.

**Never build with Homebrew's interpreter.** The interpreter sets the bundle's
macOS floor, and it is the single most consequential choice here. The real floor
is the highest `minos` among the bundled binaries: PySide6 6.11's own bindings
are built for 15.0, so nothing lower is reachable without changing Qt — but
Homebrew's Python is compiled for the macOS running it and drags the floor up to
that, which is how 2026.081 and 2026.082 shipped bundles almost nobody could
run.

uv's managed interpreters are fine: they are python-build-standalone builds and
report `minos 11.0`, comfortably under PySide6's own 15.0, so they do not raise
the floor. python.org's framework builds (`minos 10.15`) are equally fine.
**Check whichever one you are about to build with**, because this is cheap and
the failure is not:

```bash
otool -l "$(uv python find 3.14)" \
  | awk '/LC_BUILD_VERSION/{f=1} f&&/minos/{print;exit}'
```

Anything reporting the current macOS version is Homebrew's. The script also
measures the finished bundle — the highest `minos` across every Mach-O in it —
and **refuses to go any further** if that exceeds the spec's declared
`LSMinimumSystemVersion`, leaving `dist/Neight.app` unsigned and unzipped so it
cannot be handed over or published by accident. It names the binaries
responsible, because the two causes want opposite responses: a wrong
interpreter is a mistake to fix, while a dependency that raised its own floor
is a decision about which users to drop.

`--allow-floor-raise` is how you say the new floor is intended; it corrects the
plist and continues, and the spec should then be updated so the next build
needs no flag. This check used to print a warning and carry on, which is how
2026.089 nearly shipped a macOS-26-only bundle: every test passed, the bundle
built cleanly, and the one line that knew was buried in PyInstaller's output.

Build from the `build` group and nothing wider, because PyInstaller's hooks
bundle any optional package they can import:

```bash
uv sync --group build
./buildme_mac_app.sh                 # local artifact in dist/, nothing published
./buildme_mac_app.sh --publish       # ...and replace the public download
```

**Keep your username out of a published build.** A uv-managed Python records
its own install folder, and PyInstaller bundles that record, so the default
location puts `/Users/<you>/...` inside the app. Before `--publish` or a signer
handover, build with a copy installed somewhere neutral:

```bash
export UV_PYTHON_INSTALL_DIR=/Users/Shared/neight-build/python
export UV_PROJECT_ENVIRONMENT=/Users/Shared/neight-build/venv
export UV_PYTHON_PREFERENCE=only-managed
export PYTHON_BIN=/Users/Shared/neight-build/venv/bin/python
uv sync --locked --group build
./buildme_mac_app.sh --no-bump --publish
```

`PYTHON_BIN` still overrides the interpreter if you need a specific one; left
unset, the script uses `.venv/bin/python` that `uv sync` just created.

The script validates the entitlements file, bumps `VERSION`, runs PyInstaller
against `packaging/Neight.macos.spec`, measures the finished bundle and raises
`LSMinimumSystemVersion` if it claims more than it can honour, ad-hoc signs
without entitlements, and, with `--publish`, force-pushes the zip to
`dist-latest`. Read the floor
line it prints — `Declared: 15.0   Actually required by the binaries: 15.0`,
with no WARNING block, is success.

> `--publish` replaces the public macOS download that the website and
> `README.md` link to. Without it the build stays in `dist/`. Commit the version
> bump afterwards either way.

### The two channels

**Direct download** — the unsigned zip on `dist-latest`, for developers and
testers. Ad-hoc signed, carrying **no entitlements**: stamping
`com.apple.security.app-sandbox` onto a build with no provisioning profile
sandboxes an app that has nothing to make the sandbox workable. If Gatekeeper
blocks it, right-click → **Open**, or `xattr -dr com.apple.quarantine
/Applications/Neight.app`.

**Mac App Store** — [`id6800348235`](https://apps.apple.com/app/neight/id6800348235?mt=12),
bundle identifier `com.murasu.neight`. Signing and submission happen on the
signer's machine, not here; this repository only produces the unsigned bundle.

> **The live Store build is current.** **2026.089** (App Store version 1.0.3,
> macOS 15 or later) has been live since 2026-12-13. It carries the rewritten
> save path: retries, Neight's own bookmarks and Writing Folders.

**Microsoft Store** — the live build is **2026.090**, confirmed to open on
Windows 11 with Smart App Control on (2026-12-21). It was a Windows-only
release, so the Mac stays on 2026.089.

### Signing for the Mac App Store

[`packaging/Neight.entitlements`](packaging/Neight.entitlements) is the source
of truth; the signer passes it to `codesign --entitlements`. It declares
`app-sandbox`, `files.user-selected.read-write`, and both
`files.bookmarks.*` keys. Qt's file engine mints bookmarks on the app's behalf,
and **since 2026.089 Neight mints its own as well** — the folder grants and the
panel-free revival of a withdrawn file grant both go through
`CFURLCreateBookmarkData` with `kCFURLBookmarkCreationWithSecurityScope`, so
`files.bookmarks.app-scope` now has two users rather than one.
Deliberately absent: any `temporary-exception.files.*` key, which would ask App
Review for standing access to the user's home directory to run a text editor.

Two traps: `entitlements_file` must stay `None` in the spec (PyInstaller applies
it regardless of `codesign_identity`, which would sandbox the direct download),
and a double hyphen inside an XML comment breaks `codesign` with only
`AMFIUnserializeXML: syntax error near line N` — hence the `plutil` and
`xmllint` checks at the top of the build script.

To hand a build over, write a short note for this release in
`dist/signer-handover/`: the version, the artifact SHA-256, what changed, and
what only a signed build can show. Take the hash **after** the last build,
because every run produces a new artifact and a stale hash is worse than none.
Then assemble one zip:

```bash
mkdir -p dist/signer-handover          # your note goes in here
shasum -a 256 dist/Neight-mac-arm64-unsigned.app.zip   # paste into the note

V="$(grep -m1 '^VERSION' neight.py | cut -d'"' -f2)"
cp dist/Neight-mac-arm64-unsigned.app.zip \
   packaging/MAC-APP-STORE-SIGNING.md \
   packaging/Neight.entitlements  dist/signer-handover/
(cd dist/signer-handover && zip -q -X -r "../Neight-${V}-for-signing.zip" .)
```

`Neight-*-for-signing.zip` and `dist/signer-handover/` are both in
`.gitignore`; per-release notes are not committed. The 2026.089 set was removed
once that release went live and makes a good model:
`git show 9e9c735:packaging/HANDOVER-MAC-APP-STORE.md` (also
`SIGNER-README-FIRST.md` and `SIGNER-VERIFY-2026.089.md`, which explains the
auto-save log's `route=` values).

Confirm what a signed bundle actually carries with
`codesign -d --entitlements :- /Applications/Neight.app`.
[`packaging/MAC-APP-STORE-SIGNING.md`](packaging/MAC-APP-STORE-SIGNING.md) holds
the procedure, the signing rules, and the open items with the signer.

### The App Sandbox

The Store build runs sandboxed; the direct download does not. Four rules follow,
each easy to break by writing perfectly ordinary Python.

**1. User files go through Qt, not Python.** Qt 6.11 registers a
`SecurityScopedFileEngineHandler` in any sandboxed process: it consumes the
Powerbox grant the moment the Open or Save panel closes, keeps it as a bookmark
of its own, and redeems it only for I/O through Qt's file classes. Python's
`open()` and `pathlib` bypass file engines entirely and are denied with `EPERM`
on a file the user just picked — which is why every Store build before 2026.086
could not open a file, and why minting our own bookmarks (2026.082) could never
have helped: by the time that code ran, Qt had already taken the grant.

So `_open_file_path` and `_write_to_path` branch on `_macos_is_sandboxed()` and
route through `_sandbox_read_bytes` / `_sandbox_write_text`. Three things there
are load-bearing:

- **Pass the path exactly as the dialog returned it.** Qt keys its bookmark
  lookup on the incoming `fileName`; `Path()` normalisation misses it.
  `tests/test_sandbox_qt_io.py` pins this.
- **`QFile`, never `QSaveFile`.** `QSaveFile` writes to a temp file beside the
  target through an engine it constructs directly, bypassing the security-scoped
  one, and the panel grants the chosen *file*, not its *directory*; its
  `setDirectWriteFallback` escape hatch is guarded on `errno == EACCES` while
  sandbox denials return `EPERM`, so it never fires.
- **The sandboxed save is not atomic** *unless the file is inside a folder the
  user granted* — the sandbox forbids write-temp-then-rename for a per-file
  grant, because the panel grants the chosen *file*, not its directory. With a
  folder grant the directory is writable and `_write_user_text` goes back to
  `_atomic_write_text`. Do not reintroduce a sibling temp file on the per-file
  path; it is denied, not slow.
- **A per-file grant in a cloud folder will be withdrawn.** Measured, from one
  user's logs: 47 refusals in 631 sandboxed writes, every one of them inside
  `~/Library/CloudStorage`, none in an ordinary folder; a grant that failed had
  always served exactly one write, a median of 109s earlier; and it never
  recovered on its own (0 of 30 episodes). Those folders are File Provider
  volumes, and Qt's engine resolves, starts and stops the scoped access around
  *every single operation*, so the first write after a sync is the one that
  fails. Two consequences, both implemented in `_SandboxGrants`:
  **pin the access** (one read-only `QFile` held open per document, so a save
  never re-resolves a bookmark) and **own the bookmarks** (app-scoped
  security-scoped bookmarks minted while access is live, which is the condition
  the removed 2026.086 ctypes layer could not meet).
- **Never classify a refusal with `QFile.error()`.** It names the operation, not
  the reason: a denied open is `OpenError`, for `EACCES` and `EPERM` alike, and
  `PermissionsError` is a value a denied open never returns. Use `_is_denied`,
  which reads the errno. The previous code compared against `PermissionsError`
  and so recognised none of 24 real refusals, and the test that was supposed to
  cover it passed only because it mocked `QFile.error()` into returning that
  value. `tests/test_sandbox_qt_io.py` now provokes real `EACCES` and `EPERM`
  denials with `chmod` and `chflags uchg`.

**2. `Path.home()` is the container, not the user's home.** `HOME` is redirected
to `~/Library/Containers/com.murasu.neight/Data/`, so `~/Documents/Neight/` is a
folder no user can find and macOS deletes with the app. `_get_app_data_dir()`
returns Application Support when sandboxed; `_default_start_directory()` finds
the real Documents through `pwd.getpwuid(os.getuid())`, since the passwd
database is not redirected, and a container path is never persisted to settings.

**3. Detect with the OS, not the environment.** `_macos_is_sandboxed()` calls
`sandbox_check(getpid(), NULL, 0)`. `APP_SANDBOX_CONTAINER_ID` is set under a
Terminal launch but absent under LaunchServices — every Store user's
double-click — so keying off it disables this layer for exactly the people it
exists for.

**4. Two operations are forbidden and one fails silently**, all three already
handled: exec'ing a binary outside the bundle (revealing a folder uses
`QDesktopServices`), writing the Launch Services handler database (the "default
handler" button is disabled in the Store build, though reading the current
handler still works), and `QPrinter`, which reports nothing when a write is
denied — `_verify_pdf_written` checks the file before either PDF exporter claims
success.

Nobody working on this repository can sign a sandboxed build, so the code
narrates itself: launch with `NEIGHT_SANDBOX_DIAG=1` and every stage of the file
paths logs to `sandbox-diagnostics.log` in the container's Application Support
folder, with Qt's own `errorString()`. Unset, nothing is written or read.

### Open With

`packaging/Neight.macos.spec` declares `CFBundleDocumentTypes` for plain text
and Markdown, which is what puts Neight in Finder's **Open With** menu. macOS
delivers the file as an Apple Event (`QFileOpenEvent`), not in `argv`;
`NeightApplication` handles it at startup and while running, buffering files
that arrive before the window exists.

---

## Why `dist/` Isn't on GitHub

`dist/` is gitignored on `main`, and has been since 2026-07-27. It didn't
start that way: `dist/` and a since-removed `stable/` used to be committed
directly, which
meant 127 MB of binaries — 2.68 GB once every past build was counted across
history — so a plain `git clone` pulled down every `.app` and `.exe` ever
built, and every commit that shipped a build was an opaque binary diff. History
was rewritten with `git-filter-repo` to strip both directories from every
commit. At the time nothing was lost, because every binary had also been
published to GitHub Releases — see `knownbugs/MACOS-VALIDATION-RESULTS.md`
(decision C4) for the full account, including the safety branch kept in case
anything turned out to be missing.

> Those Releases have since been **deleted**, so that fallback copy of the old
> binaries no longer exists. The version tags remain, and they point at the
> source each build came from, which is the part worth keeping. Nothing in the
> project depends on the old binaries; noted so nobody goes looking for them.

The practical effect: cloning `main` today gets you a source checkout only, and
binaries live in exactly one place —

- **The `dist-latest` branch**, which serves both the external signing workflow
  *and* the direct-download links on the website, `README.md` and
  `ADVANCED.md`. Described next.

### The `dist-latest` branch

An external code-signing workflow (outside this repo) needs to fetch the
freshly built, *unsigned* Mac and Windows artifacts before they're signed and
released. It does that over a plain `raw.githubusercontent.com` URL — which,
unlike a Release asset, only ever serves a file that is actually committed to
some branch. `dist/` being gitignored on `main` breaks that fetch, and
committing binaries back onto `main` to fix it would undo the entire point of
the rewrite above.

`dist-latest` is a separate branch, unrelated to `main`'s history, that exists
solely to hold the *current* Mac and Windows build artifacts, at these fixed
URLs:

```
https://raw.githubusercontent.com/venkatarangan/neight/dist-latest/dist/Neight-mac-arm64-unsigned.app.zip
https://raw.githubusercontent.com/venkatarangan/neight/dist-latest/dist/Neight.exe
```

The Mac artifact is published by `buildme_mac_app.sh --publish` and the Windows
one by the [`windows-build.yml`](.github/workflows/windows-build.yml) workflow
(or `buildme.bat --publish`), in each case only after a successful build. Each
publish **amends** the branch's one existing commit and force-pushes, rather
than adding a new commit on top, so the branch is always exactly one commit
holding only the current binaries. Without that, it would slowly turn into
the same kind of binary graveyard `main` used to be, just one branch over. The
macOS and Windows steps each touch only their own file, so either script can
run independently — at its own time — without clobbering whatever the other has
already published. The local scripts run inside a throwaway
temporary clone, so the real working tree (checked out on `main`) is never
touched, and a publish failure — no network, no `origin` remote — is reported
but does not fail the build; the app is already built (and, on macOS, signed)
by that point regardless.

There is nothing to merge or review on this branch. It's a side channel for
one external consumer, not something that ever becomes part of `main`.

---

## Architecture

Architecture overview for Python developers — covers all seven areas: runtime entry flow, UI & editor engine, persistence & autosave, platform integrations, data locations, outputs, and tech stack. Internal components are shown in white, I/O boundaries in amber, and data/control flow as solid arrows.

![Neight architecture overview for Python developers — runtime entry, UI engine, persistence, platform integrations, data locations, outputs, and tech stack](docs/neight-architecture.png)

Neight is a single-file Python application (`neight.py`) built on PySide6. There are no modules, packages, or service layers — all logic lives in one file for portability and simplicity. The main architectural elements are:

- **`NeightApplication` (QApplication subclass)** — custom app class that handles macOS `QFileOpenEvent` (Apple Events / Open With) both at startup and while running
- **`Notepad` (QMainWindow)** — main window, menus, settings lifecycle
- **`CodeEditor` (QPlainTextEdit subclass)** — the editor widget with custom key handling, drag-drop, font zoom via Ctrl+Scroll, triple-click search, and plain-text paste
- **`SpacedPlainTextDocumentLayout` (QPlainTextDocumentLayout subclass)** — custom layout engine for per-visual-line spacing
- **`WordIndexOverlay` (QWidget)** — floating overlay that numbers each word in the document
- **`FindReplaceDialog` (QDialog)** — modeless find/replace with an escape sequences helper (`\n`, `\t`, `\r`, `\xHH`, `\u0000`, etc.)
- **`LineNumberArea` (QWidget)** — gutter sidebar showing paragraph-level line numbers
- **`ClickableLabel` (QLabel)** — emits a `clicked` signal; used for the Words: status bar label
- **`SettingsManager`** — settings path resolution (primary → fallback), load/save, legacy migration, autosave log path
- **The macOS sandbox I/O layer** (module-level functions, not a class) — `_macos_is_sandboxed()`, `_sandbox_read_bytes()`, `_sandbox_write_text()`, `_get_app_data_dir()` and `_default_start_directory()`. Inside the Mac App Store sandbox, user-file I/O must go through Qt rather than Python, and app-private state must not go to `~/Documents`. Every one of these is a no-op outside the sandbox. See [The App Sandbox](#the-app-sandbox) — it is the least obvious part of the file.

Dialogs such as the Language Switch settings, Appearance settings, and Reading Time settings are created inline within `Notepad` methods (`_show_keyboards_dialog`, `_show_appearance_dialog`, `_show_reading_time_dialog`). Autosave writes run on a plain `threading.Thread` (not a QThread subclass); results are marshalled back to the UI thread via Qt signals.

**Data locations are conditional on macOS.** `settings.json` and the autosave log always sit in `~/Library/Application Support/Neight/` there. Presets and recovery copies go to `~/Documents/Neight/` in the direct download, but to Application Support in the sandboxed Store build from 2026.086 — `~/Documents` inside a sandbox is the container's, not the user's. The architecture diagram above shows the unsandboxed layout; treat its data-location boxes as the direct-download case.

---

## Performance Design

Neight is optimized for typing speed. Writers working in long documents, or with non-Latin scripts like Tamil, need the editor to stay fast and out of the way.

Key optimizations:

- **Debounced status bar updates** — word, sentence, and character counts update 250 ms after you stop typing, never on every keystroke. If all counters are hidden, the O(n) full-text copy is skipped entirely.
- **Debounced word-match highlighting** — the whole-document word scan is deferred 80 ms after selection changes, with an early-exit if the selected word has not changed since the last scan.
- **Smart token reuse** — when both word count and reading time are enabled, the word tokenization pass runs only once per update cycle.
- **Auto-save on a background thread** — disk writes run entirely off the UI thread. The document text is snapshotted on the UI thread before the write begins; results are posted back via Qt signals.
- **`contentsChange` signal** — Neight uses Qt's lower-level `contentsChange` signal (which fires with change coordinates) rather than `contentsChanged` (which fires blindly for every event), so updates can be targeted rather than global.
- **Custom line spacing engine** — Qt's `QPlainTextEdit` does not support true line-height adjustments through its standard formatting API. Neight uses a custom `SpacedPlainTextDocumentLayout` subclass that overrides `blockBoundingRect()` to reposition every visual `QTextLine` within each paragraph's layout. This produces genuine per-visual-line spacing — identical in effect to Word's line spacing — so wrapped lines within a paragraph are spaced, not just paragraph breaks.

---

## Implementation Notes

### Sentence count

Sentence count is calculated from sentence-ending punctuation rather than grammar analysis. Neight splits text on common boundaries (`.`, `!`, `?`, and several Unicode equivalents), ignores empty fragments, and counts what remains. Lightweight, fast, and practical for mixed-language drafts.

### Saving: one owner, and a queue

`DocumentSaver` owns every write of the user's file. Before it existed, three
paths wrote one — the manual save, the autosave worker and the failure copy —
each with its own idea of what to do when a write did not land, and whichever
got there first decided what the user saw. A modal dialog and a Save panel both
appeared, for a condition the application can now usually repair by itself.

The rule it enforces: **a write that does not land is queued, not announced.**
The current text goes to one emergency copy in the app's own folder (rewritten
in place on each attempt, so a bad afternoon leaves one file and not thirty),
the write is retried on a widening schedule (5s, 15s, 45s, 2m, then every 5m),
and the state is carried by the status bar and a `(not saved yet)` marker in the
title. Autosave keeps running. The only dialog is at closing time, in
`_maybe_save_changes`, and even then one more attempt is made first — the usual
cause is a permission that has come back.

`_write_user_text` is the single door to the disk, and picks a strategy in
order: a granted folder's atomic write, Qt's per-file grant (with
`_SandboxGrants.revive_file` as the silent recovery behind a refusal), or plain
POSIX with retries. Every write logs which door it took, which is what makes a
field report readable — `route=folder-grant` means the durable permission
carried it, `route=qfile-revived` means it had been refused and Neight got its
own access back without troubling anybody, and `route=denied (...)` means it is
queued.

### Autosave watchdog and diagnostic log

Neight appends a timestamped line to a diagnostic log in the same folder as
`settings.json` for every sandboxed write, every retry, every queued write and
every watchdog firing. The watchdog releases a write whose thread has stopped
answering (a disconnected network drive, a wedged sync client) after twice the
autosave interval, at minimum four minutes, invalidating its snapshot so it can
never land on top of newer text afterwards.

The log is named with today's date: `neight_autosave_YYYY-MM-DD.log`. A new file
is started each calendar day, so no single log file grows unbounded.

Reading one: `writes-since-grant` is the field that found the cloud-folder bug —
a grant that was about to die had always served exactly one write. `attempt`
counts retries of a queued write. `owns-document` is the advisory lock, so two
windows on one file can be told apart.

### Settings validation

All numeric settings loaded from `settings.json` are validated and clamped before use. A corrupted or maliciously crafted settings file cannot cause a crash or out-of-range value being applied to the UI:

- Font size is clamped to 4–256 pt
- Auto-save interval is restricted to the allowed set `{0, 2, 5, 15, 30}` minutes
- Font family must be a string
- File size is checked before loading — files larger than **50 MB** are rejected with a clear error message

### Customizable URL prefixes

Two URL prefixes in `settings.json` can be updated without rebuilding the app:

- `google_search_url_prefix` — used by **Edit → Search with Google** (`Ctrl+E`)
- `sorkuvai_search_url_prefix` — used by the right-click **Search Sorkuvai** context menu item

Update either prefix if the service URLs change.

---

## Project Layout

```
neight.py              — the entire application
neight.ico / .icns     — app icons
pyproject.toml         — dependencies, declared as bounds, in four groups
                         (runtime, dev, build, design) so no environment
                         carries more than it needs
uv.lock                — the exact resolved versions, committed; this is what
                         a build actually links against
buildme.bat            — Windows build script
.github/workflows/     — checks.yml (tests on every push) and windows-build.yml
                         (builds and publishes the Windows download, by hand)
buildme_mac_app.sh     — macOS build script
build_msix.ps1         — packages the dist\Neight\ folder as a Microsoft Store MSIX
                         (see "Microsoft Store (MSIX) Packaging" above)
build_store.ps1        — one command: tools check, build, launch test, MSIX
packaging/             — the PyInstaller specs the build scripts use:
                         Neight.windows.spec (onedir for the Store, onefile for the
                         direct download) and Neight.macos.spec (BUNDLE), plus
                         check_package_layout.py, which refuses a Windows folder
                         build that Smart App Control would block.
                         These are build inputs, not generated output — do not
                         build with a bare `pyinstaller ... neight.py`, which
                         overwrites a spec instead of using one.
                         Also: Neight.entitlements (the Mac App Store sandbox
                         entitlements, applied by the signer, not by this repo's
                         build), MAC-APP-STORE-SIGNING.md (sent to the signer
                         with a build); plus AppxManifest.xml.template, msix_identity.json
                         msix_assets/ for the MSIX package above, and
                         store-art/ (Partner Center poster and box art;
                         dark is the submitted one, light is a backup).
design/                — icon generators, MSIX asset generator, Store art
                         generator (gen_store_art.py), and architecture
                         infographic source
knownbugs/             — documented Qt-level bugs, validation runs and fix records
handover/              — local-only session handover, gitignored (see "Handover" below)
tests/                 — regression suite, run in CI on ubuntu-latest
screenshots/           — screenshots used in documentation
dist/                  — build output (gitignored — see "Why dist/ Isn't on GitHub")
CHANGELOG.md           — what changed in each build, tagged by platform
```

Also on GitHub: a `dist-latest` branch, unrelated to `main`'s history, that
exists only to hold the current unsigned Mac and Windows build artifacts for
an external code-signing workflow. See "Why `dist/` Isn't on GitHub" above.

### Handover

`handover/HANDOVER.md` is the end-of-session record — what changed, what was
verified (and what was not), and the owner's to-do list. It is **gitignored and
local to each machine** (Windows and macOS each keep their own), so it never
travels with the repository; anything that must outlive a session belongs in
`CHANGELOG.md` or this file. `CLAUDE.md` makes writing it a standing end-of-session
step. Session notes used to live in a tracked `session-notes/` folder; it was
removed on 2026-12-17 and is still in git history (commit `6986287`).

**History was rewritten in July 2026 and again on 2026-12-14**, so a clone older
than that must be cloned again, not pulled or pushed from.

### Regression suite

Plain scripts rather than pytest, so CI needs nothing beyond the locked runtime
dependencies.
Run them before pushing:

```bash
QT_QPA_PLATFORM=offscreen python3 tests/test_startup_settings.py
QT_QPA_PLATFORM=offscreen python3 tests/test_text_integrity.py
QT_QPA_PLATFORM=offscreen python3 tests/test_cursor_layout.py
QT_QPA_PLATFORM=offscreen python3 tests/test_input_gestures.py
QT_QPA_PLATFORM=offscreen python3 tests/test_selection_counts.py
QT_QPA_PLATFORM=offscreen python3 tests/test_unsaved_prompt.py
QT_QPA_PLATFORM=offscreen python3 tests/test_sandbox_qt_io.py
QT_QPA_PLATFORM=offscreen python3 tests/test_windows_packaging.py
```

Each exits non-zero on failure and prints failures as GitHub Actions
annotations. `.github/workflows/checks.yml` runs exactly these, but only on
`ubuntu-latest` — there is no Windows or macOS leg, so a platform-specific
regression (like a Windows path-handling bug) is only caught by running the
suite locally on that platform before pushing. See
[tests/README.md](tests/README.md) for what each one guards and why.

---

## Known Qt Issue

Tamil text navigation in Qt-based editors has a segmentation quirk for some consonant + pulli + consonant combinations. The caret or selection can jump across a whole cluster instead of stepping through individual logical letters.

This is a Qt-level behavior, not specific to Neight. Detailed notes and reproduction examples are in [knownbugs/Bug in QT for Tamil text handling.md](knownbugs/Bug%20in%20QT%20for%20Tamil%20text%20handling.md).

---

## Tamil Text Safeguards

### The problem: LLM tokenization corruption of Tamil vowels

Tamil text in this project is vulnerable to silent corruption by LLMs (including Claude Sonnet 4.6 and GitHub Copilot). These models have a known tokenization bias with Indic scripts that causes them to silently substitute visually similar but phonetically distinct vowel marks. Specifically, they replace the short 'o' vowel ொ with the long 'ō' vowel ோ, producing a word that does not exist in Tamil. We caught this class of bug in output generated by the app itself.

The corrupted form is never correct. It is not a spelling variant — it is a non-word. No developer, tool, or automated system should ever write or commit it.

### Safeguards in place

Three layers of protection have been added to this project:

1. **Pre-commit hook** (`.pre-commit-config.yaml`) — a `pygrep`-based hook scans `.py` and `.html` files for the corrupted form before every commit and aborts with an error if it is found. It also enforces UTF-8 encoding and LF line endings.

2. **GitHub Actions** (`.github/workflows/checks.yml`, `encoding-guards` job) — runs on every push and pull request, checking all `.py` and `.html` files. If the corrupted form is found, the build fails with an explicit error message.

3. **Copilot repository instructions** (`.github/copilot-instructions.md`) —
   tell AI coding tools not to retype, autocomplete, or modify Tamil strings,
   preventing corruption before either automated guard needs to catch it.

### Setup after cloning

After installing the development dependencies as described under
[Running and Building from Source](#running-and-building-from-source), activate the hook:

```bash
pre-commit install
```

This is required for the hook to run on `git commit`. Without it, the hook is inactive and the local safeguard is silently bypassed.

**Never disable or bypass the pre-commit hook** (`--no-verify`). The hook exists specifically because the corruption is invisible in most editors — it looks correct on screen but is wrong at the byte level.

### Editor encoding requirements

All source files must be saved as **UTF-8 without BOM**. The pre-commit hook enforces this via `check-byte-order-marker`, but the editor must also be configured correctly:

- The tracked `.editorconfig` sets UTF-8 and LF for the repository.
- In VS Code, set `"files.encoding": "utf8"` and
  `"files.autoGuessEncoding": false` in your user or workspace settings.
- In other editors, ensure UTF-8 without BOM is the default encoding for the
  workspace.

Saving a file in a different encoding (UTF-16, Latin-1, etc.) will corrupt Tamil characters silently and the pre-commit hook will catch it on the next commit.

---

## License

MIT License. See [LICENSE](LICENSE) for details.
