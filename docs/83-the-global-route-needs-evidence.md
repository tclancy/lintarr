# queue-liveness: the global share-limit route needs evidence (lintarr#83)

*Run on 2026-12-06 (UTC) against `docs/83-stub-stack.py`, from the branch for
lintarr#83 and from its base `1a09a96`.*

lintarr#61 made the `ACTION` route ask, once per route, whether reaching a share
limit actually frees the slot — uncategorised torrents plus each category, since
a qBittorrent 5.x category carries its own `share_limit_action`. It left one
case behind, and lintarr#83 is that case: a **global** action that frees no slot
FAILed the whole client even where every category the client has overrides it to
a releasing one. The reasoning was that a torrent with no category always takes
the global route, so the route is always available.

That reasoning is sound about what *can* happen and unproved about what does. An
arr files into the category its download client names. If every such category
releases, the only torrents left on the global route are ones nothing lintarr
reads says exist.

So the verdict moves — and it moves to **SKIP, not PASS**. The objection the
issue was filed with is exactly right: nothing here can prove no torrent is
uncategorised either. A hand-added torrent, Cleanuparr, or any app that is not a
collected arr lands with no category, and lintarr reads no torrent list. A PASS
would be a clean bill of health on a stack that can still wedge; a SKIP says
which question went unanswered and still names the setting to change.

## What counts as evidence

A route counts once something *known* puts torrents on it:

- **A named category** the client carries. qBittorrent only keeps a category
  somebody created, and the operator who set its action can see and fix it,
  whether an arr files into it or not. A category whose action is `Default`
  counts for the **global** setting, because that is the setting that decides
  for it — which is why the measured homelab stack (`tv` and `movies` both
  `Default`) is untouched by this change.
- **A category an arr files into**, from its download client's category or the
  post-import category it re-labels to. This also covers a category the client
  does not list yet: it resolves to the global, which is the setting that would
  decide for it.
- **An arr that files with no category at all** — a download client whose
  category field is blank. That is the one and only configuration that proves a
  torrent is on the uncategorised route.

Nothing counts as evidence *against*. `_route_is_populated` answers True or
None and never False, so the gate can turn a FAIL into a SKIP and can never turn
one into a PASS. `tests/test_properties.py::test_the_route_gate_never_resolves_the_action_premise_to_false`
states that over every shape the strategies draw.

## The four scenarios

Each runs the real CLI over real HTTP against the stub stack, which serves the
bodies `tests/fixtures/homelab_paths.py` measured on the homelab on 2026-11-19.

```bash
PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1]);s.close()')
python3 docs/83-stub-stack.py "$PORT" <max_ratio_act> <category action> <tvCategory> &
DOWNLOAD_CLIENT_KIND=qbittorrent DOWNLOAD_CLIENT_URL="http://127.0.0.1:$PORT" \
  DOWNLOAD_CLIENT_USER=admin DOWNLOAD_CLIENT_PASS=hunter2 \
  ARR_URL="http://127.0.0.1:$PORT" ARR_API_KEY=sonarrkey uv run lintarr check
```

### A. The issue's case: `2 Stop tv`

Global `EnableSuperSeeding`, every category `Stop`, Sonarr files into `tv`.

Base `1a09a96`:

```
FAIL  queue-liveness  [qbittorrent[main]]

  What lintarr read from your stack — check these yourself:
    qbt.queueing_enabled                 holds
    qbt.max_active_torrents_binds        holds
    qbt.slow_exempt_off                  holds
    qbt.share_limit_action_frees_no_slot holds
  the share-limit action frees no slot for uncategorised torrents and every category that defers to the global
```

This branch:

```
SKIP  queue-liveness  [qbittorrent[main]]

  Could not read:
    qbt.share_limit_action_frees_no_slot unknown
  the global share-limit action frees no slot, and no collected arr files into this client without a category — lintarr reads no torrent list, so whether any torrent takes that route could not be established

lintarr check exit code: 3
```

### B. The same stack with the evidence: `2 Stop ""`

Sonarr's category field left blank, which is the ordinary configuration for a
stack that never set one. Its downloads take the global route by configuration,
so the wedge is proved and the FAIL is back — identical on both sides.

```
FAIL  queue-liveness  [qbittorrent[main]]

  What lintarr read from your stack — check these yourself:
    qbt.queueing_enabled                 holds
    qbt.max_active_torrents_binds        holds
    qbt.slow_exempt_off                  holds
    qbt.share_limit_action_frees_no_slot holds
  the share-limit action frees no slot for uncategorised torrents and every category that defers to the global
```

### C. lintarr#61's win, untouched: `0 EnableSuperSeeding tv`

A super-seeding category beside a draining global. Both categories exist, so
both are routes with torrents on them, and the FAIL names them rather than the
global — identical on both sides.

```
FAIL  queue-liveness  [qbittorrent[main]]
  the share-limit action frees no slot for category movies, category tv
```

### D. The measured homelab shape: `3 Default tv`

Global `RemoveWithContent`, both categories `Default`. Nothing frees no slot, so
the gate is never consulted. PASS on both sides — this change does nothing to
the live stack.

```
PASS  queue-liveness  [qbittorrent[main]]

lintarr check exit code: 0
```

One verdict moved out of the four, which is the one the issue named.

## Mutation round

`python3 docs/83-mutation-round.py .`, nine mutants, control between every one,
each file restored with `git checkout --` in a `finally`:

```
CONTROL (no mutation)                                      GREEN    1806 passed
an unproved route reads as empty, not unknown              KILLED   15 failed, 1791 passed
the gate is off: every route counts, as before #83         KILLED   20 failed, 1786 passed
an arr filing with no category is not evidence             KILLED   17 failed, 1789 passed
the post-import category is not a route                    KILLED   1 failed, 1805 passed
an arr's own category is not added to the routes           KILLED   9 failed, 1797 passed
the FAIL names routes on the ungated state                 KILLED   1 failed, 1805 passed
the SKIP says nothing about the global route               KILLED   2 failed, 1804 passed
the SKIP sentence fires on a global that releases too      KILLED   1 failed, 1805 passed
an arr whose download clients are unreadable counts as no evidence at all KILLED   1 failed, 1805 passed

survivors: none
```

The first round had **two survivors**, and both are pinned now rather than
explained away: the post-import category needed a case where the re-label
target is a category the client does not list (one it does list counts on its
own, so the mutant was invisible), and nothing asserted that an arr whose
download clients could not be read is *not* evidence that something is
uncategorised — the mirror of the false PASS, and a FAIL on a stack nothing was
read about. The rows above are the re-run with those two tests in place.

## What is still not read

- **The torrent list.** `GET /api/v2/torrents/info` would say which categories
  actually hold torrents right now, which would settle the global route on the
  evidence an operator would use. It is a new collection surface and a
  snapshot-in-time answer — a hand-add tomorrow wedges a client it would have
  PASSed today — so this change deliberately stops at SKIP instead.
- **An arr that could not be read** contributes no routes, so a stack whose arr
  failed to collect can SKIP where it would have FAILed. That is the same
  direction as everything else here: no evidence means unknown, never empty.
  `queue-liveness` is not registered in `arr_dependent`, and does not need to be
  — a PASS still rests on qBittorrent's own actions alone, so a failed arr can
  never turn a SKIP into a PASS.
- **Which `save_path` facts matched the arr's download client.** The matcher
  falls back to "any enabled download client of this kind" when the client's
  save paths could not be read, which can over-match on a multi-client stack.
  Over-matching adds routes, so it preserves FAILs rather than inventing them.
