# CHANGELOG.md — sandboxed-ps-gos (plain language)

## 22 December 2026 — project started

We are building a flashable "Sandboxed Play Services" package, based on
GrapheneOS's sandboxed Google Play, that can be installed on other custom
ROMs. Think of it like NikGapps: a zip you flash that puts Google's official
Play apps (Play Store, Google Play Services, and where supported Google
Services Framework) onto your phone.

Important reality check, stated up front: GrapheneOS's Play works because the
whole system is built with a hidden compatibility layer (called GmsCompat).
That layer is deep inside the operating system — it cannot be shipped inside a
flashable zip. So this package only makes sense on a custom ROM that already
has GmsCompat built in. The installer checks for it and refuses to install
otherwise, so it will never silently break your phone.

This is an unofficial project. It is not made, endorsed or supported by
GrapheneOS or Google.

Planned for this first release:
- Flashable recovery zip and Magisk/KernelSU module variants
- API 33 (Android 13) through API 37 (Android 17), 64-bit ARM
- All Play packages downloaded directly from GrapheneOS's own repository,
  with their digital fingerprints verified
- A clear notice inside every zip saying this is unofficial


## 22 December 2026 — first working packages (local verification)

The package builder now works end to end. We successfully downloaded all four
official Google-signed Play packages from GrapheneOS's own repository, checked
every one against its digital fingerprint, and assembled both a flashable
recovery zip and a Magisk/KernelSU module zip for API 33 (Android 13).

Each zip contains:
- the Play Store, Google Play Services, Google Services Framework and the
  GrapheneOS compatibility config file
- a manifest listing every version and fingerprint
- a clear "unofficial — not made by GrapheneOS or Google" notice
- a safety check that refuses to install on a ROM that does not already have
  GrapheneOS's compatibility layer built in

Nothing was modified or re-signed — every APK is byte-identical to Google's
release.

Still to do: run the same build on GitHub Actions for every API level (13–17)
and publish the zips as a release.


## 22 December 2026 — first release published

The SandboxedPS packages are now built automatically on GitHub Actions and
available as a release. Ten files in total:

- API 13 (33), 14 (34), 15 (35), 16 (36), 17 (37), all for 64-bit ARM
- Each API level comes in two forms: a flashable recovery zip and a
  Magisk/KernelSU module zip

Download them from the GitHub releases page. Remember: this package only
works on a custom ROM that already has GrapheneOS's GmsCompat compatibility
layer built in. The installer checks for it and refuses to install
otherwise.

This is an unofficial project — not made, endorsed or supported by
GrapheneOS or Google.
