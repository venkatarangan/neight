# Changelog

Notable changes to Neight. Newest first.

Platform tags mark where a fix applies: **[Windows]**, **[macOS]**, **[Both]**.
Anything untagged is cross-platform.

---

## 2026.091 — 2026-12-27

**[Both]** Built for macOS and handed over for signing on 2026-12-27; not in
either store yet.

**[Both]** Fixed a hang where Neight stopped responding, typically straight
after launch when it reopened the last file. With word wrap on, text that only
just overflowed the window needed a scrollbar when wrapped and none when not,
and the wrap refresh unwrapped for a moment each time. The scrollbar came and
went without end. Reported from the Mac App Store build 2026.089.

**[Both]** Neight no longer reopens a file that stopped it starting. Reopening
the last file turned one bad file into a hang at every launch, with no way in to
switch the setting off. If a launch never finishes, the next one starts empty
and says which file it left alone. The file itself is not touched.

**[Both]** Help › About now lists what is new in this version and the last.

A review for similar faults, and a security audit, found and fixed these:

- **[Both]** Saving could freeze the window for good if an autosave was stuck on
  an unresponsive network or cloud disk. The save now waits three seconds, then
  is queued with an emergency copy, like any other save that cannot land.
- **[Both]** A file filled with zeros, as a power cut can leave behind, froze
  Neight, and again at every launch if it was the last file. It is now refused.
- **[Both]** Damaged values in `settings.json` could stop Neight launching.
- **[Both]** Security: the Markdown preview and PDF export no longer load images
  from other machines. On Windows, `//server/share/x.png` made Windows sign in
  to that server, exposing the user's password hash.
- **[Both]** Security: the preview opens only web and email links. Other link
  types could start other programs. Links to headings now scroll; links to local
  files are no longer followed.
- **[macOS]** Saving a private file (mode 600) made it readable by everyone, and
  saving through a symlink replaced the link. Both are now kept. Mac App Store
  builds were affected only inside a granted writing folder.
- **[macOS]** Granting a writing folder that contained one already on the list
  kept the old, possibly broken, permission instead of the new one.

---

## 2026.090 — 2026-12-17

**[Windows]** A Windows-only release; the Mac stays on 2026.089.

**Live on the Microsoft Store** **[Windows]**. Installed from the Store on a
Windows 11 PC with Smart App Control on, it opens and reports 2026.090
(confirmed 2026-12-21).

**Direct download published 2026-12-21** **[Windows]**, now built on GitHub by
the *Windows build* workflow instead of on a developer's PC: Smart
App Control there blocks the unsigned Python the build runs on. It is started by
hand and replaces the download only after the built exe has opened its window.
The Mac direct download is unchanged at 2026.089.

### What went wrong

The Microsoft Store build of 2026.089 shipped as a **single exe**. Such an exe
carries about 115 DLL and `.pyd` files inside itself and unpacks them into a
temporary folder every time Neight starts. Microsoft signs the Store package,
but that signature covers only the files *inside* it, so the unpacked copies are
unsigned and unknown to Windows.

**Who was affected.** Anyone who installed or updated to 2026.089 from the Store
on a PC with **Smart App Control** turned on. Windows refused to load the
unpacked files and Neight would not open, showing *DLL load failed while
importing unicodedata: An Application Control policy has blocked this file* (or
*Part of this app has been blocked*). PCs with Smart App Control off ran it
normally, which is how it passed testing. The Mac and the Mac App Store build
are not involved.

### Fixed

- **The Store build now opens on PCs with Smart App Control on.** **[Windows]**
  It is a folder instead of a single exe: every file is inside the signed
  package and nothing is unpacked at run time. The build scripts now refuse to
  package anything else, and an automated check fails if that is ever undone. No
  action is needed on your side except updating from the Store.
- **The unsigned direct download still cannot run under Smart App Control.**
  **[Windows]** It is not Store-signed, so Windows blocks it outright, with no
  *Run anyway*. Use the Store version on such a PC.

### Faster, as a side effect

- **Should start faster.** **[Windows]** Nothing is unpacked, and no fresh files
  are scanned by antivirus, at launch any more; the old build did both every
  time. The package also drops Qt parts a text editor never loads (Qt Quick, a
  software OpenGL renderer, Qt PDF, the on-screen keyboard and 99 translation
  files): 49 MB of the previous 99.7 MB of files, so the download is smaller
  too. Neither gain has been timed on Windows yet.
- **Fewer libraries loaded at launch.** **[Both]** `ssl`, `urllib.request`,
  `webbrowser` and `subprocess` are imported only by the rare action that uses
  them (a web search, an image-link check, New Window), saving four DLL loads on
  Windows at every start.

---

## 2026.089 — 2026-12-11

**Live on the Mac App Store since 2026-12-13** **[macOS]**, listed there as
version 1.0.3 and requiring macOS 15 or later.

**Windows build published as the direct download on 2026-12-14** **[Windows]**.
Its Microsoft Store update (package `2026.89.0.0`) passed certification but does
not start on PCs with Smart App Control on; see 2026.090 above.

### Fixed

- **A file in OneDrive or Dropbox can be saved for as long as it is open.**
  **[macOS]** In the Store build, the second save of a file in a cloud-synced
  folder was refused with *Operation not permitted*, and every save after it
  too — recovering only by picking the same file again through Save As. Three
  months of one user's logs (631 sandboxed writes, 47 refused) say what was
  happening: every refusal was inside `~/Library/CloudStorage`, and none of the
  72 writes to ordinary local folders was ever refused; a grant that failed had
  always served exactly **one** write, a median of 109 seconds earlier; and it
  never recovered on its own — 0 of 30 episodes. Those folders are File
  Provider volumes, and Qt's security-scoped engine resolves, starts and stops
  the access around *every single write*, so the first save after a sync is the
  one that fails. Neight now holds one read-only handle open for as long as a
  document is open, which keeps the access live so a save never has to
  re-resolve anything, and it mints its own app-scoped bookmarks — which makes
  a refusal recoverable without a panel, and without anybody present.

- **A refused save was never recognised as a refusal.** **[Both]** The write
  path decided "macOS withdrew this permission" by comparing `QFile.error()`
  with `QFileDevice::PermissionsError` — a value a denied open never returns.
  Qt's `FileError` names the operation, not the reason: verified against Qt 6,
  a file denied by `chmod` (EACCES) and one denied by the immutable flag
  (EPERM, the errno a sandbox denial returns) both report `OpenError`. So all
  24 auto-save failures in those logs arrived as a plain `OSError` and took the
  generic branch, which is why the dialog that exists to explain this never
  appeared and the recovery it offered was never reached. The 2026.088 fix
  extended that same unreachable comparison to three more stages; its test
  passed only because it mocked `QFile` into returning the value real Qt does
  not. Refusals are now classified by errno, and the test provokes real
  `EACCES` and `EPERM` denials instead of asserting against a mock.

- **An occasional Windows save failure.** **[Windows]** The atomic write
  renamed its temp file over the target exactly once, with no retry. OneDrive
  uploading the file you just saved, Defender scanning it or the search indexer
  reading it holds the target for a fraction of a second, and `MoveFileEx`
  refuses outright while it does — so one unlucky millisecond was reported as a
  failed save. Both the temp-file creation and the rename now retry, widening
  from 50 ms over about a second and a half.

### Changed

- **A save that cannot go through is retried instead of announced.** **[Both]**
  Three code paths used to write your file, each with its own idea of what to
  do when a write did not land: a modal dialog that stopped auto-save, or a
  Save panel opened on your behalf mid-sentence. Both for a condition Neight
  can now usually repair by itself within seconds. There is one owner now, and
  one rule: your current text goes to a copy in Neight's own folder where
  nothing can refuse it, the write is retried on a widening schedule (5s, 15s,
  45s, 2m, then every 5m), and the state is shown in the status bar and as
  `(not saved yet)` in the window title — which, unlike a status message, is
  still there when you look back. Auto-save keeps running. When an attempt
  succeeds the file catches up and the copy is cleaned up. The only dialog left
  is at closing time, and only after one more attempt has failed. The one thing
  still worth interrupting for is a document whose text could not even be
  copied, because then the window holds the only version of it.

- **Emergency copies no longer accumulate.** **[Both]** One copy per episode,
  refreshed in place as you keep typing, rather than a new timestamped file on
  every failed attempt.

### Added

- **Settings › Writing Folders.** **[macOS]** Grant Neight a folder once and
  every file inside it — including files that do not exist yet — can always be
  saved, whatever the sync service does to them. It also restores atomic saves
  in the Store build for those folders, which the sandbox otherwise forbids.
  Offered once on the first launch of this version, and declinable: everything
  works without it, just with retries behind the scenes. The entitlements this
  needs have shipped since 2026.082.

- **Publishing a build is now something you ask for.** Until this release the
  last step of every build force-pushed the artifact it had just produced to
  the branch the website downloads from — so a build to check that a change
  compiled, a build for the signer, and a build meant for release were
  indistinguishable to everyone downloading Neight, and the unverified one went
  live the moment PyInstaller finished. Both scripts now need `--publish` to do
  that; without it the build stays in `dist/` and the public download is
  untouched. Each script says which of the two happened as its last line.

- **Help › Debug Info now explains the saves.** **[Both]** Whether a write is
  queued and where the text is kept, how many writes the current permission has
  served, which permission is carrying the file you have open, and the state of
  every granted folder. The auto-save log records the route each write took, so
  a report from a signed build can be read rather than guessed at.

### Toolchain

Nothing here changes how Neight behaves; it changes what a build is made of,
and all of it is verified by the same 1,112 regression checks — including the
798 caret-geometry assertions that a Qt minor release is most likely to break.

- **Qt 6.11.3**, up from 6.11.1, with Markdown 3.11.4, Pygments 2.21 and
  PyInstaller 6.22.3.
- **Qt 6.12 was tried and rejected, because it would have dropped every macOS
  below 26.** **[macOS]** PySide6's own binding libraries carry the macOS floor
  of the SDK they were built with, and 6.12.0 moved it from 15.0 to 26.0. The
  tests all passed on 6.12.1 and the bundle built cleanly — which is exactly
  why this is worth writing down: nothing failed, the app would simply have
  stopped launching for anyone not on the newest macOS, and the wheel's own
  platform tag (`macosx_14_0`) does not say so. Only `LC_BUILD_VERSION` does,
  which the build script reads from the finished bundle rather than trusting
  the spec's claim. 6.11.3 keeps the 15.0 floor.
- **Python 3.11 is now the floor**, up from 3.9, which the dependencies
  required and the code had already quietly started to assume. The ceiling is
  3.14, which is PySide6 6.11's.
- **A build whose macOS floor rose now fails instead of warning.** **[macOS]**
  The script has measured the real floor of the finished bundle since 2026.083,
  but it corrected the claim and carried on signing and zipping — so the one
  line that knew the app had just stopped running on older macOS arrived in the
  middle of several hundred lines of PyInstaller output. It now refuses, names
  the binaries responsible, and leaves the bundle unsigned so it cannot be
  handed over or published by accident; `--allow-floor-raise` says the new
  floor is intended. This is the check that caught Qt 6.12.
- **[uv](https://docs.astral.sh/uv/) replaces pip**, and the four
  `requirements*.txt` files are replaced by `pyproject.toml` plus a committed
  `uv.lock`. The hand-written pins they held covered four package names; the
  lock covers all 27, so what CI tests and what a release links against are
  now the same thing by construction rather than by diligence. The constraints
  in `pyproject.toml` allow patch releases of the tested Qt minor and nothing
  beyond it — a Qt minor upgrade stays a deliberate act, because it can change
  text layout, cursor geometry and Tamil shaping with no change to Neight at
  all. Building now needs uv on the machine, on both platforms.

## 2026.088 — 2026-09-06

### Fixed

- **A save denied by a withdrawn sandbox grant now reports itself correctly.**
  **[macOS]** The Store build's sandboxed write helper only recognised a
  permission denial when it happened at the initial file open; a denial
  surfacing later, during the write/flush/close that follows, was reported as
  a generic I/O error instead — so the dialog that exists specifically to
  explain this ("choose the file again to restore access") never appeared,
  and the failure looked unrecoverable when Save As on the same file would
  have fixed it immediately. All four stages now classify a withdrawn grant
  the same way.

- **A denied manual save now recovers itself in one click instead of two.**
  **[macOS]** No sandboxed app can silently reacquire a withdrawn file grant —
  only the system Save panel can restore it, and only a person clicking
  through it counts as consent. A manual save already means the user is at
  the keyboard, so the explanatory dialog is skipped for this case and the
  Save panel opens directly, pre-filled with the same file. Auto-save keeps
  its warning dialog, since that failure lands with no warning while the user
  may be typing elsewhere. Fixed alongside this: a save recovered this way
  was still being reported back as a failure, which would have made closing a
  window, or starting New, wrongly refuse to proceed on a document that had,
  in fact, just been saved.

## 2026.087 — 2026-08-24

### Fixed

- **Two Neight windows on one file no longer destroy each other's work.**
  **[Both]** Every window is its own *process* — **New Window** spawns one —
  and both ran auto-save against the same path with nothing coordinating them.
  Neither window ever noticed the file changing underneath it, so whichever
  auto-save landed last won and the other window's writing was gone, silently
  and with no error anywhere. A document is now owned by one instance, through
  the same `QLockFile` mechanism that already stops two windows losing each
  other's preferences. A second window still opens the file and stays fully
  editable, says so in its title, and keeps every auto-save tick in a recovery
  copy — but does not write the shared file in the background. A manual save
  there still goes through: the person is present, and was told when the file
  opened.

- **A denied save says what is likely wrong again.** **[Windows]** The new
  save-failure dialog treated every `PermissionError` as the macOS sandbox
  withdrawing a grant, and dropped the underlying error text. On Windows that
  same exception is what a read-only file, or one held open by another program,
  raises — so the message said less than the plain "Could not save file" it
  replaced. It now names both likely causes and carries the original error.

- **The auto-save log now says which window wrote each line.** **[Both]** There
  is one log per day for the whole app, appended by every instance, so two
  windows' lines interleaved with no way to tell them apart — precisely the
  situation the log is most needed to describe. Every line carries its process
  ID now, the way recovery filenames already did.

- **"Open" after exporting to PDF no longer fails in the Store build.**
  **[macOS]** The export succeeded, but clicking **Open** in the confirmation
  dialog produced a macOS alert — *The application "Neight" does not have
  permission to open …*. `QDesktopServices.openUrl` does not go through a file
  engine at all: it asks LaunchServices, which first checks whether *this*
  process may read the file. Inside the sandbox Qt holds the panel's grant
  dormant as a bookmark, so the process had no live access, and `openUrl`
  returned `True` regardless — Neight could not even tell it had failed. The
  file is now opened through `QFile` first, which wakes the grant and keeps it
  live for the check, with the handle deliberately held open across the call.
  A file with no grant at all is reported by Neight rather than by macOS. The
  `Path.resolve()` the URL was built from is gone too: it broke the very rule
  the rest of the sandbox code follows, since Qt keys its bookmark on the
  incoming path string.

- **A file that opened could then be impossible to save.** **[macOS]** The open
  path carefully passed Qt the exact string the panel returned — and then
  stored `current_path` in its `Path()`-normalised form, which every later save
  used. Wherever `Path()` altered the spelling at all (a redundant separator,
  a `./`, a `~`), the read found Qt's grant and no save ever did, and the same
  normalised value was persisted as the file to reopen on the next launch. The
  grant's own spelling is now kept alongside `current_path` and is what
  sandboxed writes and the reopen record use.

- **A failed auto-save is no longer a three-second status message.**
  **[Both]** It restored the dirty flag, flashed *"Auto-save failed"*
  for three seconds, and let the timer keep firing — so a sandbox permission
  withdrawal in the middle of a session was, in practice, silent, and the
  writing kept going into a file that was no longer being written. Now: a copy
  of the current text is written first, into the app data folder where no grant
  is needed and the write cannot be denied; auto-save stops rather than
  pretending; and a dialog names the file, the copy's location, and the fact
  that the changes are *not* saved. When the cause is a sandbox denial it
  offers **Save As…**, which is the only thing that mints a fresh grant — the
  save-side match for the message the open path has always shown. A manual
  save that is denied says the same thing instead of reporting the errno.

- **Sandboxed saves now record how they went.** **[macOS]** `NEIGHT_SANDBOX_DIAG`
  can never explain a user's report: it is opt-in by environment variable, and
  Store users launch through LaunchServices where no such variable exists. Each
  sandboxed write now appends one line to the always-on auto-save log, already
  reachable from **Help › Debug Info** — which door the write took (Qt's
  bookmark resolved, a process-wide grant covered it, or neither), on which
  thread, and how many writes the grant had already served. That is what tells
  an unresolvable bookmark apart from a wrong lookup key the next time this
  happens, without another signed diagnostic round trip.

  *Published on macOS only on 2026-08-24. The Windows build of the same
  version — `Neight.exe` on `dist-latest` — followed on 2026-08-25, built
  `--no-bump` from this same commit so both direct downloads carry identical
  code under one version number.*

---

## 2026.086 — 2026-08-24

### Fixed

- **The Mac App Store build can open and save files.** **[macOS]** Every
  Store-build file operation failed with "Operation not permitted", because
  the sandbox grant the Open/Save panel produces never reached Neight's code:
  Qt 6.11 registers its own security-scoped file engine inside a sandbox,
  which consumes the grant the moment the panel closes and stores it as a
  bookmark only Qt's file classes can redeem. Python's `open()` bypasses that
  engine, so both the reads and the 2026.082 bookmark machinery (which needed
  a live grant to mint from) were denied — proven by a signed diagnostic run
  of 2026.084 on 2026-08-23. User-file reads and writes now go through `QFile`
  when sandboxed, so the grant Qt already holds is the one used; Qt persists
  it across launches, which also keeps "continue where you left off" working.
  The ctypes bookmark layer is removed. Off the sandbox — Windows, and the
  direct macOS download — file I/O is byte-for-byte the code it was before,
  guarded by `tests/test_sandbox_qt_io.py`.

- **Saving, specifically, needed a second fix: `QSaveFile` cannot work inside
  the App Sandbox at all.** **[macOS]** With reads going through Qt the signer
  could open files but still not save one. `QSaveFile` writes to a temp file
  *beside* the target, through a `QTemporaryFileEngine` it constructs directly
  — bypassing `QAbstractFileEngine::create()`, so the security-scoped engine
  never sees it — and the panel grants the chosen *file*, not its *directory*,
  so creating that sibling is denied. `setDirectWriteFallback(true)` is Qt's
  documented answer and does reach the engine, but Qt guards it on
  `errno == EACCES` while sandbox denials return `EPERM`, so it never fires.
  Sandboxed writes now use `QFile` opened `WriteOnly|Truncate` on the final
  path — what `QSaveFile`'s own `openDirectly()` would have done. The
  consequence is honest and unavoidable: **the sandboxed save is not atomic**,
  because the sandbox forbids write-temp-then-rename. Everywhere else saving
  is unchanged and still fsyncs before an atomic rename.

- **Recovery copies and mode presets no longer disappear into the container.**
  **[macOS]** Both were written to `~/Documents/Neight`, which inside the
  sandbox is the *container's* Documents: the writes succeeded, but into a
  folder no user can find in Finder and that macOS deletes with the app — so
  the preset feature's promise to survive app deletion was false in the Store
  build. Sandboxed, both now live in Application Support, where app-private
  state belongs, and every dialog that names the folder shows the resolved
  path instead of a hardcoded one. Off the sandbox nothing moves.

- **PDF export reports failure instead of claiming success.** **[macOS]**
  `QPrinter` writes through `QFile`, so the sandbox grant does apply — but
  neither `setOutputFileName()` nor `print_()` tells the caller when the open
  failed, so a denied export still showed its success dialog over a file that
  was never written. Both exporters now verify the file exists and is
  non-empty first.

- **"View Recovery Folder" works in the Store build.** **[macOS]** It shelled
  out to `/usr/bin/open`, which a sandboxed process may not exec. It now goes
  through NSWorkspace via `QDesktopServices`, and falls back to showing the
  path when that is refused.

- **"Open .md files with Neight" no longer offers what it cannot do.**
  **[macOS]** Setting the Launch Services default handler is forbidden inside
  the sandbox, so the button always failed. In the Store build it is now
  disabled, with a note pointing at Finder's Get Info → Open with → Change All
  — the same honesty the Windows side already shows for its `UserChoice`
  limitation. Reading the current handler is still permitted, so the dialog
  keeps reporting the state it cannot change.

- **The Open and Save panels start somewhere the user recognises.**
  **[macOS]** They were seeded from `Path.home()`, which sandboxed is the
  container root — so the Save panel opened in
  `~/Library/Containers/…/Data` and a file saved there effectively vanished.
  Sandboxed, they now start in the user's real Documents (found via the passwd
  database, which the sandbox does not redirect), and a container path is
  never persisted as the remembered directory. Windows, Linux and the direct
  macOS download keep the `Path.home()` start they have always had.

- **Sandbox detection no longer depends on how the app was launched.**
  **[macOS]** It keyed off `APP_SANDBOX_CONTAINER_ID`, which the OS sets for a
  Terminal launch but not under LaunchServices — a double click, which is how
  every Store user launches. It now asks the OS directly via
  `sandbox_check()`, with the environment variable as fallback.

---

## 2026.083 — 2026-08-22

Rebuilds the macOS download so it runs on macOS 15 and later, instead of
demanding macOS 26.

### Fixed

- **The macOS download runs on macOS 15 Sequoia and later again.** **[macOS]**
  The 2026.082 build would install only on macOS 26, and said so honestly —
  which still left almost everyone unable to run it. Nothing in Neight or Qt
  needed macOS 26: the floor came from the interpreter that built it. Homebrew
  compiles Python for whatever macOS is running it, and 57 of the binaries in
  the bundle were CPython's own. Rebuilt with a python.org interpreter, whose
  builds target macOS 10.15, the floor drops to **15.0** — the limit PySide6
  6.11's bindings set, and as low as this app can currently go — with no source
  change at all. The bundle now declares 15.0 and genuinely needs 15.0.

  This also makes the file-open fix shipped in 2026.082 reachable: it corrected
  a real bug, in a build most people could not install.

### Changed

- **`pillow` and `python-pptx` are out of the development requirements.**
  Neight imports neither, but PyInstaller's hooks bundle whatever they can
  import, and these two once added 18 MB to a shipped `Neight.exe` that was the
  public download for three weeks. `python-pptx` is gone outright — the script
  it was for is not in this repository. `pillow` moved to a new
  `requirements-design.txt`, installed only when regenerating icons, so an
  ordinary development environment can no longer produce a bloated build by
  accident.

- **The documented macOS requirement is now macOS 15 Sequoia**, in the README
  and on the website. It previously said macOS 12 Monterey, which no build has
  been able to honour.

- **CI runs on Python 3.14**, matching the interpreter release builds use,
  rather than 3.12.

- **Neight is live on the Mac App Store.** **[macOS]** The listing is now the
  recommended way to install on macOS: signed, sandboxed, and updated
  automatically, with no Gatekeeper step. Note that the build currently on the
  Store predates this version — it still has the file-open failure fixed in
  2026.082 and the macOS version floor corrected in 2026.083. The unsigned
  download on `dist-latest` is ahead of it until an updated build is submitted.

- **GitHub Releases are gone.** Neight is distributed through the app stores —
  Microsoft Store now, Mac App Store pending approval — with unsigned developer
  builds on the `dist-latest` branch. The GitHub Releases were a third channel
  serving binaries nobody should install any more, so the five that existed were
  deleted. The version tags stay, and this changelog remains the version
  history. Direct-download links are unchanged, and the app never checked
  Releases for updates: it makes no update check at all.

---

## 2026.082 — 2026-08-22

Fixes the Mac App Store build's inability to open files, and stops Neight asking
whether to save a document nobody has touched.

### Fixed

- **File > Open works again in the Mac App Store build.** **[macOS]** Opening
  any file — Desktop, Downloads, Dropbox, OneDrive, anywhere — failed with
  *Operation not permitted*, on every install, since the sandboxed build
  shipped. The native Open panel was doing its job and the entitlements were
  right; the problem was that the access macOS grants when you pick a file was
  gone by the time Python read the bytes, a few milliseconds later. A `stat()`
  on the path still succeeded in that window, because the sandbox treats reading
  a file's metadata and reading its contents as separate permissions, which is
  why the failure looked so much like a bad path rather than a lost permission.

  Neight now mints a **security-scoped bookmark** the instant the panel returns,
  before anything else in the app runs, and redeems it around every read and
  write. A bookmark is a token that can be handed back to macOS later for the
  same access, so this fixes a second, quieter problem too: a file opened in one
  session is now still readable in the next, which is what **Reopen last file on
  launch** and autosave to a previously opened file both depend on. Files handed
  over by Finder's **Open With** are recorded the same way.

  Requires `com.apple.security.files.bookmarks.app-scope`, which is why
  `packaging/Neight.entitlements` now exists in the repository at all — until
  now the entitlements lived only on the machine that signs the Store build, so
  what Neight was actually allowed to do could not be read from the source.

- **No more "save changes?" on a document you never touched.** Launching Neight
  and going straight to File > Open asked whether to save the empty, untouched
  document it had just opened with. Applying your saved preferences at startup
  resizes the document margin and restyles blocks, and Qt counts each of those
  as a content change, so the window came up already flagged as modified. The
  prompt is also skipped for an untitled document you typed into and then
  cleared, where the only save on offer would write an empty file. Emptying a
  file that *has* a path is a real edit and still prompts.

### Changed

- **The macOS build no longer claims to run on systems it cannot.** **[macOS]**
  2026.081 declared a minimum of macOS 12 while containing binaries built for
  macOS 26 — so on anything older it would install and then fail to launch. The
  build script now measures every binary in the finished bundle and raises the
  declared minimum to the truth, and says loudly when it has to, because the
  usual cause is a Homebrew Python (compiled for whatever macOS is running it)
  standing in for a python.org one. PySide6 6.11's own bindings set the lowest
  reachable floor at macOS 15.

  The ad-hoc signature also drops `--deep`, which Apple deprecated and which
  signs nested code with the outer bundle's options — wrong for anything
  carrying entitlements.

---

## 2026.081 — 2026-08-20

Neight is now available from the Microsoft Store, and the macOS build is being
prepared for the Mac App Store — which is what forced the update checker's
removal. Also adds selection-aware counts to the status bar.

### Added

- **The status bar counts your selection.** Select any passage and the word,
  sentence and character counters switch to it, shown as `Words: 42 of 1240` —
  the selection and the document total side by side, so the two can never be
  confused at a glance. Reading time relabels itself **Read (sel):**, since a
  duration reads badly as a ratio. Your **View → Status Bar** preferences still
  decide what appears: a counter you have hidden stays hidden and is never
  computed, so in Writer Mode a selection shows only `Words: 42 of 1240`.

  The counters appear a moment after a selection settles, so dragging or a
  double-click you immediately abandon never makes them flicker — but they
  revert *instantly* when the selection is cleared, since numbers describing a
  selection that no longer exists would be worse than none. Selecting the whole
  document reuses the counts already on screen instead of recounting.

### Changed

- **Stable installs come from the stores; direct downloads are now the latest
  build.** **[Both]** The Microsoft Store is the stable Windows channel and the
  Mac App Store will be the stable macOS one once approved, so the direct
  download links on the website, `README.md` and `ADVANCED.md` now point at the
  `dist-latest` branch, which every build republishes. That means they run
  *ahead* of the store versions rather than tracking a release, and both are
  **unsigned**.
- **The macOS direct download is unsigned, and the instructions now say so.**
  **[macOS]** It previously pointed at the signed, notarized `v2026.077` build
  and promised "no right-click-open, no Gatekeeper prompt". The install steps
  now cover the one-time **right-click → Open** that an unsigned build needs.
  Signed builds are no longer offered as a direct download; the Mac App Store
  version will remove the extra step once it ships.
- **Help → Neight Releases on GitHub is now Help → Neight on GitHub**, opening
  the project page rather than the releases page.
- **The download-links CI check follows the links.** **[Both]**
  `release-assets-check.yml` verified GitHub Release assets, which no longer
  back any download button. It now HEADs the two `dist-latest` URLs instead, so
  the branch being renamed or a publish step silently failing is caught rather
  than surfacing as a user-facing 404.

### Performance

- **The status bar counters got noticeably cheaper on large documents.**
  Measured on a 730 KB mixed Tamil/English file with every counter enabled, a
  status refresh went from **126 ms to 64 ms**, and a refresh where the text
  had not changed from 126 ms to **effectively free** — the document is no
  longer recounted unless its revision or the visible counters actually moved.
  Repainting the counters (which happens whenever a selection appears or is
  cleared) went from **41 ms to 0 ms**.
- **Tokenising is about 1.5x faster.** **[Both]** The word splitter asked
  Unicode for a character's category once per character of the document; it now
  asks once per *distinct* character, which on real text is a few dozen lookups
  instead of hundreds of thousands. Output is unchanged — verified identical
  across 6,024 cases including Tamil combining marks, connectors and mixed
  scripts. The Word Index Overlay uses the same splitter and gets the same
  speedup.
- **Reading-time estimation is roughly 14x faster.** **[Both]** Deciding
  whether a word reads as Tamil or English walked every character of every
  word, on every refresh. That answer depends only on the word, and prose
  repeats words heavily, so it is now remembered: 88 ms to 6 ms across 250,000
  words. The figures are unchanged — verified identical over 8,025 cases
  spanning Tamil, English, mixed-script, digits, connectors and punctuation.

  What is remembered is capped at **4 MB**, since unlike the character cache
  above the vocabulary of a document has no natural ceiling. On reaching the
  cap it stops adding but keeps using what it has, which measured faster than
  emptying and refilling (103 ms vs 113 ms on a deliberately extreme document
  of 162,137 distinct words — both still ahead of the 119 ms it would cost
  with no cache at all). Because the answer depends only on the word, a full
  cache can only ever cost speed, never accuracy.
- **Fixed a memory regression in the new selection counts.** The count cache
  was holding the document's full token list — about 6.7 MB on that same
  730 KB file, for as long as the window stayed open. It now caches only
  finished values, and the reading-time estimate is computed once per count
  rather than re-derived on every repaint.

### Infrastructure

- **Neight is on the Microsoft Store.** **[Windows]** The Store is now the
  recommended Windows install: Microsoft re-signs every Store package, so the
  SmartScreen warning that the direct `.exe` triggers never appears. The
  `.exe` on GitHub Releases stays available as a second, non-Store channel for
  anyone who prefers it. The website's Windows call-to-action already pointed
  at the Store listing; `README.md` now leads with it too.
- **The macOS bundle identifier changed to `com.murasu.neight`.** **[macOS]**
  Was `com.venkatarangan.neight`. Changed in
  `packaging/Neight.macos.spec` so the app can be submitted through the
  well-wisher's Apple Developer account for the upcoming Mac App Store
  release — the same account that already contributes the Developer ID
  signature for the notarized direct-download build.
- **README and website now lead with the store install paths.** **[Both]**
  Direct downloads from GitHub Releases are relabelled as a separate channel
  rather than the default, and the SmartScreen instructions are scoped to the
  direct `.exe` only.
- **The Windows download is 26% smaller — 68.2 MB down to 50.4 MB.**
  **[Windows]** Not a code change: the `.exe` being served had been built in an
  ordinary development environment, and PyInstaller silently bundles whatever it
  finds there. `pillow` and `python-pptx` — both legitimate entries in
  `requirements-dev.txt`, neither imported by Neight — were being packaged into
  every copy, along with `lxml` and `xlsxwriter` behind them. Rebuilt from an
  environment holding only the runtime and build dependencies. `DEVELOPER.md`
  now gives the exact commands rather than only warning against it in prose,
  and `buildme.bat --no-bump` makes a catch-up rebuild like this one possible
  without pushing the version out of step with macOS.

- **File associations work again on Windows, and are now handled by the app
  package.** **[Windows]** Opening `.txt` or `.md` with Neight had quietly
  stopped working once Neight moved to the Microsoft Store. **Help → Debug
  Info** offered two checkboxes that registered Neight by writing to the
  Windows registry — a valid mechanism for an ordinary program, and the wrong
  one for a Store app. Those writes do not survive, and the command they record
  points at a folder whose name contains the version number, so it would break
  at the next Store update even if it did. What they left behind was an entry
  in the **Open With** menu pointing at nothing.

  The Store package now declares `.txt`, `.md` and `.markdown` itself, which is
  the mechanism Windows actually honours, so Neight appears under **Open With**
  with nothing to switch on. The checkboxes are gone, and Debug Info explains
  where the association comes from instead. Opening that dialog also clears out
  any dead entries the old registrations left, without touching a registration
  that still works.

  **This removes something for direct-download users:** the `.exe` can no
  longer be registered with Explorer at all, because the checkboxes were the
  only thing that did it. The Microsoft Store build is the one with Open With
  integration.

  Neight still never becomes your *default* app for a file type — no Windows
  program is permitted to do that, and that has not changed. Debug Info links
  to the Default Apps page, now landing on Neight's own entry on a Store
  install, and to Microsoft's instructions for setting it.

  *This entry describes the Windows build of 2026.081 only. The macOS build
  published under the same version predates it and is unaffected — none of this
  code runs on macOS, where Finder integration works through the app bundle and
  is unchanged.*

### Removed

- **The update checker is gone.** **[Both]** Mac App Store review rejected the
  build over the "Check for Updates" feature, and it had become redundant
  anyway — Store installs update themselves on both platforms. Removed
  entirely: the silent GitHub check five seconds after launch, the background
  threads, the **●** badge on the Help menu, the **Settings → Check for
  Updates on Launch** toggle, and the **Help → Check for Updates…** dialog.
  **Help → Neight Releases on GitHub** replaces them — a plain link that opens
  the releases page in your browser, for anyone running a direct download. The
  app makes no request itself.
- **Neight now makes no automatic network connections at all.** **[Both]** The
  launch update check was the only one. Every remaining network use happens
  because you clicked something: a Markdown link, a Google or Sorkuvai lookup,
  **Validate URL**, or the new releases link. `PRIVACY.md` has been rewritten
  to say so.

  The `update_check_on_launch` key is no longer read or written. Existing
  `settings.json` files and saved Writer/Techie presets may still contain it;
  it is ignored and harmless.

---

## 2026.078 — 2026-08-03

Windows-only release. No application code changed — this exists because the
`v2026.077` release below could not be extended to hold a Windows build.

### Infrastructure

- **The Windows executable had to ship as its own version.** **[Windows]**
  This repo has GitHub's immutable-releases setting enabled. `v2026.077`'s tag
  had drifted behind `HEAD` by the time the Windows build ran, and both moving
  the tag and uploading `Neight.exe` directly to the existing `v2026.077`
  release were rejected by GitHub once a release is published, its tag and
  asset list are frozen. `VERSION` was bumped to `2026.078` and released
  separately instead; it is now the **Latest** release. Immutability has since
  been turned off for future releases, but not retroactively — `v2026.077`
  stays macOS-only forever.
- **Website and README macOS links now pin to `v2026.077` explicitly.**
  **[Both]** With "Latest" now Windows-only, the `releases/latest/download/…`
  link (added below, in `2026.077`) stopped resolving to a macOS asset. The
  Windows link keeps using `releases/latest/download`; the macOS link is a
  manual pin that must be updated by hand whenever a newer signed macOS build
  ships in a different release tag. `release-assets-check.yml` was updated to
  match — Windows checked against Latest, macOS checked against the pinned tag.

---

## 2026.077 — 2026-08-03

Signed, notarized macOS release. No application code changed.

### Infrastructure

- **First signed and notarized macOS build published as a release.**
  **[macOS]** Developer ID signature and notarization contributed by Muthu
  Nedumaran; verified with `codesign`, `spctl`, and `xcrun stapler validate`
  before upload.
- **Fixed the broken macOS download link on the website and README.**
  **[Both]** Both had pointed at the `v2026.073` release asset, which no
  longer exists (404). Switched to `releases/latest/download/…`, matching the
  pattern the Windows link already used.
- **Added a CI check that the Latest release has both platform assets.**
  **[Both]** `release-assets-check.yml` runs daily, on demand, and
  best-effort on publish; it flags a Latest release missing either platform's
  asset instead of a user hitting a 404. (`v2026.078` above is the reason this
  check exists — the split it warns about happened almost immediately.)
- **Fixed `release_macos.sh`'s version extraction.** **[macOS]** A
  single-quoted regex nested inside an outer single-quoted bash string broke
  the version read, failing before any release could run. Replaced with a
  plain `sed` extraction.

---

## 2026.076 — 2026-07-29

Corrects the Windows release provenance and makes release builds reproducible.

### Fixed

- **The Documents folder was spelled two different ways.** **[Both]** Saved
  presets were written to `~/Documents/neight` while recovery copies used
  `~/Documents/Neight`. On macOS and Windows the filesystem is case-insensitive
  by default, so those were the same directory and the split was invisible — but
  on a case-sensitive filesystem they were two separate folders. Both now use
  `Neight`, from a single constant so they cannot drift apart again. Where the
  old lowercase folder really is separate, presets found in it are copied
  across once, never moved, and an existing preset is never overwritten.

### Infrastructure

- **The Windows executable is built from a clean, runtime-only environment.**
  **[Windows]** The `v2026.074` executable was built in a development
  environment and accidentally bundled unrelated packages including NumPy,
  OpenBLAS, process utilities, YAML and character-detection libraries. The
  `2026.076` executable contains only Neight's runtime dependencies and
  PyInstaller support files.
- **Release scripts now require a clean working tree and read `VERSION` from
  committed source.** **[Windows] [macOS]** This prevents a release tag from
  describing an uncommitted build while pointing at older source, which is what
  happened to `v2026.074`.
- **Release scripts explicitly create and push a verified tag before creating
  an immutable GitHub Release, and Windows now stops on every failed `gh`
  command.** The first correction attempted to reuse deleted `v2026.075`, but
  GitHub permanently reserves tag names used by immutable releases. The failed
  command was reported correctly after this fix. The Windows script also probes
  for an existing remote tag without treating an expected missing tag as a
  PowerShell error. The release advanced to `v2026.076`.
- **The version incrementer now preserves existing line endings and uses
  console-safe output on Windows.** It previously updated the version and then
  reported failure because the legacy Windows console could not print a Unicode
  checkmark; its normal text write also converted the source working copy to
  CRLF.

---

## 2026.073 — 2026-07-29

Build tooling only — no application code changed, so nothing here affects the
running app.

### Infrastructure

- **`buildme_mac_app.sh` and `buildme.bat` now publish the freshly built,
  unsigned artifact to a `dist-latest` branch on every successful build.** An
  external code-signing workflow fetches the unsigned build over a plain
  `raw.githubusercontent.com` URL, which only serves a file actually committed
  to *some* branch — `dist/` itself stays gitignored on `main`, on purpose
  (see 2026.070 below). Each publish amends the branch's one existing commit
  and force-pushes rather than adding a new one, so it never accumulates old
  binaries: always exactly one commit, always just the current Mac and Windows
  artifacts. Either script can run independently, on its own machine, without
  clobbering what the other already published. Best-effort — a publish
  failure is reported but does not fail the build. Full detail in
  [`DEVELOPER.md`](DEVELOPER.md#the-dist-latest-branch).

---

## 2026.072 — 2026-07-29

Refines the BOM-less UTF-16/32 detection added in 2026.070, and fixes a
platform gap in the test suite that was hiding a class of failure on Windows.

### Fixed

- **BOM-less UTF-16/32 detection tightened.** **[Both]** The heuristic added
  in 2026.070 — skip a decode that leaves NUL bytes between characters, prefer
  a wide encoding instead — could itself misclassify a genuine UTF-8 file that
  happens to contain a real NUL. A new check confirms the NULs actually fall
  in a consistent lane (every other byte for UTF-16, every fourth for UTF-32)
  before accepting that decode, so a UTF-8 file with a stray NUL is no longer
  at risk of being reinterpreted as wide text.

### Infrastructure

- **The text-integrity test suite now checks the platform's actual newline,
  not an assumed `\n`.** **[Windows]** The "opening and re-saving an
  already-correct file must not touch a byte" fixtures were built against a
  bare LF, which is not what "already correct" means on Windows — Neight
  normalises to CRLF there. The fixtures now build against
  `Notepad.NATIVE_NEWLINE`, so the suite exercises what it claims to on both
  platforms rather than only ever proving the Windows path with Unix newlines.

---

## 2026.071 — 2026-07-29

Trackpad zoom and click handling. Six defects, all in event bookkeeping rather
than layout. Full detail in
[`knownbugs/TRACKPAD-ZOOM-AND-CLICK-FIXES.md`](knownbugs/TRACKPAD-ZOOM-AND-CLICK-FIXES.md).

### Fixed

- **Triple-click-to-search was inverted.** **[Both]** The feature never fired on
  a real triple click, and *did* fire on ordinary clicks used to move the caret
  around a long document — selecting a word you had not selected and opening a
  browser. Qt delivers the second click of a double click as
  `MouseButtonDblClick`, not `MouseButtonPress`, so the old press-counting
  handler could only ever reach two. It also had no distance test, so with
  macOS's 500 ms double-click interval any three quick clicks, however far
  apart, were stitched together; typing in between did not reset it either.
  Now built on Qt's own model — the third click must fall within the drag slop
  of a genuine double click, and typing, scrolling or focus loss ends the
  sequence.
- **Clicking no longer disturbs Qt's selection state.** **[Both]** The old
  handler returned early without calling `super().mousePressEvent()`, so
  `QWidgetTextControl` never saw the press.
- **Reversing wheel-zoom direction was damped.** **[Both]** After zooming in,
  the first several notches of zoom-out only paid off banked travel — five
  notches down against three up. Both directions now cost the same.
- **Trackpads were zoomed on the mouse-wheel scale.** **[macOS]** The
  pixel-precise path only ran when `angleDelta` was exactly zero, which on macOS
  it never is. `pixelDelta` now takes precedence when present.
- **Zoom accumulation had no gesture boundary.** **[Both]** A partial step banked
  in one gesture ate the start of the next, possibly minutes later. A 250 ms
  quiet gap now ends a gesture.
- **Pinch-to-zoom was roughly three times too fast.** **[macOS]** An ordinary
  pinch moved the font 14 points and a fast one 18 — from a 12 pt document, the
  size limit in a single gesture. Now about five points, with a per-event cap so
  one outsized delta cannot jump several.
- **A dropped `EndNativeGesture` disabled Ctrl+wheel zoom for the session.**
  **[macOS]** A pinch idle for half a second is now treated as finished.

### Verified, not changed

Cursor hit testing was measured before anything was touched and is correct — no
layout code was changed. Every block painted in the viewport was located by its
own painted geometry and clicked at its centre: clean across 30 configurations
of wrap, line spacing and scroll offset, on both the offscreen plugin and real
Cocoa, with 0 of 248 ASCII caret positions mis-mapped. The only mismatches are
inside Tamil grapheme clusters, which is correct Unicode snapping.

### Added

- `tests/test_input_gestures.py` — 25 checks covering wheel and pinch
  accumulation and the triple-click rules. Nine fail on the pre-fix code.

### Infrastructure

- **`buildme_mac_app.sh`'s clean step now removes both PyInstaller outputs.**
  It previously removed `dist/Neight.app` but not `dist/Neight` — the COLLECT
  directory the spec also writes — and PyInstaller refuses to reuse a
  non-empty output directory, so every rebuild after the first failed outright
  with "the output directory is not empty."

---

## 2026.070 — 2026-07-27

The first run of the project on real Apple hardware, plus a large Windows-side
correctness pass. Detail in
[`knownbugs/MACOS-VALIDATION-RESULTS.md`](knownbugs/MACOS-VALIDATION-RESULTS.md).

### Fixed — text integrity

These two silently altered your files and are the most important entries here.

- **Every save destroyed no-break spaces.** **[Both]** `QTextDocument.toPlainText()`
  substitutes ASCII lookalikes for a few characters, so U+00A0 came back as an
  ordinary space. All three disk-write paths and three whole-document transforms
  read the document that way, so opening a file containing NBSP — common in
  anything pasted from a web page — and saving it replaced every one,
  permanently and with no indication.
- **BOM-less UTF-16 / UTF-32 files opened as garbage.** **[Both]** ASCII encoded
  as UTF-16 decodes perfectly well as UTF-8, leaving a NUL between every
  character, so the file opened looking like `H e l l o`.
- **A UTF-8 BOM no longer survives as a stray U+FEFF first character.** **[Both]**
- **UTF-32 is now tested before UTF-16**, which otherwise decoded it into
  garbage. **[Both]**
- Encoding, BOM and newline are detected on open and any conversion is announced
  in the status bar and shown in Debug Info. Neight normalises on save to UTF-8
  without BOM and the platform newline — previously silent. **[Both]**

### Fixed — settings

- **A second window came up with the default font instead of the assigned one.**
  **[Both]** Applying settings synchronised checkable menu actions without
  blocking their signals, so every launch transiently rewrote `settings.json`
  with Qt's default font. With one window a later save repaired it; with two
  processes, whichever read during that window lost the font. Measured before:
  one startup rewrote the font family and dropped the size from 14 to 9. After:
  startup writes nothing.
- **Settings no longer live inside the app bundle.** **[macOS]** They were
  written beside the executable, which on macOS is *inside* `Neight.app` — so
  every update destroyed them. They now live in
  `~/Library/Application Support/Neight/settings.json`, migrated once from the
  bundle or `~/.config/Neight`, copying and never deleting. Windows keeps its
  portable, next-to-the-executable behaviour.
- **Windows that no longer clobber each other.** **[Both]** A lock file around
  the read-modify-write plus key-level merging, so a window writes only what it
  changed and cannot revert another window's font or margins. Unknown keys are
  preserved.
- **Saved presets no longer reset settings they predate.** **[Both]** Seventeen
  preset-loadable keys now fall back to the current in-memory value rather than
  a hardcoded literal.
- Settings write failures are surfaced once and in Debug Info instead of the
  store being silently relocated. **[Both]**

### Fixed — saving

- One durable atomic-write helper for every path: unique temp, write, flush,
  fsync, `os.replace`. Manual save previously skipped flush and fsync, making it
  *less* durable than autosave, and shared a temp name with the autosave worker.
  **[Both]**
- **Save As is transactional** — document identity commits only after a
  successful write. **[Both]**
- A hung save worker can no longer overwrite newer content: save generations are
  checked immediately before the rename. **[Both]**

### Fixed — macOS specifics

- **The built app reported version `0.0.0`.** The macOS PyInstaller spec set
  neither `CFBundleShortVersionString` nor `CFBundleVersion`, so every release
  would have shipped claiming to be version zero — which also breaks update
  comparison. The spec now reads `VERSION` out of `neight.py` at build time.
- **The status bar rendered all text in a Tamil font.** Tamil Sangam MN was set
  as the sole family, so `Words: 0`, `Ln 1` and `Col 1` used its Latin glyphs
  instead of the system UI font. Now a fallback stack, so only Tamil runs pick up
  the Tamil face.
- **Slow trackpad zoom did nothing.** `int(delta / 120)` with a `pixelDelta`
  fallback gated on `delta == 0` meant a small non-zero `angleDelta` — normal
  smooth-trackpad output — produced no zoom *and* was still accepted, so
  Ctrl+trackpad neither zoomed nor scrolled.

### Fixed — Markdown and rendering

- **Code blocks were never highlighted.** **[Both]** `codehilite` had been
  requested all along but Pygments was never installed or bundled, so the
  extension was a silent no-op in both preview and exported PDFs. Pygments is now
  a pinned runtime dependency and its style definitions are injected into the
  generated CSS, following the light/dark branch so code is never rendered
  dark-on-dark.
- **Export Markdown to PDF flattened lists.** **[Both]** An ordered list
  immediately followed by a bulleted one was merged into a single `<ol>`. Fixed
  by adding `sane_lists`.
- Task list markers now render as check boxes in every list shape. **[Both]**

### Added

- **Split-view Markdown preview** (`Ctrl+Shift+M` / `⌘⇧M`) with an adjustable
  divider that is remembered, live 300 ms debounced rendering, and an on-demand
  mode above 200,000 characters so a large document cannot stall the UI. One
  renderer now serves both preview and PDF export, so the two cannot drift.
  **[Both]**
- **`.md` and `.markdown` file associations.** **[Both]** Windows registers them
  under their own ProgID so Explorer shows "Markdown Document"; because Windows
  has hash-protected the default-handler choice since Windows 8, the dialog says
  so plainly and links to the Default Apps page rather than pretending to
  succeed. macOS can set the handler via Launch Services, and Debug Info offers
  to switch it.
- **macOS pinch-to-zoom**, with wheel suppression so one gesture cannot zoom
  twice.
- A committed regression suite in `tests/`, run in CI on Windows and macOS.

### Infrastructure

- **CI had never been green.** On Windows the startup font guard was an inline
  heredoc, which PowerShell — the default shell on that runner — cannot parse, so
  that half of the matrix had failed before running a single check since the
  workflow was written. On macOS the guard wrote to a path that stopped being the
  settings store, so it passed while testing nothing. Both fixed; all four jobs
  pass.
- **Release binaries removed from Git.** `dist/` and `stable/` held 127 MB of
  committed binaries, 2.68 GB across history. Downloads now point at
  `releases/latest/download/`. Nothing was lost — every binary was already
  published to GitHub Releases.
- Dependencies pinned and upgraded: PySide6 / shiboken6 6.11.1, PyInstaller
  6.21.0, Pillow 12.3.0, plus a missing `python-pptx` pin. Both platforms are now
  on the same Qt version.

---

## Known limitations

Carried forward, with reasons, in
[`knownbugs/MACOS-VALIDATION-RESULTS.md`](knownbugs/MACOS-VALIDATION-RESULTS.md):

- **Pinch-zoom calibration** has never been checked against a real trackpad. The
  arithmetic is test-covered and the magnitude is sane; the feel is not verified.
- **Bottom-line snapping is approximate for mixed-script documents** — block
  heights differ between scripts, so a partial line can peek at the bottom. It is
  cosmetic and no positional disagreement was found.
- **Tamil text navigation in Qt** has a segmentation quirk for some consonant +
  pulli + consonant combinations. This is Qt-level, not specific to Neight.
- **Drag and drop from Finder** is not implemented. **[macOS]**
- **Tamil/English keyboard switching** and **`.md` associations** still need
  manual verification on real hardware. **[macOS]**
