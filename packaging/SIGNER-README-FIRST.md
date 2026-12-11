# Read this first

You have four files. This one, and:

| File | What it is |
|---|---|
| `Neight-mac-arm64-unsigned.app.zip` | The build. Unsigned, ad-hoc signature only, no entitlements. |
| `HANDOVER-MAC-APP-STORE.md` | What this release is, what you are signing, the entitlements and the rules. **Read this one.** |
| `SIGNER-VERIFY-2026.089.md` | A ten-minute pass to run on the signed build, and how to read the log it produces. |
| `Neight.entitlements` | Sign with exactly this. Four keys, unchanged from the last submission. |

Neight is a Tamil and English text editor. The repository is at
<https://github.com/venkatarangan/neight>; you do not need it — these files are
self-contained.

## The short version

1. `shasum -a 256 Neight-mac-arm64-unsigned.app.zip` and check it against the
   hash in `HANDOVER-MAC-APP-STORE.md`.
2. `ditto -x -k Neight-mac-arm64-unsigned.app.zip .` to unpack.
3. Sign nested code **inside-out**, then the bundle, with
   `--entitlements Neight.entitlements`. **No `--deep`.** `--options runtime`
   is not needed for a Store build.
4. Change **nothing** inside the bundle, `Info.plist` included. It declares
   `LSMinimumSystemVersion 15.0` and should still say 15.0 when submitted — an
   earlier submission had this overwritten, which is why it is called out.
5. Verify, then re-zip with
   `ditto -c -k --sequesterRsrc --keepParent Neight.app <name>.zip` — not `zip`.
6. Upload.

The four verification commands, and what each should print, are in
`HANDOVER-MAC-APP-STORE.md` under **Verifying before you submit**. The one that
matters most is `codesign -d --entitlements :- Neight.app`: all four keys must
be there, because the app cannot save a file without them.

## The one thing being asked beyond signing

This release fixes a save failure that only happens in a sandboxed build, in
cloud-synced folders. Two of its four mechanisms **cannot be observed anywhere
but in a signed build** — off the sandbox the calls succeed meaninglessly. So
please run the pass in `SIGNER-VERIFY-2026.089.md` on your signed copy and send
back two things:

- **Help › Debug Info**, the **SAVING** section.
- The auto-save log, from
  `~/Library/Containers/com.murasu.neight/Data/Library/Application Support/Neight/neight_autosave_<date>.log`

A local signed build is enough for this — Developer ID or Apple Development,
no provisioning profile needed. That was established by your own 2026-08-23
diagnostic run, which is what made this bug diagnosable at all.

## If something fails

Launch once with `NEIGHT_SANDBOX_DIAG=1` and send
`sandbox-diagnostics.log` from the same folder. It names the stage that failed
with Qt's own error string.

Please do not add a `com.apple.security.temporary-exception.files.*`
entitlement to get a build through. If a write is still refused, the log is
designed to say why, and that is more useful than an exception.

Questions are welcome and cheaper than a rejected submission.
