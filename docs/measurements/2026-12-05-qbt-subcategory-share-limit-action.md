# qBittorrent 5.2.3: which setting decides a subcategory's share-limit action

**Measured 2026-12-05** against the pinned conformance image
`lscr.io/linuxserver/qbittorrent:5.2.3_v2.0.14-ls476` (qBittorrent **v5.2.3**,
as the WebUI reported it). One container, one complete peerless 16 KiB torrent
per category, the global ratio limit armed at 0 so the limit fires on the next
share-limit pass. Reproduce with:

    uv run python tools/probe_qbt_subcategories.py

This is the last slice of lintarr#61. The 2026-11-21 round measured that a
category's own `share_limit_action` overrides the global, and left one row in
its own "Known limits": *parent categories — qBittorrent falls back to a parent
category's action, not measured, and the check reads a flat map*. This is that
row, measured. It closes the same false PASS lintarr#61 is about, one level
down, and the fallback turns out to need no preference at all.

## TL;DR

- **A `Default` subcategory takes its parent's action, not the global's.**
  `tv/anime` (`Default`) under a super-seeding `tv` **super-seeded** while the
  global said Stop — a torrent that never releases its slot on a stack whose
  global drains.
- **The nearest ancestor that names an action wins.** `tv/own/deep`
  (`Default`) was **stopped** by `tv/own`, not super-seeded by `tv` above it,
  under both globals.
- **The walk crosses deferring levels.** `tv/anime/kids` (`Default`) reached
  `tv` through a `Default` `tv/anime`, so a fallback that stopped at the first
  parent would read it as the global's.
- **A chain that names nothing anywhere still reaches the global.** `music`
  (no parent) and `orphan/x` (parent not written at all) took the global's fate
  under both globals — the pre-lintarr#61 answer, unchanged.
- **No preference gates it.** 5.2.3 publishes **no** subcategory flag over the
  API: `setPreferences` accepted `use_subcategories` with a 200 and the key was
  still absent from `GET /api/v2/app/preferences` afterwards — and the
  inheritance happened anyway. So `effective_action` has nothing to read before
  following a parent, and does not pretend to.
- **Subcategories are one flat map keyed by the full name.** The endpoint
  reports `tv` and `tv/anime` side by side with no parent pointer, so walking
  up is string work on `/`. A subcategory written without its parent gets one:
  `orphan` appeared as `Default` from `orphan/x` alone.
- **`effective_action` agrees with the client on all 18 cells** — nine
  categories under two contradicting globals, resolved from the live category
  map the endpoint reported. That is the second table in each pair below.

## Why it is written to the config file, not set over the API

Same reason as the 2026-11-21 round, which measured it: 5.2.3's
`torrents/createCategory` and `torrents/editCategory` read only `category`,
`savePath`, `downloadPathEnabled` and `downloadPath`, and silently ignore
`shareLimitAction`. The harness writes `<config>/qBittorrent/categories.json`
before the container starts (`tests/conformance/categories.py`), and a
subcategory is just an entry whose name carries a `/`.

## The run

Captured verbatim from `tools/probe_qbt_subcategories.py`. The last column of
each fate table compares the observation with the committed table
(`tests/conformance/firing.SUBCATEGORY_ACTIONS` and `SUBCATEGORY_DECIDED_BY`);
the second table in each pair is `share_limits.effective_action` resolving the
**live** category map the same way, which is the differential between the
client's behaviour and the check's model.

    2026-12-05T21:22:07+00:00  image lscr.io/linuxserver/qbittorrent:5.2.3_v2.0.14-ls476
    qBittorrent v5.2.3

    categories as the endpoint reports them:
      movies: share_limit_action='Stop'
      movies/4k: share_limit_action='Default'
      music: share_limit_action='Default'
      orphan: share_limit_action='Default'
      orphan/x: share_limit_action='Default'
      tv: share_limit_action='EnableSuperSeeding'
      tv/anime: share_limit_action='Default'
      tv/anime/kids: share_limit_action='Default'
      tv/own: share_limit_action='Stop'
      tv/own/deep: share_limit_action='Default'

    use_subcategories present in preferences after setting it: False

    ## under global 0 (Stop), fired in 10.7 s

    | category | its own action | decided by | state after | super seeding | matches |
    |---|---|---|---|---|---|
    | tv | EnableSuperSeeding | tv | stalledUP | on | yes |
    | tv/anime | Default | tv | stalledUP | on | yes |
    | tv/anime/kids | Default | tv | stalledUP | on | yes |
    | tv/own | Stop | tv/own | stoppedUP | off | yes |
    | tv/own/deep | Default | tv/own | stoppedUP | off | yes |
    | movies | Stop | movies | stoppedUP | off | yes |
    | movies/4k | Default | movies | stoppedUP | off | yes |
    | music | Default | the global | stoppedUP | off | yes |
    | orphan/x | Default | the global | stoppedUP | off | yes |

    ### what lintarr resolves from the same map, global 0

    | category | qBittorrent applied | lintarr resolves | agree |
    |---|---|---|---|
    | tv | 2 | 2 | yes |
    | tv/anime | 2 | 2 | yes |
    | tv/anime/kids | 2 | 2 | yes |
    | tv/own | 0 | 0 | yes |
    | tv/own/deep | 0 | 0 | yes |
    | movies | 0 | 0 | yes |
    | movies/4k | 0 | 0 | yes |
    | music | 0 | 0 | yes |
    | orphan/x | 0 | 0 | yes |

    ## under global 2 (EnableSuperSeeding), fired in 10.3 s

    | category | its own action | decided by | state after | super seeding | matches |
    |---|---|---|---|---|---|
    | tv | EnableSuperSeeding | tv | stalledUP | on | yes |
    | tv/anime | Default | tv | stalledUP | on | yes |
    | tv/anime/kids | Default | tv | stalledUP | on | yes |
    | tv/own | Stop | tv/own | stoppedUP | off | yes |
    | tv/own/deep | Default | tv/own | stoppedUP | off | yes |
    | movies | Stop | movies | stoppedUP | off | yes |
    | movies/4k | Default | movies | stoppedUP | off | yes |
    | music | Default | the global | stalledUP | on | yes |
    | orphan/x | Default | the global | stalledUP | on | yes |

    ### what lintarr resolves from the same map, global 2

    | category | qBittorrent applied | lintarr resolves | agree |
    |---|---|---|---|
    | tv | 2 | 2 | yes |
    | tv/anime | 2 | 2 | yes |
    | tv/anime/kids | 2 | 2 | yes |
    | tv/own | 0 | 0 | yes |
    | tv/own/deep | 0 | 0 | yes |
    | movies | 0 | 0 | yes |
    | movies/4k | 0 | 0 | yes |
    | music | 2 | 2 | yes |
    | orphan/x | 2 | 2 | yes |

## What is pinned, and what it costs

The subcategory half of `tests/conformance/test_share_limit_actions.py`: the
flat map and its materialised parent, the absent preference, and each of the
nine categories under both globals — 20 further container items. Measured
2026-12-05: the whole file, **36 passed in 143.03 s**, up from 16 items in
~90 s.

The pins were mutation-checked rather than merely watched passing. Claiming the
global decides `movies/4k` (`SUBCATEGORY_DECIDED_BY["movies/4k"] = ""`) fails
exactly one item, on exactly the attribute the inheritance shows up in:

    FAILED tests/conformance/test_share_limit_actions.py::
        test_the_nearest_named_action_decides_under_a_super_seeding_global[movies/4k]
    state: 'stoppedUP' != 'stalledUP'

and it fails only in the super-seeding batch, because under a Stop global the
parent's action and the global's agree — which is why both globals are in the
table.

## Known limits

- **One image.** Everything here is 5.2.3 (`tests/conformance/image.py`), the
  version homelab runs. The nightly is what notices a change.
- **The action only.** A category's *limits* (`ratio_limit`,
  `seeding_time_limit`, `inactive_seeding_time_limit`) carry their own `-2`
  inherit sentinel, and whether `categoryRatioLimit()` and its siblings recurse
  on the parent the same way is **not measured here**. `share_limits` still
  reads those from the flat map, so a subcategory deferring its limit to a
  parent that sets one is still read as deferring to the global. That is the
  remaining slice, and it is a different arm of the same shape.
- **Ratio only.** The limit that fires in every case is the global ratio at 0,
  as in the 2026-11-21 round. Which *arm* fires does not change which action
  runs — `processTorrentShareLimits` consults the action inside `if (reached)`,
  after whichever arm fired.
- **Three levels.** The deepest chains measured are `tv/anime/kids` and
  `tv/own/deep`. The walk itself has no depth limit, and
  `test_a_category_name_walks_up_one_segment_at_a_time` pins its shape, but
  three levels is as far as the container run goes.
