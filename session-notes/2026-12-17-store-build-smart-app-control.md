# 2026-12-17 — The Store build would not start under Smart App Control

Supersedes the Windows half of
[2026-12-14-windows-published-mac-next.md](2026-12-14-windows-published-mac-next.md),
which is unchanged. Its Mac steps still stand.

## What happened

Microsoft certified the Windows Store update (package `2026.89.0.0`). On a
laptop with **Smart App Control** on, Neight then failed at launch with
*DLL load failed while importing unicodedata: An Application Control policy has
blocked this file* (`errors/`, not committed). On the desktop it ran. Turning
Smart App Control on there reproduced it, this time as a *Bad Image* error for
`python3.dll` in `%TEMP%\_MEI…`. That settles the cause.

**Cause.** The Store build was PyInstaller **onefile**: one exe that unpacks
~115 DLLs and `.pyd` files into `%TEMP%` on every launch. Microsoft's signature
covers the files inside the package, i.e. just the exe. The unpacked files are
unsigned and unknown, so Smart App Control refuses them. A PC with it off runs
the same package fine, so no earlier test could fail.

## What changed (2026.090, Windows only; the Mac stays on 2026.089)

- `packaging/Neight.windows.spec` builds two layouts from `NEIGHT_LAYOUT`:
  **onedir** (default, the Store build, `dist\Neight\`) and onefile (the unsigned
  direct download, `dist\Neight.exe`). UPX is off. Qt parts a text editor never
  loads are filtered out: Qt Quick/Qml, VirtualKeyboard, OpenGL and the 20 MB
  software renderer, Qt PDF, the Direct2D platform plugin, 99 translation files.
  49 MB of the old 99.7 MB.
- `build_msix.ps1` packages the whole folder, and both it and `buildme.bat` run
  `packaging/check_package_layout.py`, which rejects a onefile launcher, a
  missing runtime, and any bundled DLL importing a library that is neither in
  the folder nor in System32.
- `build_store.ps1` is the one command: checks tools (`-InstallTools` installs
  uv, git and the Windows SDK with winget), builds, launches the result once from
  a temporary copy and checks a window opens, then packages.
- `neight.py` no longer imports `subprocess`, `webbrowser` or `urllib.request`
  at start-up; each is imported by the rare action using it. That keeps `ssl`,
  `socket` and `http.client` unloaded, which in the frozen build is four fewer
  DLL loads per launch. `import neight` went from ~137 ms to ~115 ms on Linux.
- `tests/test_windows_packaging.py` (registered in CI) fails if any of this is
  undone. Mutation-checked: reverting the spec default, UPX, the staging line or
  the lazy imports each fails it.
- `uv.lock` records the project version, so it moves with `pyproject.toml`
  (`uv lock`, no `--upgrade`).

## How it was verified, and what was not

This session ran in WSL, where Windows programs cannot be started (interop is
off in `/etc/wsl.conf` on purpose). So **no Windows build, MSIX or PowerShell
script was run**.

Verified on Linux: the same spec built both layouts with Python 3.14 / Qt 6.11.3;
the trimmed onedir build launched, and a driver frozen with the same spec passed
Markdown + Pygments, PDF export, an HTTPS context, Tamil `unicodedata` and image
formats; all nine existing suites plus the new one pass; the PE import tables of
the real Windows build show no kept DLL imports a dropped one.

**Not verified:** that `dist\Neight.msix` builds and opens on Windows, and above
all that it opens with Smart App Control on. An independent review (Opus) read
the spec and scripts for Windows-specific faults and found nothing that would
break. It raised two real risks, both fixed: running `dist\Neight\Neight.exe`
by hand leaves a `settings.json` beside it that would be packaged and then
override the writable settings (now stripped by `build_msix.ps1` and rejected by
the checker, which caught exactly this in a Linux test folder), and the launch
test could have touched this PC's real settings (it now seeds its own).

## Later the same day: docs, cleanup, PII scan

- **Docs.** The problem, who was hit, the fix and the side effect are now told in
  order in `CHANGELOG.md` (2026.090), the README (news paragraph plus an
  *If Neight does not open on Windows* section carrying the exact error text, so
  an affected user can find it), and the website news card. Speed and size claims
  are worded as "should" and "smaller download" because only the file contents
  were measured (49 of 99.7 MB), not launch time or the `.msix` on Windows.
- **Cleanup.** Every tracked file is referenced by something; nothing was
  deleted. `.github/copilot-instructions.md` stays: it carries the Tamil spelling
  and branch rules. Only caches created by test runs were removed.
- **PII scan (cursory).** Tracked text: no personal email (only GitHub no-reply
  addresses), no usernames or machine names, no secrets; `/Users/x` in tests is a
  placeholder. Git authors and committers on every ref are the no-reply address.
  The seven screenshots show no name or path. `docs/Neight-Presentation.pptx`
  records the author's name as "last modified by", the same name already public as
  the git author and licence holder. `errors/` is git-ignored and holds the
  affected laptop's screenshots, including a user-profile path; keep it that way.

## Next

1. On Windows: `powershell -ExecutionPolicy Bypass -File .\build_store.ps1`
   (add `-InstallTools` if uv, git or the SDK are missing).
2. Upload `dist\Neight.msix` to Partner Center as a **package flight** first;
   install it on a PC with Smart App Control **On** and confirm Neight opens.
   Then submit publicly.
3. When 2026.090 is certified, reword the "reaches the Store once certified"
   lines in `README.md`, `docs/index.html` and `CHANGELOG.md`.
4. The direct-download `Neight.exe` still cannot run under Smart App Control; only
   a code-signing certificate would change that. Say so, don't promise otherwise.

## Still open (unchanged)

The false `DOCUMENT LOCK` warning on first Save As; Qt held at 6.11; no Windows CI;
the Node warning in `checks.yml`.
