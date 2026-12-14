# 2026-12-14 — 2026.089 is live on the Mac App Store; Windows is next

Date: 2026-12-14
Context: follows
[`2026-12-11-durable-saves-and-uv-toolchain.md`](2026-12-11-durable-saves-and-uv-toolchain.md),
whose "nothing is pushed" and "which build is live" items are now settled.

## What changed

- Muthu signed and submitted 2026.089. It is **live on the Mac App Store** since
  2026-12-13 (IST), listed as version **1.0.3**, minimum macOS 15.0. The
  listing's release notes describe the save fix and Writing Folders.
- `fix/durable-saves` was fast-forwarded into `main`, which also updates the
  GitHub Pages site (`docs/` on `main`).
- README, website, changelog, privacy policy, `DEVELOPER.md` and `CLAUDE.md`
  brought up to date. Text saying every build publishes itself was corrected:
  publishing needs `--publish`.
- Two unreferenced screenshots removed, along with local build output.

**No code changed.** `VERSION` is still 2026.089.

## Windows, next

Driven from WSL Ubuntu, with the clone at `C:\devtemp\neight`. Windows needs
only Git, uv and (for the Store package) the Windows SDK.

```bash
winget.exe install Git.Git
winget.exe install astral-sh.uv
# run `wsl.exe --shutdown`, then reopen Ubuntu so PATH updates

mkdir -p /mnt/c/devtemp && cd /mnt/c/devtemp
git.exe clone https://github.com/venkatarangan/neight.git   # or: git.exe pull
cd neight
uv.exe run --locked --group build cmd.exe /c "buildme.bat --no-bump"
# test dist/Neight.exe, then:
uv.exe run --locked --group build cmd.exe /c "buildme.bat --no-bump --publish"
powershell.exe -ExecutionPolicy Bypass -File build_msix.ps1
```

Then upload `dist\Neight.msix` in Partner Center.

- Run `buildme.bat` through `uv run`: it calls a bare `pyinstaller`, which is
  otherwise not on `PATH`.
- Use `git.exe`, not WSL's `git`, in this folder. Both build scripts call
  Windows Git, and mixing the two can make the tree look modified.
- **`--no-bump` matters.** Without it Windows becomes 2026.090 and the two
  platforms drift apart. It also leaves the tree clean, which `build_msix.ps1`
  requires.
- Windows has never been built from this code, and CI runs on Linux only. Before
  publishing, run the built `.exe` and save into a OneDrive folder: the rename
  retry is the Windows-specific part of this release.
- `--publish` replaces the public `.exe`. Leave it off to test first, then run
  again with it.

## Still open

- **The public macOS unsigned download is older than the Store build.**
  `dist-latest` was last published on 2026-09-06.
  `./buildme_mac_app.sh --no-bump --publish` on the Mac brings it up to date.
- **No auto-save log from the signed build has been reviewed here**, so which
  `route=` it takes in the field is still unconfirmed. See
  `packaging/SIGNER-VERIFY-2026.089.md`.
- Qt 6.12 / macOS 26 remains a separate decision, as in the previous note.
