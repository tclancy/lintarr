"""Reaching a share limit frees a slot only if the action stops the torrent.

lintarr#32's second half, and the inverse of every other route in
`queue_liveness`: those say *no limit will ever be reached*, this says a limit
**is** reached and the torrent keeps its slot anyway. It is the one route that
can FAIL a stack whose share limits are all correctly configured, which is why
it was a false PASS rather than a false FAIL.

Measured from `release-5.2.4`. `processTorrentShareLimits` consults the action
*inside* `if (reached)`, after whichever of the three arms fired:

    if (reached) {
        const ShareLimitAction a = torrent->effectiveShareLimitAction();
        if      (a == Remove)             removeTorrent(KeepContent);
        else if (a == RemoveWithContent)  removeTorrent(RemoveContent);
        else if (a == Stop && !stopped)   torrent->stop();
        else if (a == EnableSuperSeeding && ...) torrent->setSuperSeeding(true);
    }

so the action defeats the ratio, seeding-time and inactive-seeding-time limits at
once. `effectiveShareLimitAction()` asks the torrent, then its category, then
the global, and Sonarr sets no per-torrent action — so the chain starts at the
category. `max_ratio_act` decides only for torrents whose category names no
action of its own; despite the name it is the global action for all three arms
and not the ratio arm's, which is historical.

**The category half is lintarr#61** and is the second block of tests below.
Reading `max_ratio_act` alone was a false PASS on a category set to
EnableSuperSeeding beside a draining global, and a FAIL that named no route on
the mirror case. The first block still drives the global-only truth table, and
the pin test crosses it with every way a category can decline to decide.

**Why an allow-list and not `!= 2`.** The dispatch above has four branches, so
`Default = -1` matches *none of them* and the torrent is left running exactly as
super seeding does. `Q_ASSERT(act != ShareLimitAction::Default)` guards the
setter and compiles out of release builds, and `appcontroller.cpp` publishes the
value through a bare `static_cast<int>`, so `-1` is observable over the API. A
denylist would read it as releasing and clear the conflict.
"""

import pytest

from lintarr.clients.qbittorrent.queue_liveness import (
    _RELEASING_ACTIONS,
    ACTION,
    _action_frees_no_slot,
    _ancestors,
    _arr_routes,
    check,
    effective_action,
)
from lintarr.facts import Unknown
from lintarr.models import ArrDownloadClient
from lintarr.outcomes import Outcome
from tests.fixtures.homelab import qbt_with
from tests.fixtures.homelab_paths import arr_with
from tests.invariants.test_queue_liveness import NO_GOALS, UNCATEGORISED_NO_GOALS
from tests.invariants.test_share_limit_override import SLOTS


def _frees_no_slot(qbt, arrs=NO_GOALS):
    """The route predicate, over the routes *arrs* are known to file into.

    `_action_frees_no_slot` takes the arr-side routes rather than the arrs
    themselves, because `_action_conflict` needs the same object twice — once
    for the premise and once for the sentence it prints.
    """
    return _action_frees_no_slot(qbt, _arr_routes(qbt, arrs))


#: Every value of `ShareLimitAction` from `sharelimits.h`, paired with whether it
#: frees the slot. Written out rather than derived from `_RELEASING_ACTIONS`: a
#: table derived from the thing under test asserts only that it agrees with
#: itself. `7` stands for a value a future release adds — it matches no dispatch
#: branch, so it frees nothing, which is the behaviour the allow-list exists for.
_ACTIONS = [
    pytest.param(0, True, id="Stop"),
    pytest.param(1, True, id="Remove"),
    pytest.param(3, True, id="RemoveWithContent"),
    pytest.param(2, False, id="EnableSuperSeeding"),
    pytest.param(-1, False, id="Default-matches-no-branch"),
    pytest.param(7, False, id="a-value-a-future-release-adds"),
]


@pytest.mark.parametrize(("act", "frees_a_slot"), _ACTIONS)
def test_only_a_stopping_or_removing_action_clears_the_conflict(act, frees_a_slot):
    """The whole truth table, on a stack every other route leaves at PASS.

    `SLOTS` on the repaired fixture means the globals are on and reachable and
    the inactive gate is off, so nothing here is about the limits.
    """
    finding = check(qbt_with(**SLOTS, max_ratio_act=act), NO_GOALS)
    if frees_a_slot:
        assert finding.outcome is Outcome.PASS, (
            f"action {act} stops or removes the torrent, so the slot frees; "
            f"got {finding.outcome}/{finding.conflict}"
        )
    else:
        assert finding.outcome is Outcome.FAIL, (
            f"action {act} leaves the torrent running, so the slot never frees; "
            f"got {finding.outcome}"
        )
        assert finding.conflict == ACTION


def test_the_allow_list_is_the_three_releasing_actions():
    """Pins the constant against the enum, so narrowing it fails here.

    The table above drives behaviour; this pins the mapping. Without it,
    `_RELEASING_ACTIONS` could be widened to include `2` and only the
    EnableSuperSeeding row would notice.
    """
    assert _RELEASING_ACTIONS == frozenset({0, 1, 3})


def test_an_unreadable_action_skips_rather_than_assuming_it_releases():
    """An action nobody read cannot settle whether a slot frees.

    The dangerous default is the optimistic one: assuming it releases turns this
    route off and reports a clean bill of health on a stack nobody measured.
    """
    finding = check(
        qbt_with(**SLOTS, max_ratio_act=Unknown("insufficient-permission", "max_ratio_act")),
        NO_GOALS,
    )
    assert finding.outcome is Outcome.SKIP
    assert "qbt.share_limit_action_frees_no_slot" in {p.label for p in finding.premises}


def test_a_non_integer_action_is_not_coerced():
    """A string or null action is a fact we do not have, not a zero."""
    for junk in ("2", None, True, 1.5):
        finding = check(qbt_with(**SLOTS, max_ratio_act=junk), NO_GOALS)
        assert finding.outcome is Outcome.SKIP, f"{junk!r} was coerced to a limit"


def test_the_action_route_does_not_require_the_inactive_gate_to_be_off():
    """The regression this route's premise set exists to prevent.

    If `ACTION` composed on `_deferring_slot_premises` it would inherit
    `qbt.no_global_inactive_seed_time` and go quiet on a stack whose inactive gate
    is ON — but with a non-releasing action, that gate firing releases nothing
    either. The wedge is real and must still be reported.
    """
    finding = check(
        qbt_with(**SLOTS, max_ratio_act=2, max_inactive_seeding_time_enabled=True),
        NO_GOALS,
    )
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert "qbt.no_global_inactive_seed_time" not in {p.label for p in finding.premises}


def test_an_existing_wedge_still_reports_its_own_conflict():
    """ACTION is ordered last, so no stack that already FAILed changes its verdict.

    homelab#393's configuration plus a non-releasing action satisfies both
    `SEEDING` and `ACTION`; the operator must still be told about the limits,
    because that is the remedy that was already correct.
    """
    wedge = SLOTS | {"max_ratio_enabled": False, "max_seeding_time_enabled": False}
    finding = check(qbt_with(**wedge, max_ratio_act=2), NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict != ACTION


# ---------------------------------------------------------------------------
# lintarr#61 — a category's own `share_limit_action` overrides the global.
# ---------------------------------------------------------------------------
#
# `effectiveShareLimitAction()` asks the torrent, then its category, then the
# global. qBittorrent 5.x categories carry `share_limit_action`, so the global
# decides only for torrents whose category names no action of its own. Reading
# `max_ratio_act` alone was therefore two bugs at once: a category set to
# EnableSuperSeeding beside a global Stop PASSed, and a FAIL on a global
# EnableSuperSeeding said nothing about the categories that override it.
#
# The wedge argument is unchanged and is what makes one route enough: seeders
# accumulate in `max_active_torrents` and never leave, so a single category
# whose torrents never release fills every slot however well the rest drain.


#: A category body carrying one action, under the name the homelab stack uses.
def _tv(action):
    return {"categories": {"tv": {"share_limit_action": action}}}


#: Every `share_limit_action` string qBittorrent's categories endpoint reports,
#: plus `Default`. Written out rather than read from `ACTION_BY_NAME` for the
#: reason `_ACTIONS` is: a table derived from the code agrees with itself.
_CATEGORY_DEFERS = [
    pytest.param({}, id="no-categories"),
    pytest.param({"categories": {"tv": {}}}, id="category-names-no-action"),
    pytest.param(_tv("Default"), id="category-action-Default"),
    pytest.param({"categories": {"tv": {"ratio_limit": -2}}}, id="category-with-other-keys"),
]


@pytest.mark.parametrize(("act", "frees_a_slot"), _ACTIONS)
@pytest.mark.parametrize("categories", _CATEGORY_DEFERS)
def test_a_category_that_names_no_action_still_follows_the_global(act, frees_a_slot, categories):
    """The pin. Every verdict the global alone used to decide is unchanged.

    Four ways a category can decline to decide — the map is empty, the key is
    absent, the value is the literal `Default`, or the category carries other
    keys and not this one — crossed with the whole action truth table. This is
    the half of lintarr#61 that must NOT move, and it is asserted against the
    same `_ACTIONS` table the global-only test drives, so the two cannot drift.
    """
    finding = check(qbt_with(**SLOTS, max_ratio_act=act, **categories), NO_GOALS)
    expected = Outcome.PASS if frees_a_slot else Outcome.FAIL
    assert finding.outcome is expected, (
        f"a category deferring to global action {act} changed the verdict; "
        f"got {finding.outcome}/{finding.conflict}"
    )


#: `(global action, category action) -> (verdict with a `tv` arr, verdict with
#: an uncategorised one)`, written out in full. Both axes are the enum, both
#: expectations are literals, and nothing here is computed from
#: `_RELEASING_ACTIONS` — the point is to state the cross-product rather than
#: to re-run the implementation's `or` and agree with it.
#:
#: Read the table as: FAIL unless both routes free a slot, **and** the route
#: that frees none is one a torrent is known to be on (lintarr#83). The second
#: column is the same stack with an arr whose download client names no
#: category, which is the evidence that puts torrents on the global route — so
#: it holds the pre-#83 verdict on every row, and the nine rows where the two
#: columns differ are exactly what the gate cost.
_MATRIX = {
    # global Stop — drains, so only the category can wedge it.
    (0, "Stop"): (Outcome.PASS, Outcome.PASS),
    (0, "Remove"): (Outcome.PASS, Outcome.PASS),
    (0, "RemoveWithContent"): (Outcome.PASS, Outcome.PASS),
    (0, "EnableSuperSeeding"): (Outcome.FAIL, Outcome.FAIL),
    # global Remove — the same shape.
    (1, "Stop"): (Outcome.PASS, Outcome.PASS),
    (1, "Remove"): (Outcome.PASS, Outcome.PASS),
    (1, "RemoveWithContent"): (Outcome.PASS, Outcome.PASS),
    (1, "EnableSuperSeeding"): (Outcome.FAIL, Outcome.FAIL),
    # global RemoveWithContent — the repaired homelab stack's own value.
    (3, "Stop"): (Outcome.PASS, Outcome.PASS),
    (3, "Remove"): (Outcome.PASS, Outcome.PASS),
    (3, "RemoveWithContent"): (Outcome.PASS, Outcome.PASS),
    (3, "EnableSuperSeeding"): (Outcome.FAIL, Outcome.FAIL),
    # global EnableSuperSeeding — uncategorised torrents never release, so a
    # releasing category cannot clear it. With `tv` the only route an arr files
    # into, whether any torrent is uncategorised is unread, so the wedge is
    # unproved rather than disproved: SKIP, and FAIL as soon as an arr files
    # without a category. The finding's detail says which it is either way.
    (2, "Stop"): (Outcome.SKIP, Outcome.FAIL),
    (2, "Remove"): (Outcome.SKIP, Outcome.FAIL),
    (2, "RemoveWithContent"): (Outcome.SKIP, Outcome.FAIL),
    (2, "EnableSuperSeeding"): (Outcome.FAIL, Outcome.FAIL),
    # global Default — matches no dispatch branch, so it behaves as above.
    (-1, "Stop"): (Outcome.SKIP, Outcome.FAIL),
    (-1, "Remove"): (Outcome.SKIP, Outcome.FAIL),
    (-1, "RemoveWithContent"): (Outcome.SKIP, Outcome.FAIL),
    (-1, "EnableSuperSeeding"): (Outcome.FAIL, Outcome.FAIL),
    # global 7 — a value a future release adds, likewise.
    (7, "Stop"): (Outcome.SKIP, Outcome.FAIL),
    (7, "Remove"): (Outcome.SKIP, Outcome.FAIL),
    (7, "RemoveWithContent"): (Outcome.SKIP, Outcome.FAIL),
    (7, "EnableSuperSeeding"): (Outcome.FAIL, Outcome.FAIL),
}


@pytest.mark.parametrize(("pair", "expected"), sorted(_MATRIX.items(), key=repr), ids=repr)
def test_the_global_and_the_category_action_cross_product(pair, expected):
    """Every (global, category) pair, stated rather than derived.

    The arr files into `tv`, so `tv` is the one route with a torrent known to
    be on it and the global route's population is unread.
    """
    act, name = pair
    finding = check(qbt_with(**SLOTS, max_ratio_act=act, **_tv(name)), NO_GOALS)
    assert finding.outcome is expected[0], f"global {act} with category tv {name}"
    if expected[0] is not Outcome.PASS:
        assert finding.conflict == ACTION


@pytest.mark.parametrize(("pair", "expected"), sorted(_MATRIX.items(), key=repr), ids=repr)
def test_the_cross_product_is_unchanged_when_an_arr_files_uncategorised(pair, expected):
    """The second column: every pre-lintarr#83 verdict, bought back by evidence.

    One arr whose download client names no category is all it takes, and it is
    the ordinary configuration for a stack that never set one. So the gate is
    not a weaker check on stacks where the global route is used — it is the same
    check, declining to assert the route is used where nothing says so.
    """
    act, name = pair
    finding = check(qbt_with(**SLOTS, max_ratio_act=act, **_tv(name)), UNCATEGORISED_NO_GOALS)
    assert finding.outcome is expected[1], f"global {act} with category tv {name}"
    if expected[1] is Outcome.FAIL:
        assert finding.conflict == ACTION


def test_the_matrix_reaches_every_verdict():
    """Reachability control: a table of one outcome would prove nothing.

    Both columns are checked, because a table whose second column never
    disagreed with the first would make the test above a copy of its neighbour.
    """
    assert {o for pair in _MATRIX.values() for o in pair} == {
        Outcome.PASS,
        Outcome.SKIP,
        Outcome.FAIL,
    }
    assert [p for p, o in _MATRIX.items() if o[0] is not o[1]], "the two columns never differ"


def test_a_super_seeding_category_wedges_a_stack_the_global_drains():
    """lintarr#61's first scenario, and the false PASS it names.

    Global Stop with category `tv` on EnableSuperSeeding. Every torrent `tv`
    holds keeps its slot at the limit, so they accumulate until
    `max_active_torrents` is gone — exactly homelab#393's shape, arriving
    through the one setting the ACTION route did not read.
    """
    finding = check(qbt_with(**SLOTS, max_ratio_act=0, **_tv("EnableSuperSeeding")), NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert finding.detail == "the share-limit action frees no slot for category tv"


def test_a_stopping_category_leaves_a_super_seeding_global_unproved():
    """lintarr#83, and the verdict it moved: FAIL to SKIP, never to PASS.

    Global EnableSuperSeeding with the one category the arr files into set to
    Stop. A torrent with no category would still never release its slot — but
    the arr puts its downloads in `tv`, and nothing lintarr reads says any
    torrent is uncategorised, so the wedge is unproved. It is equally
    undisproved: a hand-added torrent, Cleanuparr, or any app that is not a
    collected arr lands uncategorised, which is why this is a SKIP and not the
    clean bill of health lintarr#61 declined to give it.

    The detail is the whole point of the verdict. It names the setting to
    change, exactly as the FAIL did, and says which half is missing.
    """
    finding = check(qbt_with(**SLOTS, max_ratio_act=2, **_tv("Stop")), NO_GOALS)
    assert finding.outcome is Outcome.SKIP
    assert finding.conflict == ACTION
    assert {p.label for p in finding.premises} == {"qbt.share_limit_action_frees_no_slot"}
    assert finding.detail == (
        "the global share-limit action frees no slot, and no collected arr files into this "
        "client without a category — lintarr reads no torrent list, so whether any torrent "
        "takes that route could not be established"
    )


def test_an_unreadable_category_keeps_its_own_sentence_beside_the_global_one():
    """Two reasons the premise can be unknown, and the SKIP says both.

    `films` is a category whose action nobody could read, so lintarr#61's
    sentence is still owed; the global route is unproved for lintarr#83's
    reason as well. Replacing the first with the second would hide a category
    an operator has to go and look at.
    """
    categories = {
        "categories": {"tv": {"share_limit_action": "Stop"}, "films": {"share_limit_action": 5}}
    }
    finding = check(qbt_with(**SLOTS, max_ratio_act=2, **categories), NO_GOALS)
    assert finding.outcome is Outcome.SKIP
    assert finding.detail == (
        "required inputs could not be read; the global share-limit action frees no slot, "
        "and no collected arr files into this client without a category — lintarr reads no "
        "torrent list, so whether any torrent takes that route could not be established"
    )


def test_an_arr_that_files_uncategorised_proves_the_global_route():
    """The same stack, with the one fact that settles it, and the FAIL is back.

    A Sonarr download client whose category field is blank files into
    qBittorrent's default location with no category — so its torrents take the
    global route by configuration, and a global that frees no slot wedges the
    client. The sentence is the one lintarr#61 wrote for this case.
    """
    finding = check(qbt_with(**SLOTS, max_ratio_act=2, **_tv("Stop")), UNCATEGORISED_NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert finding.detail == (
        "the share-limit action frees no slot for uncategorised torrents and "
        "every category that defers to the global"
    )


def _files(category, imported="", clients=None):
    """The homelab arr, filing through *category* and re-labelling to *imported*.

    *clients* overrides the whole download-clients fact, for the case where it
    could not be read at all.
    """
    d = ArrDownloadClient(
        name="qBittorrent",
        implementation="QBittorrent",
        enabled=True,
        host="gluetun",
        category=category,
        remove_completed=False,
        imported_category=imported,
    )
    return (arr_with(NO_GOALS[0], download_clients=clients or (d,)),)


def test_the_gate_reads_the_post_import_category_as_a_route_too():
    """A re-labelled torrent seeds under the imported category and holds its slot there.

    `tvImportedCategory` is a route of its own. The category it names is one
    qBittorrent does not list — which is the shape where it has to be read,
    since a category the client carries would count on its own — so it resolves
    to the global, and a global that frees no slot wedges the torrents sitting
    in it. Reading `category` alone leaves that same stack a SKIP, which the
    second half asserts: the only thing varying between the two is whether the
    arr re-labels.
    """
    categories = {"categories": {"tv": {"share_limit_action": "Stop"}}}
    wedged = qbt_with(**SLOTS, max_ratio_act=2, **categories)
    finding = check(wedged, _files("tv", imported="done"))
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert finding.detail == (
        "the share-limit action frees no slot for uncategorised torrents and "
        "every category that defers to the global"
    )
    assert check(wedged, _files("tv")).outcome is Outcome.SKIP


def test_an_arr_whose_download_clients_are_unreadable_is_not_evidence():
    """A gap is a gap in both directions, and reading it as evidence is the easy slip.

    The arr is there and its download clients are not readable, so which routes
    it files into is unknown — including whether it files without a category.
    Counting that as "yes, something is uncategorised" would turn every
    unreadable arr into a FAIL on a stack nothing was read about, which is the
    mirror of the false PASS this gate refuses.
    """
    categories = {"categories": {"tv": {"share_limit_action": "Stop"}}}
    unreadable = _files("tv", clients=Unknown("insufficient-permission", "clients"))
    finding = check(qbt_with(**SLOTS, max_ratio_act=2, **categories), unreadable)
    assert finding.outcome is Outcome.SKIP
    assert finding.conflict == ACTION
    assert _frees_no_slot(qbt_with(**SLOTS, max_ratio_act=2, **categories), unreadable) is None


def test_both_routes_are_named_when_both_free_no_slot():
    """The detail is a list, not a first match: two settings need two changes.

    The arr files uncategorised here, so both routes are ones a torrent is
    known to take and the FAIL rests on both (lintarr#83).
    """
    finding = check(
        qbt_with(**SLOTS, max_ratio_act=2, **_tv("EnableSuperSeeding")), UNCATEGORISED_NO_GOALS
    )
    assert finding.outcome is Outcome.FAIL
    assert finding.detail == (
        "the share-limit action frees no slot for uncategorised torrents and "
        "every category that defers to the global, category tv"
    )


def test_a_route_nobody_is_known_to_be_on_is_not_named_on_a_FAIL():
    """The naming filter is the gated state, not the raw one (lintarr#83).

    Global EnableSuperSeeding beside a super-seeding `tv`, with the arr filing
    into `tv`: the FAIL is proved by `tv` alone, and the global route is in the
    same position it is in the SKIP above — it frees no slot, and nothing says
    a torrent is on it. Naming it here would send an operator to a second
    setting on evidence this run does not have, which is the same mistake
    `_setting_behind`'s settled-True filter was written to avoid.
    """
    finding = check(qbt_with(**SLOTS, max_ratio_act=2, **_tv("EnableSuperSeeding")), NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert finding.detail == "the share-limit action frees no slot for category tv"


def test_only_the_categories_that_wedge_are_named():
    """A category that drains must not be listed beside one that does not.

    The whole value of the sentence is that it sends an operator to the right
    setting; a list of every category would send them to all of them.
    """
    categories = {
        "categories": {
            "tv": {"share_limit_action": "Stop"},
            "films": {"share_limit_action": "EnableSuperSeeding"},
            "music": {"share_limit_action": "Default"},
        }
    }
    finding = check(qbt_with(**SLOTS, max_ratio_act=0, **categories), NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.detail == "the share-limit action frees no slot for category films"


def test_a_category_that_defers_is_not_named_beside_the_global_it_defers_to():
    """`Default` is the global's name here, not a second setting to go and change.

    The measured homelab stack has `tv` and `movies` both on `Default`, so
    naming every route that frees no slot listed all three for one wrong
    setting — and "category movies" reads as an accusation about a category
    configured exactly as intended.
    """
    categories = {
        "categories": {
            "tv": {"share_limit_action": "Default"},
            "movies": {"share_limit_action": "Default"},
        }
    }
    finding = check(qbt_with(**SLOTS, max_ratio_act=2, **categories), NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.detail == (
        "the share-limit action frees no slot for uncategorised torrents and "
        "every category that defers to the global"
    )


def test_an_unreadable_category_action_skips_rather_than_assuming_it_releases():
    """A category action nobody read cannot settle whether its torrents release.

    The same rule the global already followed, applied one level down. The
    global here is Stop, so the stack would PASS if this route were read
    optimistically — which is the shape that makes the assertion sharp.
    """
    for junk in (None, 5, True, ["Stop"]):
        finding = check(qbt_with(**SLOTS, max_ratio_act=0, **_tv(junk)), NO_GOALS)
        assert finding.outcome is Outcome.SKIP, f"{junk!r} as a category action was coerced"
        assert "qbt.share_limit_action_frees_no_slot" in {p.label for p in finding.premises}
        # And the sentence stays the general one: the global here *does* free a
        # slot, so lintarr#83's note about the global route would be false.
        assert finding.detail == "required inputs could not be read"


def test_an_action_name_this_release_does_not_know_is_unknown_not_a_release():
    """A name outside `ACTION_BY_NAME` is a value we failed to read.

    Deliberately NOT the reading the allow-list gives an unmapped *integer*. A
    number is a value we have, and the dispatch we measured has no branch for
    it, so it frees nothing — `_ACTIONS`' `7` row. A name is a value we could
    not map at all, and the branch it would match is one nobody has read. The
    safe answer differs between the two, so the code does too.
    """
    finding = check(qbt_with(**SLOTS, max_ratio_act=0, **_tv("Pause")), NO_GOALS)
    assert finding.outcome is Outcome.SKIP
    assert finding.conflict == ACTION


def test_a_settled_wedge_survives_an_unreadable_neighbouring_category():
    """Three-valued OR: one route that frees nothing settles it.

    The mirror of `_any_of`'s rule everywhere else in this file. A category we
    could not parse must not take back a wedge another category already proved.
    """
    categories = {
        "categories": {
            "tv": {"share_limit_action": "EnableSuperSeeding"},
            "films": {"share_limit_action": None},
        }
    }
    finding = check(qbt_with(**SLOTS, max_ratio_act=0, **categories), NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert finding.detail == "the share-limit action frees no slot for category tv"


@pytest.mark.parametrize(
    "unreadable",
    [Unknown("field-absent", "categories"), [], "categories"],
    ids=["never-read", "a-list", "a-string"],
)
def test_an_unreadable_category_map_leaves_the_action_premise_unknown(unreadable):
    """A map we could not read may hold a category that frees nothing.

    Asserted on the predicate and not on `check`, which is deliberate and not
    laziness: an unreadable category map also leaves `SEEDING`'s
    `qbt.no_category_limits` unknown, and `SEEDING` is earlier in `_worst_of`,
    so it is the SKIP that surfaces either way. The honest answer is still
    required of this route — the ordering that hides it is not this
    predicate's to rely on, and a mutation that resolved the unread map to
    "no extra routes" survived the whole suite until this test existed.

    The second half is the one that must stay settled: a global that frees
    nothing is a wedge however unreadable the map is — once something is known
    to be on the global route. That is the pre-#61 verdict with lintarr#83's
    evidence added, and the arr that files uncategorised is what supplies it.
    """
    assert _frees_no_slot(qbt_with(**SLOTS, max_ratio_act=0, categories=unreadable)) is None
    assert _frees_no_slot(qbt_with(**SLOTS, max_ratio_act=2, categories=unreadable)) is None
    assert (
        _frees_no_slot(
            qbt_with(**SLOTS, max_ratio_act=2, categories=unreadable), UNCATEGORISED_NO_GOALS
        )
        is True
    )


def test_an_unreadable_category_map_cannot_take_back_a_global_wedge():
    """A global that frees nothing is a FAIL whether or not the map was read.

    Pins the one branch of `_action_frees_no_slot` that an unreadable map
    reaches, and keeps the pre-lintarr#61 verdict on it: the global route is
    readable and settles the premise on its own — given an arr that files
    uncategorised, which is what lintarr#83 asks of every route before it
    counts. Without that arr the same stack SKIPs, and the assertion below says
    so rather than leaving the contrast to the reader.
    """
    unread = Unknown("field-absent", "categories")
    finding = check(qbt_with(**SLOTS, max_ratio_act=2, categories=unread), UNCATEGORISED_NO_GOALS)
    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert check(qbt_with(**SLOTS, max_ratio_act=2, categories=unread), NO_GOALS).outcome is (
        Outcome.SKIP
    )


def test_a_null_category_map_is_no_categories_for_the_action_route_too():
    """The exception `tests/test_properties.py` names, applied to this route.

    A null map is a client with no categories, so the global is the only route
    and a releasing one still PASSes. Reading it as unknown here would undo
    that exception by the back door.
    """
    assert (
        check(qbt_with(**SLOTS, max_ratio_act=0, categories=None), NO_GOALS).outcome is Outcome.PASS
    )


# ---------------------------------------------------------------------------
# lintarr#61 — a `Default` subcategory inherits its PARENT category's action.
# ---------------------------------------------------------------------------
#
# `categoryShareLimitAction()` recurses on the parent category name, so
# `Default` on a subcategory means "ask the category above me", and only a
# chain that names nothing anywhere reaches the global `max_ratio_act`. Reading
# the category map flat was therefore lintarr#61's false PASS one level down: a
# `Default` `tv/anime` under a super-seeding `tv` read as "takes the global",
# so a draining global cleared a route whose torrents never release a slot.
#
# Every row below is measured on the pinned 5.2.3 image rather than read off
# the source — docs/measurements/2026-12-05-qbt-subcategory-share-limit-action.md
# and tests/conformance/test_share_limit_actions.py, which pins the same cases
# against a real client. The four facts those runs establish:
#
#   1. a `Default` subcategory takes its parent's action, not the global's
#      (`tv/anime` super-seeded under a global Stop);
#   2. the nearest ancestor that names an action wins (`a/own/deep` was
#      stopped by `a/own`, not super-seeded by `a`);
#   3. the walk crosses `Default` levels (`a/b/c` reached `a`);
#   4. a chain that names nothing reaches the global (`music`, `orphan/x`).
#
# No preference gates it: 5.2.3 publishes no subcategory flag over the API
# (`setPreferences` ignored `use_subcategories` and it read back absent), and
# the inheritance happened anyway.


def _categories(actions):
    """A category map carrying one `share_limit_action` per category."""
    return {"categories": {name: {"share_limit_action": a} for name, a in actions.items()}}


#: `(global action, parent action, subcategory action) -> the action
#: qBittorrent applies to the subcategory`. Written out rather than computed:
#: the point is to state the chain's three outcomes — the child decides, else
#: the parent, else the global — not to re-run the implementation's walk and
#: agree with it. Both globals are in the table so no row can be the global's
#: value in disguise, and the two category axes are the actions whose fates are
#: furthest apart (`Stop` frees the slot, `EnableSuperSeeding` never does).
_INHERITANCE = {
    # The subcategory names its own action: nothing above it is consulted.
    (0, "Stop", "EnableSuperSeeding"): 2,
    (0, "EnableSuperSeeding", "Stop"): 0,
    (0, "Stop", "Stop"): 0,
    (0, "EnableSuperSeeding", "EnableSuperSeeding"): 2,
    (2, "Stop", "EnableSuperSeeding"): 2,
    (2, "EnableSuperSeeding", "Stop"): 0,
    (2, "Stop", "Stop"): 0,
    (2, "EnableSuperSeeding", "EnableSuperSeeding"): 2,
    # The subcategory defers: the parent decides, and the global never runs.
    (0, "Stop", "Default"): 0,
    (0, "EnableSuperSeeding", "Default"): 2,
    (2, "Stop", "Default"): 0,
    (2, "EnableSuperSeeding", "Default"): 2,
    # Nothing in the chain names an action: the global decides, as before.
    (0, "Default", "Default"): 0,
    (2, "Default", "Default"): 2,
    # The parent defers and the child does not: the child still decides.
    (0, "Default", "EnableSuperSeeding"): 2,
    (2, "Default", "Stop"): 0,
}


@pytest.mark.parametrize(("chain", "expected"), sorted(_INHERITANCE.items(), key=repr), ids=repr)
def test_a_subcategory_resolves_through_its_parent_then_the_global(chain, expected):
    """The whole chain, stated row by row."""
    act, parent, child = chain
    qbt = qbt_with(**SLOTS, max_ratio_act=act, **_categories({"tv": parent, "tv/anime": child}))

    assert effective_action(qbt, "tv/anime") == expected, (
        f"global {act}, category tv {parent}, subcategory tv/anime {child}"
    )


def test_the_inheritance_table_reaches_both_actions():
    """Reachability control: a table of one answer would prove nothing."""
    assert set(_INHERITANCE.values()) == {0, 2}


def test_the_nearest_ancestor_that_names_an_action_wins():
    """Measured: `a/own/deep` was stopped by `a/own`, not super-seeded by `a`.

    The grandparent must not reach past a parent that decides, which is the
    difference between walking up to the nearest action and walking up to the
    root.
    """
    qbt = qbt_with(
        **SLOTS,
        max_ratio_act=2,
        **_categories({"a": "EnableSuperSeeding", "a/own": "Stop", "a/own/deep": "Default"}),
    )

    assert effective_action(qbt, "a/own/deep") == 0


def test_the_walk_crosses_a_deferring_level():
    """Measured: `a/b/c` reached `a` through a `Default` `a/b`.

    A walk that stopped at the first parent would read `a/b`'s `Default` as the
    global and hand `a/b/c` a draining action on a stack where it super-seeds.
    """
    qbt = qbt_with(
        **SLOTS,
        max_ratio_act=0,
        **_categories({"a": "EnableSuperSeeding", "a/b": "Default", "a/b/c": "Default"}),
    )

    assert effective_action(qbt, "a/b/c") == 2


def test_a_chain_that_names_no_action_anywhere_still_reaches_the_global():
    """Measured: `orphan/x` under an absent `orphan` took the global's fate.

    qBittorrent materialises the missing parent as `Default`, so the walk ends
    at the global either way — the pre-lintarr#61 answer, which must not move.
    """
    qbt = qbt_with(**SLOTS, max_ratio_act=2, **_categories({"orphan/x": "Default"}))

    assert effective_action(qbt, "orphan/x") == 2


@pytest.mark.parametrize(
    ("category", "chain"),
    [
        ("", ()),
        ("tv", ("tv",)),
        ("tv/anime", ("tv/anime", "tv")),
        ("tv/anime/kids", ("tv/anime/kids", "tv/anime", "tv")),
    ],
    ids=repr,
)
def test_a_category_name_walks_up_one_segment_at_a_time(category, chain):
    """Nearest first, and an uncategorised torrent has nothing above it.

    Pins the order the walk depends on and the separator it splits on. A
    root-first chain would answer with the outermost action rather than the
    nearest, which is the row `test_the_nearest_ancestor_that_names_an_action_wins`
    measures.
    """
    assert _ancestors(category) == chain


def test_a_super_seeding_parent_wedges_its_deferring_subcategory():
    """The false PASS this half of lintarr#61 is about.

    Global Stop, `tv` on EnableSuperSeeding, and `tv/anime` deferring. Every
    torrent Sonarr files into `tv/anime` keeps its slot at the limit, so they
    accumulate until `max_active_torrents` is gone — homelab#393's shape, and
    reading the map flat PASSed it.
    """
    qbt = qbt_with(
        **SLOTS,
        max_ratio_act=0,
        **_categories({"tv": "EnableSuperSeeding", "tv/anime": "Default"}),
    )

    finding = check(qbt, NO_GOALS)

    assert finding.outcome is Outcome.FAIL
    assert finding.conflict == ACTION
    assert finding.detail == "the share-limit action frees no slot for category tv"


def test_every_subcategory_of_one_wedged_parent_names_one_setting():
    """Three routes, one setting to change, so one name in the sentence.

    The children are not the operator's to fix: they are set to `Default`
    exactly as intended, and `tv` is the whole remedy.
    """
    qbt = qbt_with(
        **SLOTS,
        max_ratio_act=0,
        **_categories({"tv": "EnableSuperSeeding", "tv/anime": "Default", "tv/kids": "Default"}),
    )

    finding = check(qbt, NO_GOALS)

    assert finding.outcome is Outcome.FAIL
    assert finding.detail == "the share-limit action frees no slot for category tv"


def test_a_wedged_subcategory_names_itself_and_not_its_parent():
    """The mirror: the subcategory decides, so it is the setting to change.

    `tv` defers to a global that drains, and only `tv/anime` wedges. Naming
    `tv` here would send an operator to a category that is configured exactly
    as intended.
    """
    qbt = qbt_with(
        **SLOTS,
        max_ratio_act=0,
        **_categories({"tv": "Default", "tv/anime": "EnableSuperSeeding"}),
    )

    finding = check(qbt, NO_GOALS)

    assert finding.outcome is Outcome.FAIL
    assert finding.detail == "the share-limit action frees no slot for category tv/anime"


def test_a_stopping_subcategory_does_not_rescue_its_super_seeding_parent():
    """A child that drains says nothing about the torrents its parent holds.

    `tv` still wedges on its own torrents, so the verdict stands and the
    sentence names `tv` alone — not the child that is already correct.
    """
    qbt = qbt_with(
        **SLOTS,
        max_ratio_act=0,
        **_categories({"tv": "EnableSuperSeeding", "tv/anime": "Stop"}),
    )

    finding = check(qbt, NO_GOALS)

    assert finding.outcome is Outcome.FAIL
    assert finding.detail == "the share-limit action frees no slot for category tv"


def test_an_unreadable_parent_action_does_not_fall_through_to_the_global():
    """A level nobody could read may name an action, so the chain is unknown.

    Deferring past it would answer from the global — a setting qBittorrent
    would never have consulted if that parent names an action of its own. The
    global here drains, so the optimistic reading is a PASS, which is what
    makes the assertion sharp.
    """
    categories = {"categories": {"tv": {"share_limit_action": None}, "tv/anime": {}}}
    qbt = qbt_with(**SLOTS, max_ratio_act=0, **categories)

    assert effective_action(qbt, "tv/anime") is None
    assert check(qbt, NO_GOALS).outcome is Outcome.SKIP


def test_an_unreadable_subcategory_action_does_not_inherit_a_draining_parent():
    """The same rule at the level below: unknown stops the walk where it is."""
    categories = {
        "categories": {"tv": {"share_limit_action": "Stop"}, "tv/anime": {"share_limit_action": 5}}
    }
    qbt = qbt_with(**SLOTS, max_ratio_act=0, **categories)

    assert effective_action(qbt, "tv/anime") is None
