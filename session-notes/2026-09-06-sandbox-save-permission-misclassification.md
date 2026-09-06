# 2026-09-06 — A withdrawn sandbox grant that reported the wrong error

**State at close:** built as `2026.088` and published to `dist-latest` (the
direct-download channel) via `buildme_mac_app.sh`; committed to `main` and
pushed to GitHub. **Not** submitted to the Mac App Store — that publish is
deliberately deferred until after further feature work, per the user.
`tests/test_sandbox_qt_io.py` covers both changes below (51 checks, was 43)
and each new check was confirmed to fail with its corresponding fix reverted.

Date: 2026-09-06
Context: extends [`2026-08-24-store-open-and-save-permission.md`](2026-08-24-store-open-and-save-permission.md).
Nothing there is superseded — this closes one item on its "Still open" list
with a confirmed code-level bug, not a root-cause fix for the whole list.

---

## What the user reported

A file left open for about an hour with no interaction, machine goes to sleep
and wakes, user types and presses **Save** — fails. Auto-save then fails the
same way on later ticks. The dialog text was the generic one:

    The write failed with:
    Operation not permitted: ...

**File › Save As**, choosing the *same* filename, then succeeds immediately.

That last detail is the tell: re-picking the file through the panel is exactly
what mints a fresh Powerbox grant, which is only necessary if the existing
grant was the problem. So this is the same family of bug as 2026-08-24's
"Still open" list — a sandbox grant becoming unusable mid-session — and sleep
before or during a wake is a plausible trigger, though nothing here proves it
is *the* trigger. **The root cause of grants going bad is still not
identified**, and this session does not claim otherwise.

## What was actually found: a misclassification bug, not the root cause

`_report_save_failure` and `_on_autosave_failure` already know how to handle
exactly this situation — when the exception is a `PermissionError` and the
build is sandboxed, they show *"macOS has withdrawn Neight's permission to
write this file... Choosing it again through Save As restores access"* with a
one-click **Save As…** button, instead of the generic error text. That message
exists specifically for this failure. It was not the message the user saw.

`_sandbox_write_text` (`neight.py`, the sandboxed write helper introduced
2026-08-23) only classified a denial correctly when it happened at
`QFile.open()`:

```python
if not qfile.open(mode):
    denied = qfile.error() == QFile.FileError.PermissionsError
    ...
    if denied:
        raise PermissionError(...)
    raise OSError(...)
```

But once `open()` succeeds, the write/flush/close branches raised plain
`OSError` unconditionally, never re-checking `qfile.error()`:

```python
written = qfile.write(payload[offset:])
if written <= 0:
    raise OSError(f"{error}: {path}")   # always OSError, even if Qt's error
                                          # code is PermissionsError
```

A withdrawn grant does not have to fail at `open()` — nothing about the
sandbox's contract says it must. If it surfaces at `write()`, `flush()`, or
`close()` instead, the exact same underlying cause (a denial) was being
reported as a generic `OSError`, which routes to the generic dialog text with
no Save As offer — matching the user's report exactly, both the wording and
the fact that Save As fixed it once they thought to try it.

## The fix

Give the write/flush/close branches the same check the open branch already
had: if `qfile.error() == QFile.FileError.PermissionsError` at the point of
failure, raise `PermissionError` instead of `OSError`. Three sites in
`_sandbox_write_text`, no other files touched, no new recovery machinery — the
recovery path already existed and already works once it is told the truth
about what kind of failure this was.

## Second change: recover without a dialog, on manual save

Once the classification fix meant `_report_save_failure` reliably sees a
`PermissionError` for this case, the user asked a fair follow-up: can Neight
just silently reacquire the grant itself? No — macOS's App Sandbox has no API
for that, deliberately. The system Save panel is the only door back, and only
a person clicking through it counts as consent; an app silently regaining
access it lost would defeat the sandbox's entire purpose. That much doesn't
change with any amount of code here.

What *is* achievable: a manual save means the user is already at the
keyboard, looking at this window, having just pressed Save themselves. There
is nothing an interposed "click Save As to continue" dialog adds for them
that a status-bar message does not — so `_report_save_failure` now skips the
dialog for the sandboxed-and-recoverable case and calls `save_file_as()`
directly, which opens the system Save panel pre-filled with the file's own
path (already `save_file_as`'s default when called with no argument, since
`current_path` is unchanged). One click (Save/Replace) instead of two.

Auto-save keeps its dialog in `_on_autosave_failure` — that failure lands with
no warning while the user may be typing elsewhere, so jumping straight to a
modal system panel would risk stealing focus and swallowing keystrokes into
it. The asymmetry is deliberate, not an oversight.

**A return-value bug this surfaced.** `_write_to_path`'s exception handler
called `_report_save_failure(...)` and then unconditionally `return False` —
so even when the dialog's Save As button (old behaviour) or the new inline
call recovered the save, `save_file()` still reported failure. This matters
because `_maybe_save_changes()` (the unsaved-changes prompt used by close/New/
Open) treats a `False` return from `save_file()` as "the user cancelled" and
refuses to proceed — which would have blocked closing a window whose document
had, in fact, just been saved. This bug predates today: the button-click path
had the same defect, just less likely to be hit before recovery ran inline
inside the same call. Fixed by having `_report_save_failure` return whether it
recovered the document, and `_write_to_path` propagate that instead of a
hardcoded `False`.

## Verification

- `python3 -m py_compile neight.py` — clean after each change.
- Reverted the classification fix, ran `tests/test_sandbox_qt_io.py`: the
  three write/flush/close checks failed with exactly the expected message.
  Reverted the dialog-skip fix instead (classification fix restored): the
  manual-save-recovery check failed as expected (a real `QMessageBox.exec`
  call was recorded before recovery, and `save_file()` reported failure
  despite the file being written). Restored both: all 51 checks pass.
- **A testing trap worth recording**: driving this through `git stash` to
  revert only `neight.py` and re-run against the reverted file will hang
  indefinitely if the test then calls `window.close()` on a still-modified
  document — `_maybe_save_changes()`'s `QMessageBox.question(...)` blocks on a
  click that will never come under `QT_QPA_PLATFORM=offscreen`. The existing
  autosave-failure test already knew this (see its comment about clearing
  `setModified(False)` before `close()`); the new manual-save test relies on
  the same avoidance, which only holds when the save actually succeeds. Not a
  product bug — a note for whoever next reverts code under this test file.
- Ran the full suite in `tests/README.md` (`test_startup_settings`,
  `test_text_integrity`, `test_cursor_layout`, `test_input_gestures`,
  `test_selection_counts`, `test_unsaved_prompt`, `test_sandbox_qt_io`,
  `test_document_lock`) — all pass, no regressions.
- Read through the rest of the "macOS App Sandbox" section
  (`_sandbox_read_bytes`, `_sandbox_open_externally`, `_io_path`,
  `_atomic_write_text`, `_write_failure_copy`, `_recovery_write`, the autosave
  worker and watchdog, `_log_sandbox_save`) looking for the same shape of bug
  — a Qt/OS error being reported without checking whether it was actually a
  permission denial. No other instance found:
  - `_sandbox_read_bytes` has only one failure point (`open()`) and already
    classified it correctly.
  - `_atomic_write_text` (the non-sandboxed path, also used for recovery
    copies and failure copies) uses plain Python `open()`, which raises a real
    `PermissionError` from the OS directly — there is no Qt error code to
    translate, so no equivalent gap can exist there.
  - `_sandbox_open_externally` returns a bool, not an exception; nothing to
    misclassify.
  - The autosave worker thread emits the caught exception object itself
    through `Signal(Exception)` (`neight.py:3083`), so `isinstance(exc,
    PermissionError)` on the UI thread sees the real type, not a stringified
    version — confirmed by reading the signal declaration, not assumed.
- Not verified in a signed build (nothing local is sandboxed, same limitation
  as every prior sandbox note). The fix is a pure error-classification change
  with no I/O behaviour change on success, which is why the parity test above
  was judged sufficient rather than requiring another signer round trip — but
  a signer confirming the Save As dialog now appears for a genuinely withdrawn
  grant would be the strongest possible confirmation.

## Still open

2026-08-24's root-cause list is unchanged and still open — this note adds one
candidate to it:

- a second instance clobbering the shared `SecurityScopedBookmarks.plist`;
- the file replaced or moved on disk by another process;
- eviction from Qt's bookmark store;
- leaked `startAccessingSecurityScopedResource` calls from the auto-save
  worker thread (still unverified — no sandbox-side instrumentation of Qt's
  own internals exists to check this);
- **new: sleep/wake.** Neight has no sleep/wake handling of any kind — no
  `NSWorkspace` notification observer, nothing keyed on power state. Whether
  the OS revokes a Powerbox-derived sandbox extension across a long sleep, or
  whether this is coincidental with "long idle" rather than "sleep"
  specifically, is not established here.
- **new, and the strongest lead of this session: the file lives in a
  OneDrive-synced folder.** The user confirmed this is where they were saving.
  OneDrive for Mac manages its folder through a File Provider extension with
  Files On-Demand, which can dehydrate, rehydrate, or replace the on-disk file
  object during sync — including a catch-up sync right on wake, when its
  agent resumes after being suspended along with everything else. A
  bookmark keyed to the old file identity would stop resolving exactly the
  way this bug requires, with the visible path unchanged. Not verified
  against a real OneDrive folder in this session — no signed, sandboxed build
  is reachable from here at all, let alone one with OneDrive installed — but
  it is the only candidate on this list backed by the user's own environment
  rather than speculation about what "sandbox + sleep" could theoretically do.

What changed today does not require root-causing any of that to be worth
having: whichever of these turns out to be the actual cause, the user will now
see the dialog that tells them Save As fixes it, and can act immediately,
instead of a generic error that gives them no path forward until they
independently discover the same workaround the user in this report already
had to find by trial and error.
