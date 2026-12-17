# 2026-12-14 — Windows 2026.089 published; the Mac download is next

This replaces the earlier handover note from the same day, which was removed
once the Windows build it described was done.

## State

- **Mac App Store:** 2026.089 (App Store version 1.0.3) live since 2026-12-13.
- **Windows direct download:** 2026.089 published to `dist-latest` on
  2026-12-14.
- **Microsoft Store:** `Neight.msix` (`2026.89.0.0`) built the same day, and
  being uploaded in Partner Center when this was written. **Not confirmed as
  submitted or certified.**
- **Mac direct download:** still older than the Store build.
- **Tests:** all nine suites passed on Linux. They were not run on Windows as
  part of this session. A manual save and an auto-save into OneDrive with the
  Windows build both succeeded.

## Next, on the Mac

1. **Check the clone is safe to use.** History was rewritten on 2026-12-14.

   ```bash
   cd neight
   git fetch origin
   git merge-base --is-ancestor HEAD origin/main && echo "OK to pull" || echo "Clone again"
   ```

   On **OK to pull**, run `git pull --ff-only`. On **Clone again**, rename the
   folder and clone afresh; never push from the old one. (It also says this if
   the clone has commits that were never pushed.)

2. **Set the Git identity**, because publishing makes a public commit:

   ```bash
   git config --global user.email "venkatarangan@users.noreply.github.com"
   ```

3. **Build and publish**, with Python kept out of your home folder so your
   username does not end up inside the app:

   ```bash
   export UV_PYTHON_INSTALL_DIR=/Users/Shared/neight-build/python
   export UV_PROJECT_ENVIRONMENT=/Users/Shared/neight-build/venv
   export UV_PYTHON_PREFERENCE=only-managed
   export PYTHON_BIN=/Users/Shared/neight-build/venv/bin/python
   uv sync --locked --group build
   ./buildme_mac_app.sh --no-bump --publish
   ```

   Expect `Declared: 15.0   Actually required by the binaries: 15.0`, and a
   last message saying this build is now the public macOS download.

4. **Check what was published:**

   ```bash
   git fetch origin dist-latest
   git log -1 --format='%h %ae %ce' FETCH_HEAD    # both should be noreply
   ```

5. **If you have a few minutes,** save into a OneDrive folder several times
   with the App Store build, then look at **Help → Debug Info**. No auto-save
   log from the signed build has been reviewed yet, so which `route=` it takes
   in real use is unconfirmed.

## Once Microsoft certifies the update

Change the "on the way" wording about the Microsoft Store in `CHANGELOG.md`,
`README.md` and `docs/index.html`.

## Still open

- **False warning in the log. [Both]** The first save of an untitled document
  logs `DOCUMENT LOCK: manual save written without ownership` and
  `owns-document=no`. `save_file_as` writes before it takes the lock; the
  window holds it straight afterwards, so only the log is wrong. Reproduced,
  not fixed.
- Qt 6.12 would raise the macOS floor to 26; held at 6.11.3. See
  `DEVELOPER.md`.
- Windows has no CI: the suite runs on Linux only.
- GitHub Actions warns that the actions in `checks.yml` use an old Node.
