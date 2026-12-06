# CONTINUATION — lintarr

**Last updated:** 2026-12-05 (UTC)
**State:** `IN PROGRESS:` lintarr#61's last slice on
`claude/61-queue-liveness-action-route-ignores-per-1796504443` — a `Default`
subcategory inherits its **parent** category's `share_limit_action`, measured
on the pinned 5.2.3 image and now followed by `effective_action`. #60-#68 are
merged. `orphan-inevitability` (#58) and `hardlink-futility` (#57) are merged
and deployed; pluggable backends (#56, homelab#692) likewise, and the nightly
alert is armed.
**State:** `orphan-inevitability` is merged (lintarr#58, main 4623438) and
#70's 3.14.10 test fix is merged (#71, main 6c436c3).
`hardlink-futility` is merged (lintarr#57) and deployed; its first homelab run
passed 2026-11-19 19:08 UTC. `IN PROGRESS:` lintarr#62 on
`claude/62-conformance-test-qbittorrent-share-limit` — container tests for the
qBittorrent share-limit actions (tests and docs only, nothing in `src/`).
Pluggable backends are merged and deployed (lintarr#56, homelab#692). P2
slices 1 and 2 are merged, and the nightly alert is armed.
**State:** `orphan-inevitability` is merged (lintarr#58, main 4623438).
`hardlink-futility` is merged (lintarr#57) and deployed; its first homelab run
passed 2026-11-19 19:08 UTC. The 3.14.10 pre-push red is fixed and merged
(lintarr#70, PR #71, merge 6c436c3). Pluggable backends are merged and deployed
(lintarr#56, homelab#692). P2 slices 1 and 2 are merged, and the nightly alert
is armed. `IN PROGRESS:` lintarr#63 on
`claude/63-orphan-inevitability-pass-detail-says-a` — a wording-only fix to one
of `orphan-inevitability`'s PASS details, committed and awaiting review.
**State:** lintarr#70 is merged (main 6c436c3) and `orphan-inevitability`
before it (lintarr#58). `hardlink-futility` is merged (lintarr#57) and
deployed; its first homelab run passed 2026-11-19 19:08 UTC. `IN PROGRESS:`
lintarr#61 on `claude/61-queue-liveness-action-route-ignores-per` —
`queue-liveness`'s ACTION route now reads each category's own
`share_limit_action`. Pluggable backends are merged and deployed (lintarr#56,
homelab#692). P2 slices 1 and 2 are merged, and the nightly alert is armed.
**State:** `orphan-inevitability` is merged (lintarr#58, main 4623438) and #70's
3.14.10 gate fix is merged (lintarr#71, main 6c436c3).
`hardlink-futility` is merged (lintarr#57) and deployed; its first homelab run
passed 2026-11-19 19:08 UTC. lintarr#70 is merged (main 6c436c3).
`IN PROGRESS:` lintarr#67 on `claude/67-run-py-failed-arr-skip-wording-keyed-on`
— the failed-arr SKIP detail comes from the arr-dependent entry itself, not from
which table its id was in. #60 and #61 are merged (main e3383d3). Pluggable
backends are merged and deployed (lintarr#56, homelab#692). P2 slices 1 and 2
are merged, and the nightly alert is armed.

## #67: each arr-dependent check owns its failed-arr SKIP wording

- **The symptom:** `run._resolve_failed_arr` chose the SKIP detail by asking
  whether the invariant id was in `checks.SHARED_ARR_DEPENDENT`. Shared ids got
  `hardlink-futility`'s "...its **imports** could not be checked"; everything
  else got `orphan-inevitability`'s "...its **downloads** could not be checked".
  Right by accident while each table holds one entry, and wrong for the second
  shared arr-dependent check, which would report about imports whatever it
  checks. Measured on e3383d3 with a second shared check registered: it was
  declared with a sentence about seeding ratios and reported one about imports
  (`docs/67-failed-arr-skip-wording.md`, section A).
- **The fix:** the mapping value is `ArrDependency(premise, detail)` from
  `clients/base.py`, so each entry carries its own sentence beside its own
  premise and `run` reads both instead of guessing one. The sentences live at
  the registration sites — `checks.SHARED_ARR_DEPENDENT` and
  `BACKEND.arr_dependent` — because that is where the next check will be added.
- **The clash, separately:** `backend.arr_dependent | SHARED_ARR_DEPENDENT`
  answered a key collision silently and in the shared table's favour, dropping
  a backend's own premise and wording from its own finding. `_arr_dependent`
  now raises `ValueError` naming the ids; `tests/clients/test_registry.py`
  pins the in-tree tables disjoint. Raising rather than ordering the merge is
  deliberate: only one of the two checks ran, so there is no right winner.
- **Byte-identical where it ships:** both shipped checks' CLI output is
  unchanged, diffed against e3383d3 over the same stub stack (23 lines, no
  diff). The alert key is built from labels, and a SKIP detail change would
  re-page a persisting finding.
- **Mutation round** (five mutants, control between every one, restored in a
  `finally`): hardcoding the shared detail back, taking the premise from the
  detail, removing the clash guard, and rewording either shipped sentence are
  all killed. Receipts and the runner: `docs/67-mutation-round.py`.
- **Nothing on homelab changes.** There is still one shared arr-dependent
  check, and no backend reuses its id.
`IN PROGRESS:` lintarr#64 on
`claude/64-share-limits-cite-one-sonarr-version-per` — `share_limits` now cites
one pinned Sonarr version per claim. lintarr#60 is merged (lintarr#73).
Pluggable backends are merged and deployed (lintarr#56, homelab#692). P2 slices
1 and 2 are merged, and the nightly alert is armed.

**State:** `IN PROGRESS:` lintarr#68 on
`claude/68-paths-translate-windows-prefix-case-empt` — `translate`'s three
parked edges (Windows case, a blank local path, a `/` mapping) are read off
Sonarr's own `OsPath` and pinned; committed and awaiting review. Everything
else as above: `hardlink-futility` (lintarr#57) and `orphan-inevitability`
(lintarr#58) are merged and deployed, lintarr#70 is merged (main 6c436c3),
pluggable backends are merged and deployed (lintarr#56, homelab#692), and P2
slices 1 and 2 are merged with the nightly alert armed.

## #68: remote path mapping, at the edges `translate` was guessing

- **The three parked edges** (from the #57 Task 3 review): the remote-path
  prefix match was case-sensitive, so a Windows qBittorrent reporting
  `c:\downloads\tv` never matched a mapping for `C:\Downloads\`; a blank
  `localPath` produced `/tail`, an absolute path that reads as real; and a
  remote `/` mapping did something nobody had read.
- **What settled it:** running the arr's own code, not reading it. Sonarr is
  GPL-3.0, so `docs/68-ospath-probe.sh` fetches `OsPath.cs` at a pinned release
  tag, compiles it with `docs/68-ospath-probe.cs` (the body of
  `RemapRemoteToLocal` and nothing else) and prints what the mapping arithmetic
  does at each edge. `OsPath.cs` is byte-identical on Sonarr `v5.0.0.2997` and
  Radarr `v6.4.4.10685` and one space different on Sonarr `v4.0.20.3014`, and
  the probe prints the same lines on all three. Receipts:
  `docs/measurements/2026-11-21-arr-path-mapping-edges.md`.
- **#68's own assumption about `/` was wrong, and that is the headline.** A `/`
  → `/mnt` mapping does **not** turn `/data` into `/mnt/data`. The arr
  subtracts the mapping's remote path from the client's path; `/` has no
  components to subtract, so the subtraction hands back a rooted `/`, and a
  rooted right-hand side wins the join outright. Every path the client reports
  becomes `/`. lintarr now does the same, and the test says loudly that it is
  not a bug to tidy. Before, lintarr invented `/mnt/downloads/tv` and FAILED a
  stack over a path that arr never computes.
- **The one deliberate divergence:** a blank `localPath` translates to `''`,
  not the arr's `/tv`. The arr's API refuses a blank `localPath`
  (`IsValidPath`, `MappedNetworkDriveValidator`, `PathExistsValidator`), so it
  takes a hand-edited database to reach, and copying the arithmetic would place
  a file on a mount from a mapping that names no directory. Measured: with the
  old code that invented path shared a mount with the root folder and
  `hardlink-futility` **PASSED** a stack it had not read.
- **Also fixed on the way:** an unrooted or empty `remotePath` now matches
  nothing (`OsPath.Contains` requires both sides rooted). Without it the
  root-path branch would fire on an empty `remotePath` and swallow every path.
- **Not modelled, on purpose:** a `remotePath` of `\\` (a UNC root) makes the
  arr throw, because the remainder is a Windows path and the local path is
  POSIX. lintarr returns `/` as for any root mapping; named in `paths.py` and
  in the measurement.
- **Walkthrough:** `docs/68-path-mapping-edges.md` — the three scenarios before
  and after, through the real CLI against a stub stack, plus the probe's output
  and the suite green. `showboat verify` on it exits 0.

## #64: one pinned Sonarr version per verified claim

- **The symptom:** `share_limits`'s module docstring said the removal rule was
  read on Sonarr `v5-develop`, while `_season_pack_arm` two hundred lines down
  said `main` (v4) — and the #58 PR body and spec said `v5-develop` too. Both
  reads were made on 2026-11-19 and both were probably true, which is exactly
  why neither told a reader which version the check is right about. Flagged by
  the PR review bot on #58.
- **What settled it:** re-read on **release tags**, not branches, the way
  `docs/measurements/2026-10-05-sonarr-seed-ratio-range.md` already does.
  `CanBeRemoved`, `HasReachedSeedLimit` and the seeding-time and inactive
  siblings are **byte-identical** on Sonarr `v4.0.20.3014` (homelab's build and
  the latest stable release), Sonarr `v5.0.0.2997` and Radarr
  `v6.4.4.10685`. So that claim needs one citation, and it is v4 — the version
  the check runs against.
- **Where v5 really differs, and it is only here:** the season pack. v4 is
  `fullSeason ? SeasonPackSeedTime : SeedTime` with the ratio always
  `SeedRatio`. v5 adds a per-indexer `SeasonPackSeedGoal` toggle **and** a
  `SeasonPackSeedRatio`, and gates both the time and the ratio on the toggle —
  which defaults to `UseStandardSeedGoal = 0`, so a default-configured v5
  season pack uses the ordinary `seedTime`/`seedRatio`, the opposite of v4.
- **Not modelled, on purpose:** lintarr collects no `seasonPackSeedGoal`, so
  against a v5 arr `_season_pack_arm` can read the wrong field and v5's
  season-pack ratio is a fourth arm nothing reads. Closing either is a
  collection change plus a v5 arr to read from; homelab runs v4, so neither gap
  is live. Named in `share_limits`, `orphan_inevitability` and the spec's
  "Known limits".
- **Receipts:** `docs/measurements/2026-11-21-sonarr-removal-rule-versions.md`
  (the C# quoted, the identical-member table, and the pinned curl commands to
  re-derive it) and `docs/64-one-sonarr-version-per-claim.md` (the walkthrough:
  the citations before and after, and the suite green).
- **No behaviour change.** Nothing outside docstrings and docs moved; the
  2855-test suite is unchanged and green.

## #65: a bad category names the field it read

- **The symptom:** `_optional_str_field` formatted its `bad-response` from
  `names[0]`, the first *candidate* field, not the field it found. The category
  candidates are `("tvCategory", "movieCategory")`, so a Radarr serving junk in
  `movieCategory` was reported as `'tvCategory' is not a string` — pointing the
  operator at a field Radarr does not have. Cosmetic; the refusal itself was
  right.
- **The fix:** `_named_client_field` returns `(name, value)` for the first
  candidate present, and `_optional_str_field` formats from that name.
  `_client_field` stays as the value-only reader its other two callers want, so
  nothing else moved.
- **Why not `names[-1]`:** it would name `movieCategory` on a Sonarr instead —
  the same bug mirrored. The new test is parametrised over both flavours and
  also asserts the *other* candidate's name is absent, so a message hedging by
  naming both would fail too. Measured: the `names[-1]` mutation turns the
  Sonarr case red.
- **Receipts:** `docs/65-bad-category-names-its-field.md`, real `lintarr check`
  runs against a stub Radarr on the base commit and on this branch.

## #66: the neutral facts render under their own namespace

- **The symptom:** `dump-facts` human mode merged the client-neutral facts and
  the backend's own into one mapping, `{**common, **instance}`, so a backend
  field named like a neutral one replaced it — two facts collected, one line
  printed. Nothing clashes today (`ClientFacts.save_paths` against
  qBittorrent's `save_path` is the near miss), which is why the merge order was
  never visible. Found by #57's final review.
- **The fix:** human mode prints the neutral facts under the `common.`
  namespace the JSON payload already nests them in (`_renderable_facts` in
  `cli.py`). `common.save_paths` now sits above qBittorrent's `save_path`
  instead of beside it unlabelled.
- **Why not the other option:** the issue also offered a test asserting the two
  key sets are disjoint across registered backends. It leaves the renderer able
  to shadow and it forbids a backend from naming its own field after a neutral
  one, which is a rule a backend author would have to learn by failing the
  suite. `docs/adding-a-backend.md` now says the names may collide.
- **Mutation round** (whole suite, control either side, throwaway worktree):
  the flat merge, namespacing the backend half instead, a differently spelt
  prefix, leaving the `common` container in the mapping, and dropping the
  neutral facts entirely are all killed. Receipts in
  `docs/66-common-fact-namespace.md`.
- **Only the display changed.** The JSON payload, the facts and every check are
  untouched, so nothing on homelab behaves differently.

## #60: a `..` segment makes a path unplaceable, not a verdict

- **The symptom:** `posix_abs` normalised slashes but kept `..`, and
  `mount_of` compares with `PurePosixPath.is_relative_to`, which is lexical.
  A save path `/downloads/../media/tv` was placed on mount `/downloads` though
  it reaches `/media`. Measured both directions on 6c436c3: a **FAIL** over a
  pair that really shares a mount, and a **PASS** over a pair that does not.
- **The fix:** refuse `..` rather than resolve it. Resolving lexically
  (`posixpath.normpath`) is the other option the issue offered, and it is right
  only when no earlier component is a symlink — which the string cannot say.
  Unknown is the honest answer, so the triple is unknown and the finding SKIPs.
  `posix_abs_or_reason` carries the clause the SKIP detail prints; `posix_abs`
  is a thin reader of it.
- **Why the detail changed:** the old wording for an unparseable path was
  "is not absolute POSIX", which is false of `/downloads/../media/tv`. The new
  clause names the `..`.
- **Mutation round** (whole suite, control between every mutant, in a throwaway
  worktree): dropping the guard, resolving with `normpath`, testing `..` as a
  substring, and swapping the reason text are all killed. Receipts in
  `docs/60-dotdot-paths-are-unplaceable.md`.
- **Nothing on homelab changes:** real arr and qBittorrent paths have no `..`.
passed 2026-11-19 19:08 UTC. `IN PROGRESS:` lintarr#59 on
`claude/59-orphan-inevitability-category-inactive-l-1795261877` — the category
inactive-limit false FAIL, committed and awaiting a PR. Pluggable backends are
merged and deployed (lintarr#56, homelab#692). P2 slices 1 and 2 are merged,
and the nightly alert is armed.

## #59: a category inactive limit the global already covers

- **The symptom:** a stack running the Stop action with the arr's Remove
  Completed ON, where a qBittorrent category sets its own
  `inactive_seeding_time_limit`, got a FAIL `nothing-reclaims` even when the
  global inactive limit was armed at or below the category's value — a stack
  that reclaims perfectly well. Found by #58's final review and the PR review
  bot.
- **Why:** `orphan-inevitability` recognises a category's own limit only when
  the same-arm global covers it (the arr reads the global for a `-2` torrent).
  Ratio and seeding time did that; `_global_inactive_covers` hard-returned
  `False`, because `max_inactive_seeding_time` was collected as a flag with no
  value beside it. The flag alone answers *can the gate fire*, which is all
  `queue-liveness` ever needed, so the value had never been collected.
- **The fix:** collect `max_inactive_seeding_time` and send the inactive arm
  through the one shared `_global_covers`. Verified against source before
  coding: Sonarr's `HasReachedInactiveSeedingTimeLimit` has the same
  own-limit-then-global shape as its siblings (read on Sonarr `v4.0.20.3014`,
  and byte-identical on `v5.0.0.2997` — see
  `docs/measurements/2026-11-21-sonarr-removal-rule-versions.md`), and
  qBittorrent publishes both keys, deriving the flag as
  `(shareLimits.inactiveSeedingTimeLimit >= 0)` and clamping the value to `-1`
  (`appcontroller.cpp`, `sessionimpl.cpp`, `sharelimits.h` on `master`).
- **Why the flag survives beside the value:** `_not_inactive_gate` resolves a
  `field-absent` flag as "no third arm" on purpose, because the preference
  postdates qBittorrent 4.6. Replacing the flag with the value would have
  broken that resolution and turned every pre-4.6 client into a SKIP.
- **The narrower limit left behind, on purpose:** a global armed *above* the
  category's value still reads as unrecognised and still FAILs. Sonarr compares
  `now - LastActivity`, which keeps growing after the stop — unlike a ratio or
  an accumulated seeding time, which freeze — so such a torrent may be removed
  later. Whether a stopped torrent keeps reporting a growing `last_activity`
  gap is **unmeasured** here, so it stays a possible false FAIL rather than a
  guessed PASS. `DECISION NEEDED:` if Tom wants that closed, it is a container
  measurement (does `last_activity` keep moving on a stopped torrent?), not a
  code change.
- **Receipts:** `docs/59-category-inactive-limit-coverage.md` — the same
  scenario FAILing at 6c436c3 and PASSing here, the three neighbouring stacks
  (PASS / FAIL / SKIP), the collected preference pair, and a three-mutant round
  over the whole suite with a control between every mutant.

## #61: the ACTION route reads each category's share-limit action

- **The symptom:** `_action_frees_no_slot` read the global `max_ratio_act`
  alone, and its docstring said that one value decided everything. It does
  not. `effectiveShareLimitAction()` asks the torrent, then the category, then
  the global, and a qBittorrent 5.x category carries its own
  `share_limit_action`. Global Stop beside category `tv` on
  `EnableSuperSeeding` was a **PASS** on a stack whose `tv` seeders hold their
  slots forever — while `orphan-inevitability`, one check lower in the same
  output, named that exact setting on that exact category.
- **Why the flagship could not see it:** `effective_action` lived in
  `share_limits.py`, which imports *from* `queue_liveness`. Reaching it meant
  moving it up beside the rest of this file's measured qBittorrent semantics
  (`_can_be_reached`, `USE_GLOBAL`, `_RELEASING_ACTIONS`), which is where
  `share_limits`' own docstring already says qBittorrent's side comes from.
  `share_limits` re-exports it, so `orphan_inevitability` and its tests are
  untouched.
- **The shape:** a three-valued OR over *routes* — the uncategorised/global
  one, plus each named category. One route that frees nothing is enough,
  because the wedge argument is the same monotone one as everywhere else here:
  seeders accumulate in `max_active_torrents` and never leave, so a single
  category whose torrents never release fills every slot however well the rest
  drain.
- **The mirror case stays a FAIL, deliberately.** Global
  `EnableSuperSeeding` with `tv` on Stop: a torrent with no category always
  takes the global route, so the stack can still wedge. What changed is the
  sentence — `_note_action_routes` names which routes free no slot, and names
  only categories carrying an action of their *own*, so a `Default` category
  is not accused of a setting it does not have.
- **Pinned first, then changed.** `_CATEGORY_DEFERS` × the existing `_ACTIONS`
  truth table is 24 combinations asserting that nothing moves when a category
  declines to decide. Exactly three cells of the full matrix change, all
  PASS → FAIL, all in the `EnableSuperSeeding` column; the receipts are the
  before/after tables in `docs/61-category-share-limit-action.md`.
- **One existing test changed meaning**, and only one:
  `test_one_readable_category_limit_settles_it_despite_an_unreadable_neighbour`
  now asserts on `_no_category_sets_its_own_limit` directly. An unparseable
  category body is also a category whose *action* nobody can read, so the
  surviving verdict is ACTION's honest SKIP on a question that test was never
  about.
- **Mutation round** (whole suite, baseline restored between mutants): four of
  five killed. The fifth — `is True` → `is not False` in the route naming — is
  an **equivalent mutant** after the own-action filter, and is recorded as
  unpinned rather than claimed as tested. A sixth, found by the round, was
  real: resolving an unreadable category map to "no extra routes" changed no
  verdict because `SEEDING` SKIPs on that input first and is earlier in
  `_worst_of`. It is pinned on the predicate directly now.
- **Left open on purpose:** a global action that frees no slot still FAILs the
  whole client even when every category in use overrides it. Narrowing that
  wants the arr-side fact of which categories torrents land in, which
  `queue_liveness.check` cannot reach — it takes a bare `QbtInstance`, not a
  `ClientInstance`. Parent-category fallback is still unread, the same known
  limit `orphan-inevitability` carries.

## #61, last slice: a `Default` subcategory inherits its parent's action

- **What was still open:** the #61 section above closes with "parent-category
  fallback is still unread". It is read now, and it was **measured first**
  rather than taken from the source note:
  `docs/measurements/2026-12-05-qbt-subcategory-share-limit-action.md`,
  `tools/probe_qbt_subcategories.py`, the pinned 5.2.3 image.
- **What the client does:** a subcategory set to `Default` takes its **nearest
  named ancestor's** action, not the global's. `tv/anime` super-seeded beside a
  global Stop; `tv/anime/kids` reached `tv` through a `Default` `tv/anime`;
  `tv/own/deep` was stopped by `tv/own` rather than super-seeded by `tv` above
  it; `music` and `orphan/x` (whose parent was never written, and which
  qBittorrent materialised as `Default`) took the global. **No preference
  gates it** — 5.2.3 publishes no subcategory flag over the API at all, so
  `effective_action` has nothing to read before following a parent.
- **Where the bug actually bit, and where it did not.** `effective_action` is
  shared, and `orphan-inevitability` reads it for the **one** category an arr
  files into — no disjunction to cover for a wrong answer, so the action it
  resolves *is* the verdict. Both directions were live there: an arr filing
  into `tv/anime` under a super-seeding `tv` was a **false PASS**, and one
  filing into `movies/4k` under a Stop `movies` beside a super-seeding global
  was a **false FAIL**. Both are pinned in
  `tests/clients/test_orphan_inevitability.py` and both are red on
  `origin/main`.
- **`queue-liveness`'s ACTION verdict cannot move, and that is provable.** Its
  premise is a disjunction over *every* category in the map, and any ancestor
  whose action is inherited is itself a category in that map — so the wedging
  setting was already a route and already reached the same verdict. The named
  routes cannot move either, for the same reason: the set of deciding settings
  is unchanged. What changed inside the route is that each route now resolves
  the action qBittorrent would really apply, instead of being accidentally
  right, and that an unreadable level in a chain now reads unknown rather than
  falling through to the global.
- **One setting per sentence.** `_routes_that_free_no_slot` now keys on the
  *deciding* setting (`_setting_behind`) and dedupes, so `tv` with a wedged
  action and two deferring children is one name and not three — the children
  are set to `Default` exactly as intended and are not the operator's to fix.
  This also subsumes the old `_names_its_own_action` filter structurally rather
  than as a special case.
- **Pinned, then mutated.** The unit side is a 16-row `(global, parent, child)`
  table written out literally, plus the depth, deferring-level, absent-parent
  and unreadable-level cases; five of those rows are red on `origin/main`. The
  container side is 20 further items (36 in the file, 143 s). The pin was
  mutation-checked: claiming the global decides `movies/4k` fails exactly that
  row on `stoppedUP != stalledUP`, and only under the super-seeding global —
  which is why the measurement runs both globals.
- **Left open on purpose:** a category's *limits* still come off a flat map.
  Whether `categoryRatioLimit()` and its siblings recurse on the parent the way
  the action does is unmeasured, so a subcategory deferring a limit at `-2` to
  a parent that sets one still reads as deferring to the global. Same shape,
  different arm, and it needs its own container round. The other open item is
  unchanged: a global action that frees no slot still FAILs the whole client
  even when every category in use overrides it, because nothing lintarr reads
  proves no torrent is uncategorised. **(2026-12-06: closed by #83 below — not
  by proving it, but by declining to assert it. The verdict is a SKIP now.)**

## #83: the global share-limit route needs evidence

- **What was left over from #61:** the bullet directly above. A global
  `share_limit_action` that frees no slot FAILed the whole client even where
  every category the client carries overrides it to a releasing one, on the
  reasoning that a torrent with no category always takes the global route.
- **Why that reasoning is only half true.** It is sound about what *can* happen
  and unproved about what does. An arr files into the category its download
  client names; if every such category releases, the only torrents left on the
  global route are ones nothing lintarr reads says exist.
- **What it is NOT.** Not a PASS. The objection the issue was filed with stands:
  nothing here can prove no torrent is uncategorised either — a hand-added
  torrent, Cleanuparr, or any app that is not a collected arr lands with no
  category, and lintarr reads no torrent list. So `_route_is_populated` answers
  True or None and **never False**, `_all_of` can only turn a route's True into
  None, and `_any_of` resolves None to False nowhere. The gate can cost a FAIL
  a SKIP and can manufacture no clean bill of health;
  `test_the_route_gate_never_resolves_the_action_premise_to_false` states that
  generatively, with a two-row reachability control under it.
- **What counts as evidence:** a category the client carries (qBittorrent keeps
  only one somebody created, and a `Default` one counts for the *global*,
  because that is the setting deciding for it); a category an arr files into,
  including the post-import category it re-labels to and one the client does not
  list yet; and, for the uncategorised route alone, an arr whose download client
  names no category at all.
- **The sentence does the work the verdict used to.** The SKIP names the same
  setting the FAIL did and says which half is missing: "the global share-limit
  action frees no slot, and no collected arr files into this client without a
  category — lintarr reads no torrent list, so whether any torrent takes that
  route could not be established". An unreadable category action on the same
  stack keeps #61's generic sentence beside it rather than losing it.
- **Measured end to end**, four scenarios over real HTTP against
  `docs/83-stub-stack.py`: one verdict moves (FAIL -> SKIP), the same stack with
  Sonarr's category field blank stays a FAIL, #61's super-seeding-category FAIL
  is untouched, and the measured homelab shape PASSes as before — so nothing on
  homelab changes. `docs/83-the-global-route-needs-evidence.md` is the
  transcript; `docs/83-mutation-round.py` the nine-mutant round beside it.
- **Shape:** `clients_that_are` and `is_this_client` now take the client's
  *kind* instead of the `ClientInstance` it came off, since that and the save
  paths are all they read — which is what let `queue_liveness.check` keep its
  `QbtInstance` signature and this change stay off 190 call sites. `KIND` is
  declared once in `collect.py`.
- **Left open on purpose:** the torrent list is still unread. `GET
  /api/v2/torrents/info` would settle the global route on the evidence an
  operator would use, but it is a new collection surface and a
  snapshot-in-time answer — a hand-add tomorrow wedges a client it would have
  PASSed today — so this stops at SKIP. A failed arr contributes no routes, so
  such a stack can SKIP where it would have FAILed; `queue-liveness` still
  needs no `arr_dependent` entry, because a PASS rests on qBittorrent's own
  actions alone.

## #70: the deep-JSON test no longer raises on 3.14.10

- **The symptom:** on a clean `main` at 4623438 under CPython 3.14.10, the
  whole pre-push battery is red on one test. `collect/http.py`'s `get_json`
  catches `RecursionError` beside `ValueError`, and the test provoked it with a
  body nested 20,000 deep.
- **Why it broke:** the depth a CPython can parse is not a constant. Measured,
  default recursion limit 1000 on both: **3.13.7 raises at 20,000**; **3.14.10
  parses 20,000** and raises at 100,000. The guard was never wrong — the
  *provocation* was interpreter-dependent.
- **The fix is test-only.** Nothing in `src/` changed. A
  `_RecursionErrorOnDecode(httpx.Response)` subclass raises from `.json()`
  directly, so the `except` arm is reached on any interpreter at any recursion
  limit; a second test keeps a real 200,000-deep body and asserts only the
  version-independent property (returns a value **or** raises `ServiceError`,
  never `RecursionError`), asserting in both branches.
- **Mutation round** (whole suite, both interpreters, control between every
  mutant): dropping `RecursionError` from the `except` kills the named test on
  3.13.7 and 3.14.10 alike; the mirror mutant dropping `ValueError` is killed
  only by the *other* tests, so the new pair is specific to its arm. Receipts
  in `docs/70-recursion-error-provocation.md`.
- **Left alone on purpose:** CI still pins `python-version: "3.13"` /
  `UV_PYTHON: "3.13"`. Testing 3.14 in CI is a separate decision for Tom, and
  the walkthrough shows the suite green on both so the matrix is cheap if he
  wants it.

## `orphan-inevitability`: does anything remove finished downloads?

- **What it catches:** a seed limit can fire for an arr's torrents, but no
  configured setting removes their files. `remove-keeps-files`: the
  share-limit action is "Remove" (keep files). `nothing-reclaims`: Stop
  without the arr removing it, or super seeding / `Default`.
- **Verified arr behaviour** (Sonarr source, 2026-11-19): the arr removes a
  torrent only when it is stopped *and* has reached a torrent-level or global
  limit, never a category limit; a post-import category hides the torrent from
  the arr; Sonarr v4 season packs use `seasonPackSeedTime` only (unset defers,
  never falls back to `seedTime`).
- **A qBittorrent backend check**, not shared: it reuses `queue_liveness`'s
  share-limit helpers through `clients/qbittorrent/share_limits.py`.
  `Backend.arr_dependent` now tells `run.py` which checks SKIP when an arr
  failed, so `run.py` names no check.
- **Live, strict, homelab, at 414494c and again at 7e78c92 (final check
  logic, 2026-11-19 20:23 UTC):** exit 0, `orphan-inevitability` PASS,
  "qBittorrent removes files at the limit" for both arrs (action
  RemoveWithContent, ratio 1.5 and 14 days).
- **Known limits:** indexer `downloadClientId` pinning; qBittorrent's parent
  category fallback; older arrs not knowing `stoppedUP`; Sonarr v5's
  season-pack ratio/goal toggle; Cleanuparr-reliant stacks FAIL until
  suppression exists. No size is reported (runtime state).
- **Follow-ups** live in the issue tracker, not in this file:
  `gh issue list --repo tclancy/lintarr`. The #59-#68 batch filed 2026-11-19
  has landed (#61's issue is still open, though its fix merged in
  lintarr#74), and the share-limit actions are now conformance-tested
  (lintarr#62, below). `seed-goal-conflict` (informational) is the one
  roadmap check left, and has no issue yet.

## #62: the share-limit actions are measured, not assumed

- **What it adds:** `tests/conformance/test_share_limit_actions.py`, 16
  container items in the nightly, pinning what each `ShareLimitAction` does to
  the torrent *and* to its files. The table lives in
  `tests/conformance/firing.py` (`FATES`) and the check's `ACTION_BY_NAME` is
  asserted against it, so an action nobody measured cannot be mapped silently.
- **Measured 2026-11-21** (`docs/measurements/2026-11-21-qbt-share-limit-actions.md`,
  reproduce with `uv run python tools/probe_qbt_share_limits.py`): Stop (0)
  leaves the torrent `stoppedUP` with its files; Remove (1) drops the torrent
  and **keeps** them (the orphan `remove-keeps-files` is about);
  RemoveWithContent (3) takes both; EnableSuperSeeding (2) leaves it seeding
  with `super_seeding` on. A category's action overrides the global — each of
  the four measured under two contradicting globals — and a `Default` category
  takes whichever fate the global names.
- **Why the harness writes `categories.json`:** qBittorrent 5.2.3's WebAPI
  cannot set a category's share-limit action (`createCategory` /
  `editCategory` read only the paths), so the category test pre-seeds
  `<config>/qBittorrent/categories.json` before the container starts.
  `start_qbt` gained an optional `/config` mount for it.
- **One spec correction:** the *global* `max_ratio_act` can never read back
  `Default`. Set to `-1` it reads back `0`, because qBittorrent coerces the
  stored global to Stop (`sessionimpl.cpp:554-555`). The check's `-1` arm is
  unreachable from this input rather than wrong; the spec's Inputs table said
  "`-1` Default is observable" and now says otherwise.
- **Local gate 2026-11-21:** non-container suite 2853 passed; the 16 new items
  passed in 88.6 s on their own; the whole nightly ran 56 items in 21 min 12 s
  with one failure, `test_uploading_seeders[U0-off]`, the documented macOS
  bring-up flake (classified `harness-error`), which passed on its own in
  144.9 s.
- **Re-measured after merging main (e3383d3), 2026-11-21:** non-container
  suite 2931 passed; the 16 new items passed in 89.7 s on their own; the whole
  nightly ran 56 items, all passing, in 1352 s = 22 min 32 s (79 s slower than
  the run the workflow comment quotes; the 35 min step timeout is unchanged).
  The `Remove` row mutated to "deletes its files" fails both the global and
  the category `Remove` case on `file_exists`. Not measured: the `/config`
  bind mount on the Linux CI runner — the first nightly after merge is that
  test. Not pushed; no PR yet.

### #63: the Stop + Remove Completed PASS line

- **The symptom:** `_stop_with_arr_removal` reached its PASS by asking
  `can_fire_unrecognised`, which is False for *two* different stacks — one
  where a limit fires and the arr recognises it, and one where no limit can
  fire at all. Both printed "qBittorrent stops at the limit and the arr
  removes completed downloads", so the second claimed a stop that cannot
  happen. The verdict was always right; only the sentence was wrong.
- **The fix:** a new `_arr_reclaims` asks `can_fire` once more and, when it is
  False, reuses the existing "no limit can fire; seeding is unlimited" line
  (the spec already listed it as a PASS detail). `can_fire` unknown keeps the
  stop line: a limit may fire, and if one does the arr removes it.
- **Pinned both ways:** a test per reason, and two mutants (fix removed; guard
  widened to `is not None`) each leave the suite red. Receipts in
  `docs/63-pass-detail-no-limit-fires.md`, which also renders both stacks
  through the CLI's own `_render_findings`.
- **No live run:** the homelab's action is RemoveWithContent, which settles
  every pair before this line is reachable, so its PASS detail is unchanged.

## `hardlink-futility`: the first shared check

- **What it catches:** an arr with hardlinks on, whose download folder and
  library folder sit on different mounts *in the arr's own container*. Every
  "hardlink" import is then silently a full copy.
- **Why it can run from the host:** Sonarr/Radarr's `GET /api/v3/diskspace`
  lists the arr's own mount points (homelab: `/`, `/config`, `/data`), which
  catches the two-bind-mounts-one-disk case that host `stat`/`os.link()` cannot
  see. The original design's free-space cross-check and host link probe are
  dropped (spec, "What changed").
- **First neutral client fact:** `ClientFacts.save_paths` (category -> save
  dir, `""` = uncategorised), populated by qBittorrent and the test fake.
- **Axiom pinned nightly:** `tests/conformance/test_hardlink_exdev.py`
  (`link(2)` across bind mounts is `EXDEV`; within one it succeeds). Fails,
  not skips, without Docker in CI.
- **Live, strict, from a throwaway checkout on homelab:** at 7c0573f
  (2026-11-19 ~18:42 UTC) every new fact read `Known`; at 07a7413
  (2026-11-19 19:00 UTC, the final check logic) `check --json` exit 0, both
  checks PASS, detail "downloads and library folders share a mount for
  radarr[movies], sonarr[tv]".
- **Known limits:** mergerfs/btrfs-subvolume links inside one mount are not
  detected; two same-kind clients sharing a category name can make the wrong
  one claim an arr (a `Check` sees one instance; disambiguating needs a wider
  signature).
- **Merged** as lintarr#57 and deployed 2026-11-19.

## Conformance nightly: alert proven

- **R9** (no token): run 43639901533 failed on the drill disagreement and the
  alert step failed loudly with "NTFY_TOKEN secret is not set".
- **R8** (token set): run 43664824051 failed on the drill disagreement and ntfy
  accepted "lintarr conformance: disagreement" on `homelab-alerts`; Tom
  confirmed it arrived on his phone.
- **Plain run** 43666053096: green, 33 passed in 12m24s, alert step skipped.
- Lesson: `gh secret set NAME` run through Claude Code's `!` has no TTY, reads
  an empty stdin and stores `""` without complaint (run 43663689254). The
  secret list then shows a fresh `updatedAt`, which proves nothing. An empty
  secret logs as `NAME: ` where a real one logs `NAME: ***`. Set secrets from a
  real terminal.

## What lintarr is, and why

A sidecar that reads the live configuration of an arr stack and proves, **from
configuration alone**, whether the settings can coexist.

It exists because of a real incident on homelab: qBittorrent had
`max_active_torrents = 5` with share limits disabled. Seeding torrents count
against that limit, so once five torrents completed they held every slot
permanently. Fifty-two torrents, zero active downloads, zero kB/s, **no error
anywhere**, for weeks. Every individual setting was legal; the combination was
not.

Every peer tool (Cleanuparr, Decluttarr, Maintainerr, Sanitarr) reacts to
observed runtime state, so by construction they engage only after the damage.
Recyclarr writes config but never checks it. The gap is static cross-service
consistency.

## Where it stands

- **Collect (P0a) and `queue-liveness` (P0b) are done.** `lintarr check` exits
  0/1/2/3 (PASS / FAIL / ERROR / SKIP-or-N/A under `--strict`). See
  `src/lintarr/outcomes.py`.
- **Deployed** per `docs/superpowers/specs/2026-10-05-deploy-scope.md`:
  - `lintarr.timer` fires `lintarr.service` at :17 each hour.
  - `--state-file` (`src/lintarr/edge.py`) means a problem pages once through
    homelab's `unit-failure-alert-user@`, not every hour. That handler
    (`/usr/local/bin/unit-failure-alert.sh`) pushes to ntfy topic
    **`homelab-alerts`**, and escalates a repeating failure as `urgent` with a
    copy to `claude`.
  - Units and env live in homelab `roles/native-apps` (homelab#542).
  - Sonarr/Radarr keys are read from each app's `config.xml` at deploy time.
- **Operate it:** `itguy deploy lintarr`, `itguy logs lintarr --level info`.
  `itguy restart lintarr` exits 1 by design, because nothing long-running
  exists.
- **Alert path proven end to end** (2026-10-07). A drop-in pointed
  SONARR_URL (now `ARR_URL`) at a dead port. The run ERRORed with exit 2, OnFailure= fired,
  and the ntfy arrived. Reverting returned it to PASS.
- The former blockers are gone:
  - The qBittorrent password is vaulted (homelab#190).
  - The orphan-credential guard is a usage error (#3).
  - The homelab#393 fixture is in `tests/fixtures/homelab.py`.

## Review gate

- **Provisioned 2026-11-12 (UTC).** `CLAUDE_CODE_OAUTH_TOKEN` was set via
  `metaframework/scripts/sync-claude-review-secret.sh`; the Claude GitHub App
  is installed account-wide. `claude-code-review.yml` now reviews for real and
  `require-review.yml` should go green once a review exists for the head.
- Still a soft signal: no ruleset requires the status (`rulesets` is `[]`).
- Re-check fleet-wide with `sync-claude-review-secret.sh --check`.

## Open items

- **P2 slice 2 result (2026-11-16, merged to `main` 2026-11-17; Linux run
  43998520392 green, 21m17s).** Measured in
  `docs/measurements/2026-11-16-qbt-uploading-seeders.md`; all four scenarios
  agreed 3 of 3 and every one is **yield**. Count tuples (before -> after) are
  as the measurements doc defines them:
  U0-off (idle control) and U1-off/U1-on (uploading, exemption off/on)
  `(0,0,3,0,0)->(1,0,2,1,0)`; W-off (`_WEDGED`'s 3/3/5)
  `(0,0,3,2,0)->(3,0,2,3,0)`. Uploading seeders yield `max_active_torrents`
  slots exactly as idle ones do, the slow exemption made no difference, and
  `_WEDGED`'s limits do not wedge through seeders on 5.2.3. The nightly now
  runs 56 items, ~21 min measured locally (38 items when this was written;
  worst case with retries ~33 min vs the 35 min step timeout). **Watch item:** a `missingFiles` on the first
  seeder add was seen twice in ~60 adds, both after a fresh pair (macOS Docker, cause unconfirmed); seeder data is now
  fsynced before the add and the one retry absorbs a single hit.
  Decided (Tom, 2026-11-17): leave the `_WEDGED` pin as it is. Still open: the `_WEDGED` pin (`tests/test_check_cli.py`, exit
  1) rests on a config that does not wedge through seeders on 5.2.3, so #393's
  wedge needs another mechanism (leading candidate: stalled dead-swarm
  downloads, item 3e). And the F1/F3 change: the predicate premise,
  `simulate()` and `trace()` must change together, keeping R3 (`trace()` agrees with `simulate()`, tests/model/test_queue_trace.py:89).
- **F1 (P2 differential, 2026-11-13; extended 2026-11-16).** `trace()` rule 1 and the predicate's
  absorbing-state claim ("seeders never release slots", `queue_liveness.py:9`)
  are believed wrong for idle seeders on qBittorrent 5.2.3: with
  `max_active_torrents` full of seeders, new downloads start and seeders yield
  their slots (`queuedUP`). Seeders still count against the limit. Known in
  scenarios 1-wedged-slow-off, 1b-*-slow-off and 7-*-slow-off
  (`tests/conformance/known.py`). It leaves spec Goal 4 (a live test that a
  seeder blocks a download) unmet; #393's wedge needs a mechanism F1 did not
  reproduce (see the measurements doc). Slice 2 extends F1 to actively
  uploading seeders: they yield slots too (U1), so the absorbing-state claim is
  wrong for them as well.
- **F2 (P2 differential, 2026-11-13).** `trace()` rule 2 (`max_active_uploads`
  is not consulted, `seeding_queued` is always 0) is wrong: the upload limit
  queues seeders (`queuedUP`) when the slow exemption is off. Known in
  1-wedged-slow-off.
  It also contradicts the **shipped predicate**, not only `trace()`. The
  predicate FAILs the `_WEDGED` fixture (3/3/5, exemption off) and
  `tests/test_check_cli.py` pins exit 1 on it. On 5.2.3 that fixture does not
  wedge: in measurement item 4 (ul=3, tot=5) two seeders sit `queuedUP` and the
  three downloads start. The predicate's own docstring already says why that
  must be so: "a seeder that cannot get one does not hold a download back"
  (`_no_slot_for_a_first_download`, `queue_liveness.py:483-484`). With ul=3 only
  three seeders are active, so five seeders cannot hold five torrent slots. The
  module's caveat that the wedge axiom "has never been validated against a
  running qBittorrent" (`queue_liveness.py:80-85`) is stale: it has now been
  measured, and on this build it does not hold for idle seeders. `src/` was not
  changed in P2 slice 1 (R7), so the fixture and its exit-1 pin stand until Tom
  decides what the FAIL should rest on.
- **F3 (P2 differential, 2026-11-13).** `trace()` rule 3 is wrong:
  `dont_count_slow_torrents` frees `max_active_downloads` (and, observed in
  1-wedged-slow-on, the upload limit) but NOT `max_active_torrents`. Known in
  1-wedged-slow-on, 1b-*-slow-on and 7-*-slow-on. The shipped predicate's
  slow-exemption premise (`qbt.slow_exempt_off`, `queue_liveness.py:1042`)
  treats the exemption as rescuing a full `max_active_torrents`. That is a false
  PASS for **seeder absorption** only if some seeder wedge exists, and F1 says
  idle seeders do not produce one. Actively uploading seeders are not "slow", so
  the exemption would not free their slots, so if they could wedge the predicate
  would PASS that config wrongly, independently of F3. Slice 2 measured it: the seeder false-PASS route was **not observed**
  (uploading seeders yield, U1-off/U1-on, W-off). A different route is real and
  separate: measurement item 3e, a stalled **download** holding
  `max_active_torrents=1` with the exemption on, keeps the next download
  `queuedDL` for the 120 s watched. The predicate does not model that route at
  all, and no differential scenario reproduces it yet.
- **The registry records joint effects (blind spot).** Every Known entry that F2
  or F3 explains also carries F1, so fixing F2 or F3 alone in `trace()` makes no
  entry stale and turns nothing red. Fixing F1 alone does stale the F1-only
  entries (1b-*-slow-off, and 7-*-slow-off if the fix models the step-2 resume).
  "Model fixed, so the stale entry pages" holds only when every finding behind a
  scenario is fixed together. Relatedly, mutating
  rule 1, and the F3-shaped rule-3 change ("the exemption frees downloads but
  not total"), both survive: every scenario that depends on them is Known, so
  the live differential cannot yet tell the right rule from the wrong one (R4
  partial; spec Goal 4 unmet).
- **The nightly is silent when no run fails.** It pages only when a run exists
  and fails. Three cases page nobody: GitHub auto-disables scheduled workflows on
  a public repo after 60 days without repo activity; scheduled runs can be
  dropped or delayed; and a revoked or empty `NTFY_TOKEN` turns the alert step
  red, but nobody hears it.
  **Accepted gap** (Tom, 2026-11-14): no dead-man's switch. If the nightly
  matters later, the fix is a homelab timer that pages when the last successful
  conformance run is over 36 h old.

- **Known limits of edge-triggering:** a config/usage error exits 2 before
  state is read, so it pages every run. There's also no periodic re-page for a
  long-lived problem.

The systemd state-dir quirk recorded here earlier is fixed: the unit uses
`StateDirectory=lintarr-state`, a real 0700 dir holding `state.json`, and the
old `~/.local/state/lintarr` symlink is gone (checked on the box 2026-11-12).

## The dogfooding asset nobody should lose

**homelab#393 records the exact broken qBittorrent values** from the original
incident — the documented-vs-found table. Since the live stack has since been
*repaired*, that issue is now the only surviving record of the known-positive
case.

That makes it the acceptance fixture for `queue-liveness`:

- the **repaired** live stack must report PASS
- the values recorded in homelab#393 must report FAIL

Done: the table is in `tests/fixtures/homelab.py` (wedged and repaired), and
`tests/test_check_cli.py` pins exit 1 / exit 0 against it. On 2026-10-07 the
repaired live stack also PASSed for real.

## P0b: done

Per `docs/superpowers/specs/2026-08-26-lintarr-design.md`, all present:

- the premise combinator (`invariants/combinator.py`)
- `queue-liveness` over the three-limit queue model (`clients/qbittorrent/queue_liveness.py`)
- the state-machine simulator (`tests/model/queue.py`)
- the five-outcome lattice and exit codes (`outcomes.py`)

Next: pick the next spec phase. The design doc's Runtime section (webhook,
HTTP API, SQLite history) and the P3 invariants remain.

**Known gap carried forward:** the simulator validates that the closed form was
*derived* correctly. It cannot catch a *wrong model* — a sweep over the
predicate's own parameters cannot discover a parameter the predicate is
missing. P2's container differential now exists (P2 slice 1, branch
`claude/p2-differential`) and has done exactly that: it found F1-F3, and each
bears on the shipped predicate's assumptions, not only on `trace()`. What it found, and what it still cannot
distinguish, is in Open items above.

## Hard-won lessons from the P0a build

Recorded because they cost real review cycles:

1. **Running the tool against the real stack found what four code reviews
   missed.** Sonarr indexers have no `enable` key; the adapter defaulted it to
   `False` and reported all four enabled indexers as disabled. Reviews read
   code; only live data reveals what an API actually returns.
2. **Seed criteria live on `/api/v3/indexer`, not `/api/v3/downloadclient`.**
   The download client carries no seed fields at all.
3. **Sonarr omits the `value` key entirely** for unset seed criteria — it does
   not send `"value": null`. Anything using `.get("value")` fabricates a null.
4. **Three separate tests passed while proving nothing**, including the one
   carrying the read-only safety claim. Mutation-test every guard: reintroduce
   the defect, watch the test fail, restore.

5. **Probe that an estate-wide guard actually sees the new thing.** The
   homelab deploy relied on generic guards (syslog identifier, OnFailure,
   OnCalendar). Each one was confirmed by breaking the property in lintarr's
   templates and watching it go red. "The suite passes" alone would have
   proved nothing about lintarr.
6. **Read the box after a deploy, not just the recap.** `failed=0` hid the
   systemd state-dir symlink. Only the journal showed it.

## Repo notes

- Remote `origin` is `git@github.com:tclancy/lintarr` (public). Work lands
  through PRs; run `uv run pre-commit install -f` once per clone, **and**
  re-run it in any clone armed before #45 added `default_install_hook_types`
  — until it is re-run, that clone's pre-push battery is still inert. The
  `-f` matters on a machine whose git `init.templateDir` ships a `pre-push`
  hook (#45). A clone without the hook let an E501 reach `main` (#36).
- MIT licensed. Python 3.13, uv, hatchling, src layout, click, httpx, pytest.
- Hypothesis is a declared dev dependency and is now used: `tests/strategies.py`
  holds the fact/snapshot strategies and `tests/test_properties.py` the spec's
  four properties (issue #6). Two of the spec's four are written differently
  from its wording and say why in their docstrings — "never PASS with an
  unknown required fact" is false for the three `arr.*` needs by design, and
  "premises are a subset of declared needs" is not checkable while a premise
  label is a derived name with no published mapping back to a need.
- Reachability controls are not optional in that file: a control that builds
  its own input cannot vouch for a generator's. The first version of
  `test_the_strategies_still_generate_every_shape_they_claim` did exactly that,
  and narrowing `JUNK_VALUES` to booleans left all eighteen property tests
  green. Both halves now read `MALFORMED_SCALARS`.
