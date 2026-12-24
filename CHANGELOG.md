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


## 23 December 2026 — the installers were broken, and now they are tested

We downloaded our own released zips and checked them properly instead of trusting a green build. The packages themselves were
perfect: all 96 Google files matched their fingerprints exactly. But the small scripts that install them had real bugs, and
they would have bitten you on a real phone:

- **Play Store and Play Services were installed incomplete.** Those two are not single files - Google splits them into 80 and
  14 pieces. Our installer only put the first piece in place, which is why Play could never finish starting even on a ROM with
  the compatibility layer. It now installs every piece in one transaction, the way Android expects.
- **The Magisk/KernelSU module would have installed nothing at all**, because the boot script looked in one folder while the
  installer read a different one.
- **The automatic first-boot install never ran** after a recovery flash, because a startup file was never copied where Android
  looks for it, and the command that starts the job had the wrong name.
- **No more pointless reinstalls:** if your phone already has the same or a newer Play version, it is left alone.

And to make sure this cannot silently happen again, the build now runs 29 automatic checks before it is allowed to publish a
release. If any of them fails, no release goes out.


## 23 December 2026 — found the systems that already have the hidden layer

We checked three ready-made system images to see which ones actually contain
GrapheneOS's compatibility layer, and two of them do:

- **BestGSI 17QPR0** - contains both the layer and the piece that proves the
  deep system integration is really compiled in. It ships without Google apps,
  which is exactly what our package is for.
- **RestlessOS 17.0.0** - contains the layer plus its helper library.

Infinity-X does not have it, so this is not "all GSIs work" - it has to be
checked one image at a time, and we now know which two to use.

The other thing we settled: you cannot take the layer out of one of those
images and drop it into a different ROM. The parts that make it work sit inside
the core of the system, are signed with a key that only that ROM's builder has,
and moving them across would simply stop the phone from booting. But you do not
need to move anything - use one of the two images above, then install our
package on top, and Play runs sandboxed.


## 23 December 2026 — a one-command answer to "does my ROM have it?"

You no longer have to guess whether a system image can run our package. Point a
single command at the image and it tells you yes or no, without unpacking
anything:

```
./tools/scan-image.sh your-image.img.xz
```

It looks for the deepest, most reliable sign of the layer - the piece that lives
inside the core of the system - and gives a plain verdict. If it says absent, the
package would install but Play would not work, so it saves you a pointless
flash.

The installer also got smarter about recognising the layer: if a ROM keeps the
compatibility app in an unusual place, it now checks the system core itself
before giving up.

## 24 December 2026 — a better source for the Play compatibility layer

GrapheneOS's own Android 16 code still exists online (old versions are kept as release tags), and Android 16 is exactly the version our Waydroid base uses. So instead of forcing the newest GrapheneOS changes onto an older Android, we now take the matching Android 16 version of the layer. A new tool sorts every file: some are copied as-is, some are merged automatically keeping both LineageOS's and GrapheneOS's changes, and some need a person to look. On the main framework part, 263 of 359 files were handled automatically. The last missing piece is still a big build machine: a full Android build needs about 300 GB and hours of computing, which GitHub's free runners cannot provide.
