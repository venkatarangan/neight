# 2026-12-14 — Final handover: 2026.089 on the Mac App Store, Windows next

Date: 2026-12-14
This replaces all earlier session notes, which were removed. `CHANGELOG.md`
and `DEVELOPER.md` hold the lasting reasoning.

## State

- **2026.089** is live on the Mac App Store (listed as 1.0.3, macOS 15 or
  later) since 2026-12-13. It is merged into `main`, which also serves the
  website from `docs/`.
- **Windows has not been built from this code**, and the Microsoft Store has
  not been updated.
- **Git history was rewritten on 2026-12-14** to remove personal email
  addresses. Every commit ID changed. **Delete or rename any older clone and
  clone again**; pushing from an old clone would bring the old commits back.
  The tags `v2026.077` and `v2026.078` could not be moved, so they are now
  `release-2026.077` and `release-2026.078`.

## One-time setup on Windows

In **Windows Terminal, PowerShell tab**:

```powershell
winget install Git.Git
winget install astral-sh.uv
wsl --shutdown
```

`wsl --shutdown` stops everything running in WSL, so save work there first.

## Build, in an Ubuntu (WSL) tab

```bash
git.exe --version && uv.exe --version
git.exe config --global user.name "Venkatarangan Thirumalai"
git.exe config --global user.email "venkatarangan@users.noreply.github.com"

mkdir -p /mnt/c/devtemp && cd /mnt/c/devtemp
# if a neight folder already exists here:  mv neight neight-old
git.exe clone https://github.com/venkatarangan/neight.git
cd neight

uv.exe run --locked --group build cmd.exe /c "buildme.bat --no-bump"
./dist/Neight.exe        # save into a OneDrive folder a few times
```

When that behaves:

```bash
uv.exe run --locked --group build cmd.exe /c "buildme.bat --no-bump --publish"
powershell.exe -ExecutionPolicy Bypass -File build_msix.ps1
```

Then upload `dist\Neight.msix` in Partner Center.

- `--no-bump` keeps Windows at 2026.089 and leaves the tree clean, which
  `build_msix.ps1` requires.
- `--publish` replaces the public `.exe`.
- Run `buildme.bat` through `uv run`: it calls a bare `pyinstaller`.
- Use `git.exe` in this folder, not WSL's `git`.
- `build_msix.ps1` needs the Windows SDK.
- **Set the email before publishing.** The publish step makes a commit, and it
  takes your global Git identity.

## Still open

- The public macOS unsigned download on `dist-latest` is older than the Store
  build. `./buildme_mac_app.sh --no-bump --publish` updates it.
- No auto-save log from the signed build has been reviewed, so which `route=`
  it takes in real use is unconfirmed.
- Qt 6.12 would raise the floor to macOS 26; held at 6.11.3. See
  `DEVELOPER.md`.
- Windows has no CI: the suite runs on Linux only.
- GitHub Actions warns that the actions in `checks.yml` use an old Node.
