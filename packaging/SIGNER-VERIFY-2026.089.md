# Neight 2026.089 — what to check in the signed build

**For:** whoever signs and submits Neight to the Mac App Store.
**From:** the Neight repository, <https://github.com/venkatarangan/neight>.
**Date:** 2026-12-11.

This release rewrites how saving works, because the Store build could not save a
file in OneDrive or Dropbox after the first write to it. Three of the four parts
can be, and have been, tested off the sandbox. **Two cannot be tested anywhere
but in a signed build**, which is what this asks you to look at. It needs about
ten minutes and produces one text file.

Nothing here requires a submission. A local signed build is enough — any real
Developer ID or Apple Development identity will do, as the 2026-08-23 run
established.

## What was wrong, in one paragraph

In the Store build the user's own logs showed 47 refused writes out of 631, and
**every single one was inside `~/Library/CloudStorage`** — not one of the 72
writes to an ordinary local folder was ever refused. A permission that failed
had always served exactly **one** write, a median of 109 seconds earlier, and it
never recovered on its own: 0 of 30 episodes. Those folders are File Provider
volumes, and Qt's security-scoped file engine resolves, starts and stops the
scoped access around *every single write*, so the first save after the sync
service reconciles the file is the one that gets `EPERM`. Separately, the code
that was supposed to recognise such a refusal compared `QFile.error()` against
`QFileDevice::PermissionsError`, a value a denied open never returns, so all 24
auto-save failures arrived as a generic error and the recovery written for them
was never reached.

## What to check

Build and sign as usual (`buildme_mac_app.sh`, then your signing steps), then:

### 1. The ordinary case still works

Open a file from your Documents folder, type, save, wait for an auto-save tick,
save again. Nothing should look different from the build that is live on the
Store (2026.086, by our records).

### 2. A cloud folder, which is the bug

You need a OneDrive, Dropbox or iCloud Drive folder — anything under
`~/Library/CloudStorage`.

1. **New document**, type something, `⌘S`, and save it **into the cloud folder**.
2. Type more. Wait out one auto-save tick (Settings › Auto-Save Interval, set it
   to 2 minutes to make this quick), then save again by hand. Repeat a few
   times over five minutes or so, which is the window in which the old build
   failed.
3. **Expected:** every save succeeds. The title bar never shows
   `(not saved yet)`, no dialog appears, and you are never asked to pick the
   file again.
4. If a save *is* refused, the expected behaviour is still not a dialog: the
   status bar says *Not saved yet — your text is safe*, the title gains
   `(not saved yet)`, and it clears by itself within a few minutes. Please note
   whether it cleared.

### 3. The folder permission

On first launch of this version the app offers to remember a folder you write
in. Accept it and point it at your OneDrive or Dropbox folder.

- **Expected:** Settings › Writing Folders then lists it with a **✓**.
- A **⚠** with a reason beside it is the single most useful thing you could
  report back, because it means macOS would not vend a lasting bookmark and the
  reason will say why.

### 4. Send back the log and the panel

- **Help › Debug Info** → the **SAVING** section. A screenshot or copy-paste of
  it is ideal.
- The auto-save log, from the same folder as `settings.json` — in the Store
  build that is
  `~/Library/Containers/com.murasu.neight/Data/Library/Application Support/Neight/`
  — named `neight_autosave_<today>.log`.

## What the log should say

One line per write. The field that matters is `route=`:

| `route=` | Meaning |
|---|---|
| `folder-grant` | A folder you granted carried it, and the write was **atomic**. Best case. |
| `qfile` | Qt's per-file permission resolved normally, as in every previous build. |
| `qfile-revived` | It was refused, and Neight restored its own access without any panel and without troubling the user. **This is the new mechanism working** — if you see this, the fix is doing its job. |
| `python-fallback` | A Finder "Open With" hand-over carried it. Unchanged behaviour. |
| `denied (...)` | Nothing worked; the write is queued and will be retried. |

Also useful: `writes-since-grant=`. That is the field that found the bug — a
permission about to be withdrawn had always served exactly one write. A log full
of high numbers (`writes-since-grant=40`) means permissions are now surviving,
which is the whole point.

## What is already verified, so you need not check it

Run off the sandbox, on Python 3.14 with Qt 6.11.3, all 1,112 checks passing:

- Refusals are now classified by errno. `tests/test_sandbox_qt_io.py` provokes
  real `EACCES` (`chmod 400`) and real `EPERM` (`chflags uchg`, which is the
  errno a sandbox denial returns) and asserts both arrive as `PermissionError`.
  The old test asserted against a mocked `QFile` that returned
  `PermissionsError`, which is why this went unnoticed for a year.
- The queue: a refused write is copied once, retried, caught up, and never
  interrupts; `tests/test_durable_saves.py`.
- The Windows rename retry, folder containment, the strategy chain, and the
  grants store round trip; same file.

## The two things only you can see

1. **Whether macOS vends Neight an app-scoped bookmark** for a file (minted
   while the access pin holds it open) and for a folder (minted the moment the
   panel returns). Off the sandbox these calls succeed meaninglessly, so only a
   signed run proves it. If they fail, saving still works — the access pin and
   the retry queue do not depend on them — and Debug Info will say
   `CoreFoundation bookmarks: unavailable` or show the folder with a ⚠.
2. **Whether the access pin is enough on its own.** The pin holds one read-only
   `QFile` open for as long as a document is open, which keeps Qt's scoped
   access live so no save has to re-resolve a bookmark. Every refusal in the
   field happened at an open, so this should remove them outright. `route=qfile`
   with a high `writes-since-grant` is what that looks like in the log.

Thank you — the 2026-08-23 trace is what made this diagnosable at all, and the
same kind of log is all that is needed again.
