# The layer from GrapheneOS's own Android 16 source

## Why this exists

Adapting GmsCompat to a ROM normally means backporting the current
GrapheneOS patch series, which is written for the newest Android. The
compatibility layer is old though: GrapheneOS has shipped it since Android 11.
If the ROM is on Android 16, its native version of the layer already exists in
GrapheneOS's history - we just have to find it.

## Where it lives

GrapheneOS deletes old branches but keeps **release tags**. Reading
`core/build_id.mk` from `GrapheneOS/platform_build` at 2026 tags:

- `2026061600` - last Android 16 release (`BP4A.251205.006`)
- `2026061800` - first Android 17 release (`CP2A.260605.016`)

So `platform_*` repos can be read at `2026061600` for A16 code.

## How it is used

`tools/extract-a16-layer.py` takes a patch inventory (the list of files a known
port touches, one `repo`/`patch` entry per line in the series YAML), fetches
every touched file from GrapheneOS at the A16 tag and from the target ROM
branch, and classifies it:

- `NEW` - the A16 source has it, the ROM does not: copy the A16 file.
- `MERGE` - both have it and differ: a diff is written; with `--materialize`
  a 3-way merge runs (ancestor = AOSP 16 from `aosp-mirror`, ours = ROM,
  theirs = GrapheneOS A16), keeping both sides' changes.
- `SAME` - identical: that patch is not needed at all.
- `A17_ONLY` - neither tree has it: it appeared after A16, keep the A17 patch.

Raw file fetches only - no Android tree, no clone, so it runs anywhere.

## Measured on the Waydroid A16 lane

`frameworks/base`: 359 files -> 129 copied, 98 clean merges, 36 take-upstream,
13 identical, 59 conflicts, 3 without an ancestor, 21 A17-only. That is 263 of
359 resolved automatically. `bionic`: 5 clean merges, 5 take-upstream, 5
conflicts, 2 copied. `art`/`libcore`: 19 files wait for an AOSP ancestor mirror
(aosp-mirror has no Android 16 tag for those two repos).

The Waydroid-specific inventory and CI live in the cheip-os repo under
`ci/waydroid-gmscompat/`.
