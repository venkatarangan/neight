# Neight 2026.089 — handover for the Mac App Store update

**For:** whoever signs and submits Neight to the Mac App Store.
**From:** the Neight repository, <https://github.com/venkatarangan/neight>.
**Date:** 2026-12-11.

This is a **normal submission**, not a diagnostic: sign it as you did the build
that is live now, and upload it. This document is self-contained — you do not need the rest of
the repository.

One request beyond signing, and it is the only thing that cannot be checked
here: **please run the ten-minute pass in
`SIGNER-VERIFY-2026.089.md`** (included alongside this) and send back the
auto-save log. Two of the four mechanisms in this release can only be observed
in a signed build. Everything else has been verified off the sandbox.

## What is new in 2026.089

**A file in OneDrive or Dropbox can now be saved for as long as it is open.**
That is the whole release.

A user on the live Store build reported that the second save of a file in a
cloud-synced folder was refused — *Operation not permitted* — and every save
after it too, recovering only by picking the same file again through Save As.
Three months of their logs gave the answer. Of 631 sandboxed writes, 47 were
refused, and **every single refusal was inside `~/Library/CloudStorage`**; not
one of the 72 writes to an ordinary local folder was ever refused. A grant that
failed had always served exactly **one** write, a median of 109 seconds
earlier, and it never recovered on its own — 0 of 30 episodes.

Those folders are File Provider volumes. Qt's security-scoped file engine
resolves, starts and stops the scoped access around *every single write*, so
once the sync service has reconciled the item, the next save is the one that
gets `EPERM`. Four changes follow from that:

1. **Access is pinned.** Neight holds one read-only `QFile` open for as long as
   a document is open, which keeps the scoped access live so a save never has
   to re-resolve a bookmark. Every refusal in the field happened at an open, so
   this alone should remove them.
2. **Neight mints its own app-scoped bookmarks**, which makes a refusal
   recoverable *without a Save panel* and without anybody present. This is one
   of the two things only a signed build can show — the entitlement it needs,
   `com.apple.security.files.bookmarks.app-scope`, has shipped since 2026.082.
3. **A refused write is queued and retried**, not announced. There was a modal
   dialog here, and a Save panel that opened mid-sentence; both for a condition
   Neight can now usually repair by itself within seconds. The text goes to a
   copy in Neight's own folder first, the write is retried on a widening
   schedule, and the window title carries *(not saved yet)* until it lands.
   Auto-save keeps running. The only dialog left is at closing time.
4. **Settings › Writing Folders.** Grant Neight a folder once and every file
   inside it — including files that do not exist yet — can always be saved.
   It also **restores atomic saves** for those folders, which the per-file
   sandbox grant cannot do. Offered once on first launch, and declinable.

### One bug worth naming, because it hid the rest

The code that was supposed to recognise a withdrawn grant compared
`QFile.error()` against `QFileDevice::PermissionsError` — a value a denied open
never returns. Qt's `FileError` names the *operation*, not the reason: verified
against Qt 6, a file denied by `chmod` (EACCES) and one denied by the immutable
flag (EPERM, which is what a sandbox denial returns) both report `OpenError`.
So all 24 auto-save failures in those logs arrived as a plain `OSError` and
took the generic branch — which is why the dialog that exists to explain this
never appeared, and the recovery it offered was never reached. The 2026.088 fix
extended that same unreachable comparison to three more stages; its test passed
only because it mocked `QFile` into returning the value real Qt does not.
Refusals are now classified by errno, and the tests provoke real `EACCES` and
`EPERM` denials instead of asserting against a mock.

### Toolchain, for completeness

Qt 6.11.1 → **6.11.3**, Python floor 3.9 → 3.11 (built on 3.14), and
dependencies now resolve from a committed lock file rather than hand-written
pins. **Qt 6.12 was tried and rejected**: PySide6 6.12's binding libraries are
built with a macOS floor of 26.0, so taking it would have dropped every macOS
below 26 — the tests passed and the bundle built cleanly, which is exactly what
made it worth catching. The floor below is unchanged at 15.0.

## What is live right now, and what this submission carries

By this repository's own records the live build is **2026.086**, signed and
submitted by you on 2026-08-24. **2026.087 and 2026.088 were built but never
submitted** — please correct us if your App Store Connect history says
otherwise, because it decides what a Store user is actually jumping from.

So this one submission carries three releases' worth of change. Beyond the
saving work above, a Store user moving from 2026.086 also gets, from 2026.087:

- **Export to PDF, then clicking Open in the confirmation dialog**, which macOS
  refused for a file Neight had just written. `QDesktopServices.openUrl` asks
  LaunchServices, which checks the calling process's own access while Qt holds
  the grant dormant as a bookmark; the file is now opened through `QFile` first,
  which wakes the grant.
- **A file that opened could then fail to save**, because the open path used the
  panel's exact path string but stored the normalised form, which every later
  save used — so Qt's bookmark lookup missed. The grant's own spelling is kept
  now.
- **Two Neight windows on one file destroyed each other's work.** Every window
  is a separate process and both auto-saved to the same path with nothing
  coordinating them. A document is now owned by one window; the second still
  opens and edits it, says so in its title, and keeps its typing in a recovery
  copy instead of overwriting. Not macOS-specific.

2026.088's contribution was an attempt at the save bug that did not work, for
the reason given below; 2026.089 supersedes it entirely.

The version-numbering question from last time still stands: the bundle stamps
`CFBundleShortVersionString` with Neight's own `YYYY.NNN`, and if App Store
Connect maps that to something else, knowing the mapping would let a bug report
naming a Store version be traced back to a build.

---

## What you are signing

| | |
|---|---|
| **Version** | 2026.089 |
| **Bundle identifier** | `com.murasu.neight` |
| **Architecture** | Apple Silicon (arm64) only — deliberately no Intel or universal slice |
| **Minimum macOS** | 15.0 (Sequoia) |
| **Artifact** | `Neight-mac-arm64-unsigned.app.zip` |
| **SHA-256** | `04f12c5415a7e088536628f2d30bce2cf89f03e1d89d54fd91621c9fc14c0f85` |

> The SHA-256 above is from the actual 2026.089 artifact, taken at build time.
> Any hash carried over from an earlier build is wrong by definition —
> `buildme_mac_app.sh` produces a new artifact every run.

Verify before you start:

```bash
shasum -a 256 Neight-mac-arm64-unsigned.app.zip
ditto -x -k Neight-mac-arm64-unsigned.app.zip .
```

The bundle carries an **ad-hoc** signature and **no entitlements**. That is
correct for the direct download it also serves as. Your signing replaces that
signature entirely.

---

## Entitlements: the same file, and one key now carries more weight

**Sign with `Neight.entitlements`, included alongside this document** — the
same file and the same four keys as 2026.084 and 2026.087:

| Key | Why |
|---|---|
| `com.apple.security.app-sandbox` | Required for the Store. |
| `com.apple.security.files.user-selected.read-write` | Read and write the files the user picks in the Open and Save panels. |
| `com.apple.security.files.bookmarks.app-scope` | Qt's file engine mints and redeems security-scoped bookmarks with this — **and as of this build, so does Neight itself.** It is what lets a withdrawn grant be restored without a panel, and what makes a granted folder last across relaunches. |
| `com.apple.security.files.bookmarks.document-scope` | Bookmarks tied to a document rather than to the app. |

Nothing is added and nothing is removed. The app-scope key simply has a second
user now: the folder grants and the per-file revival both go through
`CFURLCreateBookmarkData` with `kCFURLBookmarkCreationWithSecurityScope`.

Still deliberately absent, unchanged: any
`com.apple.security.temporary-exception.files.*`. Please do not add one to get
a build through. If a write is still refused, the retry queue and the log are
designed to tell us why, which is more useful than an exception.

Your identity choice is yours: the 2026.084 run showed a Developer ID signature
engages the sandbox and Powerbox correctly, and the Store submission uses your
usual `3rd Party Mac Developer Application` / Apple Distribution identity as
before.

---

## Rules for handling the bundle

Unchanged:

- **Do not edit anything inside the bundle**, `Info.plist` included. The bundle
  declares 15.0; it should still say 15.0 when submitted.
- **Do not use `--deep`.** Sign nested code inside-out, as you did.
- **`--options runtime` is not needed** for a Store build, per your own note.
- **Do not re-zip with `zip`.** Use `ditto -c -k --sequesterRsrc --keepParent`.

## Verifying before you submit

```bash
# 1. The entitlements actually made it in -- the check that matters most.
codesign -d --entitlements :- Neight.app

# 2. The signature is valid and covers nested code.
codesign --verify --strict --verbose=2 Neight.app

# 3. Identity and architecture.
codesign -dvv Neight.app 2>&1 | grep -E 'Authority|TeamIdentifier|Format'

# 4. The floor was not overwritten.
/usr/libexec/PlistBuddy -c 'Print :LSMinimumSystemVersion' Neight.app/Contents/Info.plist
```

Expected: all four entitlement keys; `Format` reads
`app bundle with Mach-O thin (arm64)`; step 4 prints `15.0`.

---

## Please test before uploading

The full pass is in **`SIGNER-VERIFY-2026.089.md`**, which explains what each
step is for and how to read the log. A local signed build is enough — Developer
ID or Apple Development, exactly your 2026.084 procedure. In short:

1. Launch Neight **by double-clicking it in Finder**, not from Terminal. The
   two launch paths behaved differently in the bug you found originally.
2. **File › Open** a `.txt` from Documents, edit, **Save**. Must work exactly as
   it does in the live Store build.
3. **Accept the Writing Folders offer** when it appears on first launch and
   point it at your OneDrive or Dropbox folder. Settings › Writing Folders
   should then list it with a **✓**. A **⚠** with a reason is the single most
   useful thing you could report back.
4. **The release's own test:** save a file into that cloud folder, then keep
   typing and keep saving — by hand and through auto-save — **over five
   minutes or more**. That is the window in which the old build failed on the
   second write. Every save should go through, with no dialog and no panel.
5. **Export to PDF**, and click **Open** in the confirmation dialog. Must open
   in Preview. Regression check from 2026.086.
6. Quit, relaunch from Finder with **Continue where you left off** on. The file
   must come back and **saving it again must still work** — and the granted
   folder must still show ✓.
7. **File › New Window**, open the same file in it. The second window must say
   so in its title and must not auto-save; a manual save from it is still
   allowed. Regression check from 2026.087.

Then send back two things: **Help › Debug Info**'s **SAVING** section, and the
auto-save log from

```
~/Library/Containers/com.murasu.neight/Data/Library/Application Support/Neight/neight_autosave_<date>.log
```

Every write appends one line naming the route it took — `folder-grant` (atomic,
best case), `qfile` (Qt's grant resolved, as in every previous build),
`qfile-revived` (**the new mechanism working**: refused, then restored with no
panel), `python-fallback`, or `denied (...)` — along with
`writes-since-grant=`, the field that found the bug. High numbers there mean
grants are surviving, which is the whole point of the release.

If anything fails, run once with `NEIGHT_SANDBOX_DIAG=1` and send
`sandbox-diagnostics.log` from the same folder.

---

## Context you may want

- **Nothing outside saving changed.** No new UI beyond the Writing Folders
  entry in Settings, no new permissions, no new network behaviour.
- **The app makes no network calls on its own.** It never checks for updates or
  contacts a server unless the user clicks something. Worth knowing if App
  Review asks.
- **Verified off the sandbox before this reached you:** 1,112 regression
  checks on Python 3.14 with Qt 6.11.3, including a replay of the field failure
  pattern end to end — a grant that dies after one write, every time — which
  now recovers with zero dialogs and zero panels. Real `EACCES` and `EPERM`
  denials are provoked rather than mocked. What cannot be tested there is
  whether macOS vends Neight an app-scoped bookmark at all, which is step 3
  above.
- **Not yet exercised on Windows.** The retry and rename changes affect both
  platforms; a Windows build of this commit is being made in parallel.
  Irrelevant to your signing, noted for completeness.
- **Neight is a Tamil and English text editor**, PySide6 (Qt 6) on Python 3.14,
  single-window, document-based. It declares plain-text and Markdown document
  types so it appears in Finder's **Open With**.
- **Version numbering.** `YYYY.NNN` — `2026.089` is the 89th build of 2026,
  not a semantic version.
- **Full reference:** `packaging/MAC-APP-STORE-SIGNING.md` in the repository,
  which this document condenses. The live listing is at
  <https://apps.apple.com/app/neight/id6800348235?mt=12>.

Questions are welcome and cheaper than a rejected submission. Thank you — the
log from your 2026-08-23 run is what made this diagnosable at all, and the same
kind of log is all that is needed again.
