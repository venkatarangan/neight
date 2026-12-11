# 2026-12-11 — Saving rewritten around one owner, and the toolchain moved to uv

**State at close:** built as `2026.089` on `fix/durable-saves`, **not pushed**
and **not published** — `dist-latest` still holds whatever it held before, and
the branch has no upstream yet. A signer bundle was assembled for the Mac App
Store submission. Full suite green: **1,112 checks** on Python 3.14.10 with Qt
6.11.3. Windows has not been built from this commit.

Date: 2026-12-11
Context: supersedes
[`2026-09-06-sandbox-save-permission-misclassification.md`](2026-09-06-sandbox-save-permission-misclassification.md),
which closed one item with a real bug but explicitly did not claim a root
cause. **The root cause is now identified**, and the 2026.088 fix that note
describes is superseded — it extended a comparison that could never be true.

---

## What the user reported, and what the logs settled

Saves into OneDrive and Dropbox failed at random: auto-save failed, a manual
save failed, **Save As to the same filename worked**. Regular on macOS,
occasional on Windows. The user's own suspicion — cloud folders — was right but
had been discounted because it was not *always* a cloud folder.

The user supplied three months of auto-save logs, and they were decisive. Of
631 sandboxed writes, 47 were refused:

| Measurement | Value |
|---|---|
| Refusals inside `~/Library/CloudStorage` | **47 of 47** |
| Refusals in ordinary local folders | **0 of 72 writes** |
| Writes a dying grant had served | **exactly 1**, in all 30 episodes |
| Median life of a grant that then failed | 109 seconds |
| Episodes that recovered on their own | **0 of 30** |
| First-write-to-a-file failure rate | 59%, vs 19% for later writes |

Those folders are File Provider volumes. Qt's security-scoped file engine
resolves, starts and stops the scoped access around *every single write*, so
the first save after the sync service reconciles an item is the one that gets
`EPERM`.

**The 0-of-30 figure reversed the plan.** The first design was a timer that
retried the same write; the logs say a dead grant never comes back, so retrying
the same grant could not have worked. An earlier version of my own analysis
script reported "215 self-heals" because it carried `seen_denied` across grant
resets — splitting properly by epoch gave 0. Worth knowing that the wrong
number argued for the wrong design.

Two predictions I made and the evidence disproved, both recorded so nobody
re-derives them:

- *The sync engine replaces the file, so the grant points at a dead inode.* It
  does not — inode `14084307` was stable across a write and a sync. Only the
  access check fails, which is what makes an access **pin** work.
- *`PySide6==6.11.1` is unavailable on PyPI.* It is there with 5 files. My
  check had run under the system Python 3.9, whose pip silently filters by
  `python_requires`.

## The bug that hid all of it

`_sandbox_write_text` decided "macOS withdrew this permission" by comparing
`QFile.error()` with `QFileDevice::PermissionsError`. **A denied open never
returns that value.** Qt's `FileError` names the *operation*, not the reason:
verified against Qt 6 with real denials, a file denied by `chmod 400` (EACCES)
and one denied by `chflags uchg` (EPERM, which is what the sandbox returns)
both report `OpenError (5)`.

So all 24 auto-save failures in the logs arrived as a plain `OSError`, took the
generic branch, and the recovery written for exactly this case never ran. The
2026.088 fix extended the same unreachable comparison to three more stages; its
test passed **because it mocked `QFile` into returning the value real Qt does
not**. That is the whole reason this survived a year of looking at it.

Classification is now by errno (`_is_denied`, `_is_transient`), and
`tests/test_sandbox_qt_io.py` provokes real `EACCES` and `EPERM` instead of
asserting against a mock.

## What was built

A full rewrite, chosen over patching, because three code paths each had their
own idea of what to do when a write did not land. Now `DocumentSaver` owns
every write to the document and nothing else writes it.

- **Access pinning** — one read-only `QFile` held open for as long as the
  document is open, so a save never re-resolves a bookmark. Every field refusal
  happened at an open.
- **Neight's own app-scoped bookmarks** via CoreFoundation/ctypes
  (`_macos_bookmark_create` / `_resolve`), which make a refusal recoverable
  with no Save panel and nobody present. Needs
  `files.bookmarks.app-scope`, which has shipped since 2026.082.
- **Folder grants** (`Settings › Writing Folders`, `_SandboxGrants`) — granted
  once, verified by a real write probe, and they **restore atomic saves** in
  the Store build, which a per-file grant cannot do.
- **A queue, not a dialog** — copy the text where nothing can refuse it, retry
  at 5s/15s/45s/2m/5m, show `(not saved yet)` in the title. Auto-save keeps
  running. One dialog at close, after one more attempt fails.
- **Retries around the Windows rename** — `os.replace` had no retry, and
  OneDrive, Defender or the indexer holding the target for a millisecond was
  reported as a failed save.

End-to-end replay of the field pattern — a grant that dies after exactly one
write, every time — recovers with **zero dialogs and zero panels**.

### The review earned its keep

A code review found nine issues, **three of them silent data loss**, all
through the modified flag: `_write_to_path` cleared it for a write that had not
landed; `_on_save_landed` cleared it after an async autosave, discarding
anything typed mid-write; `_autosave` cleared it before a `save_background()`
that then declined. Also a missing `_writing` guard allowing interleaved
truncate-writes, worker-thread reads of `self.target`, and leaked scoped
access. All fixed with regression guards in `tests/test_durable_saves.py` (72
checks). I disagreed with the review on one point — its framing of `_is_denied`
— and the reasoning is in the code rather than in this note.

## The toolchain, same release

The user asked for everything current and for pip to go. Done: `pyproject.toml`
plus a committed `uv.lock` replace all four `requirements*.txt`, CI runs on
`astral-sh/setup-uv`, pre-commit is at v6.0.0, and publishing is now **opt-in**
on both build scripts (`--publish`) instead of being the unconditional last
step of every build.

Three things found while doing it, each of which was a real defect:

1. **Qt 6.12 would have dropped every macOS below 26.** PySide6's bindings
   carry the macOS floor of the SDK they were built with, and 6.12.0 moved it
   from 15.0 to **26.0** — read out of the published wheels (6.11.1/.2/.3 are
   all 15.0). The wheel *tag* says `macosx_14_0`, so nothing in pip or uv
   reports this; only `LC_BUILD_VERSION` does. The suite passed on 6.12.1 and
   the bundle built cleanly, which is exactly the hazard. **Qt is held at
   6.11.3**, and the user agreed to take 26.0 deliberately as its own release
   rather than attached to a save fix — 2026.089's whole point is reaching
   users with a cloud-folder save failure, including those who have not
   upgraded macOS.
2. **`buildme_mac_app.sh` only warned** when the bundle's real floor exceeded
   the declared one: it raised the plist and carried on signing, zipping and
   (previously) publishing. It now **refuses**, names the binaries responsible,
   and leaves the bundle unsigned; `--allow-floor-raise` is the opt-in. This is
   the check that caught 6.12, and it nearly did not.
3. **uv includes the `dev` group by default** (`default-groups = ["dev"]`), so
   `uv sync --group build` installed pre-commit, ruff, virtualenv and nodeenv
   next to PyInstaller — 25 packages where the build needs 14, which is exactly
   the condition that shipped a 68.2 MB `Neight.exe`. `default-groups = []` now
   makes each group mean what `DEVELOPER.md` says it means.

Also: `.gitignore`'s `*.lock` (there for `QLockFile`) was silently swallowing
`uv.lock`, so CI would have resolved `--locked` against a file that was never
committed. Narrowed to `settings.json.lock` and `doc-*.lock`.
`increment_version.py` now carries the version into `pyproject.toml` too.

## Still open

- **Nothing is pushed.** `fix/durable-saves` has no upstream. The user needs it
  on GitHub before they can pull on Windows.
- **Windows is unbuilt from this commit**, and that machine now needs **uv
  installed** (`winget install astral-sh.uv`) for `buildme.bat`.
  `build_msix.ps1` still refuses a dirty tree, so commit the bump first.
- **The signed build has never been run.** Two mechanisms — whether macOS vends
  Neight an app-scoped bookmark at all, and whether the access pin alone is
  enough — can only be observed in a signed build. That is what
  `packaging/SIGNER-VERIFY-2026.089.md` asks for, and the `route=` /
  `writes-since-grant=` fields in the auto-save log are how to read the answer.
- **Qt 6.12 / macOS 26** as its own release, with App Store Connect's own
  installed-base breakdown as the input to that decision rather than a guess.
- **Which build is actually live on the Store.** This repository says 2026.086;
  2026.087 and 2026.088 were built but, by these notes, never submitted. The
  handover asks the signer to confirm, because it decides what a Store user is
  upgrading from.
