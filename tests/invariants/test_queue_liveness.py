"""What queue-liveness must say about configurations we can name.

The first test is the one the project exists for. The rest fence it in: the
repaired configuration, the per-indexer escape hatch, and the two ways a
configuration can be undecidable rather than healthy.
"""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from lintarr.clients.qbittorrent.queue_liveness import (
    ACTION,
    MAX_REACHABLE_SEED_RATIO,
    _no_category_sets_its_own_limit,
    check,
)
from lintarr.facts import Known, Unknown
from lintarr.models import IndexerFacts
from lintarr.outcomes import Outcome
from tests.fixtures.homelab import qbt_with, repaired_qbt, wedged_qbt
from tests.fixtures.homelab_paths import arr_with, homelab_arr


def _fact(value):
    return Known(value=value, source="GET /x", read_at=datetime.now(UTC), service_version="v1")


#: "this toggle was not overridden", which is a different thing from overriding
#: it with ``None``. Using ``None`` for both made every ``rss=None`` in this
#: file silently build ``Known(True)`` instead of the read-null it looked like,
#: so a test could name a three-valued property and exercise none of it.
_UNSET = object()


def _indexer(
    *,
    seed_ratio,
    seed_time=None,
    season_pack_seed_time=None,
    protocol="torrent",
    enabled=True,
    rss=_UNSET,
    automatic=_UNSET,
    interactive=_UNSET,
    name="1337x",
):
    """One indexer, every fact settable on its own.

    The three enable toggles are independently overridable because they are
    independently load-bearing: a fixture that only ever flips all three at
    once cannot tell whether the predicate reads one of them or all of them,
    and three of the four mutants that survived here lived in that gap.
    """

    def toggle(override):
        return _fact(enabled) if override is _UNSET else _wrap(override)

    return IndexerFacts(
        name=name,
        protocol=_wrap(protocol),
        enable_rss=toggle(rss),
        enable_automatic_search=toggle(automatic),
        enable_interactive_search=toggle(interactive),
        seed_ratio=seed_ratio,
        seed_time=seed_time or Unknown("field-absent", "seed_time"),
        season_pack_seed_time=season_pack_seed_time
        or Unknown("field-absent", "season_pack_seed_time"),
    )


def _wrap(value):
    """Pass an already-built Fact through; wrap anything else as Known."""
    return value if isinstance(value, (Known, Unknown)) else _fact(value)


#: What the measured homelab sonarr files into on this client. Named because
#: lintarr#83 made it load-bearing: an arr's download-client category is the
#: evidence that torrents are on one of qBittorrent's share-limit routes, and
#: ``""`` — a download client whose category field is blank — is the only
#: evidence there can be for the uncategorised one.
FILES_INTO = "tv"


def _arrs(*indexers, files_into=FILES_INTO):
    arr = homelab_arr(name="main")
    clients = tuple(replace(d, category=files_into) for d in arr.download_clients.value)
    return (arr_with(arr, indexers=indexers, download_clients=clients),)


_NO_RATIO = Unknown("field-absent", "seed_ratio")

# One enabled torrent indexer, varied one axis at a time. Each of the last three
# differs from NO_GOALS in exactly one fact, which is what makes them usable as
# load-bearing pairs in tests/test_needs_are_load_bearing.py.
NO_GOALS = _arrs(_indexer(seed_ratio=_NO_RATIO))
WITH_GOALS = _arrs(_indexer(seed_ratio=_fact(2.0)))
WITH_SEED_TIME_ONLY = _arrs(_indexer(seed_ratio=_NO_RATIO, seed_time=_fact(2880)))
USENET_NO_GOALS = _arrs(_indexer(seed_ratio=_NO_RATIO, protocol="usenet"))

# The same arr with its download client's category left blank, which is what a
# Sonarr that files into qBittorrent's default location reports. Differs from
# NO_GOALS in that one field, and it is the configuration that proves a torrent
# takes the global share-limit route (lintarr#83).
UNCATEGORISED_NO_GOALS = _arrs(_indexer(seed_ratio=_NO_RATIO), files_into="")
DISABLED_NO_GOALS = _arrs(_indexer(seed_ratio=_NO_RATIO, enabled=False))

# An arr that answered, whose one goal-less indexer we cannot classify. The
# only way to reach an arr-shaped SKIP with arr data present, which is what
# tests/test_run.py needs to pin the "not configured" relabel against.
UNCLASSIFIABLE_NO_GOALS = _arrs(_indexer(seed_ratio=_NO_RATIO, protocol=None))

# The five values that drifted in homelab#393, as overrides. Kept here so a
# test can vary one more setting on top of the wedge; wedged_qbt() itself is
# the evidence and takes no overrides.
WEDGE = {
    "max_active_downloads": 3,
    "max_active_torrents": 5,
    "dont_count_slow_torrents": False,
    "max_ratio_enabled": False,
    "max_seeding_time_enabled": False,
}


def test_the_real_incident_is_reported_as_a_conflict():
    """homelab#393. This is the whole reason the project exists."""
    f = check(wedged_qbt(), NO_GOALS)
    assert f.outcome is Outcome.FAIL


def test_the_overrides_used_by_later_tests_reproduce_the_incident():
    """WEDGE must stay a faithful stand-in for the recorded configuration."""
    assert check(qbt_with(**WEDGE), NO_GOALS).outcome is Outcome.FAIL
    assert [p.label for p in check(qbt_with(**WEDGE), NO_GOALS).premises] == [
        p.label for p in check(wedged_qbt(), NO_GOALS).premises
    ]


def test_the_repaired_configuration_passes():
    assert check(repaired_qbt(), NO_GOALS).outcome is Outcome.PASS


def test_a_conflict_names_the_settings_responsible():
    labels = {p.label for p in check(wedged_qbt(), NO_GOALS).premises}
    assert "qbt.no_global_ratio" in labels
    assert "qbt.no_global_seed_time" in labels
    assert "qbt.max_active_torrents_binds" in labels


def test_per_indexer_seed_goals_prevent_the_conflict():
    """Global share limits off does not mean seeding is unlimited."""
    assert check(wedged_qbt(), WITH_GOALS).outcome is Outcome.PASS


def test_one_indexer_without_goals_is_enough_to_wedge():
    mixed = _arrs(
        _indexer(seed_ratio=_fact(2.0)),
        _indexer(seed_ratio=Unknown("field-absent", "seed_ratio")),
    )
    assert check(wedged_qbt(), mixed).outcome is Outcome.FAIL


def test_a_usenet_indexer_without_goals_is_irrelevant():
    assert check(wedged_qbt(), USENET_NO_GOALS).outcome is Outcome.PASS


def test_a_disabled_indexer_without_goals_is_irrelevant():
    assert check(wedged_qbt(), DISABLED_NO_GOALS).outcome is Outcome.PASS


def test_a_seed_time_goal_alone_prevents_the_conflict():
    """seedRatio is not the only seed criterion Sonarr exposes.

    An indexer with only seedTime set is an ordinary configuration, and its
    torrents do stop seeding. Reading seed_ratio alone would flag it.
    """
    assert check(wedged_qbt(), WITH_SEED_TIME_ONLY).outcome is Outcome.PASS


def test_an_indexer_of_unknown_protocol_skips_rather_than_passing():
    """models.py's contract: an unparsed protocol must not become "not a torrent".

    Dropping it would report PASS on a stack whose one goal-less indexer we
    could not classify — the exact failure this check exists to find.
    """
    murky = _arrs(
        _indexer(
            seed_ratio=Unknown("field-absent", "s"),
            protocol=Unknown("field-absent", "protocol"),
        )
    )
    f = check(wedged_qbt(), murky)
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["arr.indexer_without_seed_criteria"]


def test_an_unclassifiable_indexer_that_sets_goals_does_not_force_a_skip():
    """An indexer with seed criteria cannot wedge the queue whatever it is."""
    murky_but_safe = _arrs(
        _indexer(seed_ratio=_fact(2.0), protocol=Unknown("field-absent", "protocol"))
    )
    assert check(wedged_qbt(), murky_but_safe).outcome is Outcome.PASS


def test_zero_active_downloads_still_conflicts():
    """0 is a legal and immediately catastrophic value."""
    assert check(qbt_with(max_active_downloads=0), NO_GOALS).outcome is Outcome.FAIL


def test_zero_slots_conflicts_even_with_every_seeding_safeguard_on():
    """No seeder is needed to wedge a client that cannot start a first download.

    The repaired base has both share limits on and the slow-torrent exemption
    set — every premise of the seeding conflict is false — and it is still
    wedged, because nothing ever gets a slot.
    """
    f = check(qbt_with(max_active_torrents=0), NO_GOALS)
    assert f.outcome is Outcome.FAIL
    assert [p.label for p in f.premises] == [
        "qbt.queueing_enabled",
        "qbt.no_slot_for_a_first_download",
    ]


def test_both_conflicts_firing_reports_the_starvation_one():
    """Pins which of the two stages explains a doubly-broken client.

    On this configuration BOTH conflicts fire: nothing can start at all, and
    seeders would absorb every slot if anything ever did. Deciding the seeding
    conflict first would report five premises about share limits and indexers,
    none of which an operator can act on while max_active_torrents is 0. The
    verdict is the same either way, so nothing but this test holds the order.
    """
    f = check(qbt_with(**(WEDGE | {"max_active_torrents": 0})), NO_GOALS)
    assert f.outcome is Outcome.FAIL
    assert [p.label for p in f.premises] == [
        "qbt.queueing_enabled",
        "qbt.no_slot_for_a_first_download",
    ]


def test_a_proved_wedge_survives_an_unreadable_limit():
    """SKIP must not swallow FAIL: the seeding conflict never reads this fact.

    A key rename or a permission-scoped API user costs one preference. If that
    downgraded #393 to "could not look", the flagship check would go quiet on a
    stack it can still prove is broken — and the run would exit 3, not 1.
    """
    q = qbt_with(**(WEDGE | {"max_active_downloads": Unknown("field-absent", "mad")}))
    assert check(q, NO_GOALS).outcome is Outcome.FAIL


def test_a_starved_limit_settles_it_however_unreadable_its_partner_is():
    """Either limit at zero is conclusive on its own; OR does not wait on unknowns."""
    unread_downloads = qbt_with(
        max_active_torrents=0,
        max_active_downloads=Unknown("field-absent", "max_active_downloads"),
    )
    unread_total = qbt_with(
        max_active_downloads=0,
        max_active_torrents=Unknown("field-absent", "max_active_torrents"),
    )
    assert check(unread_downloads, NO_GOALS).outcome is Outcome.FAIL
    assert check(unread_total, NO_GOALS).outcome is Outcome.FAIL


def test_a_negative_limit_that_is_not_minus_one_binds():
    """-1 is the only unlimited sentinel; -2 is a limit no count can satisfy."""
    assert check(qbt_with(max_active_torrents=-2), NO_GOALS).outcome is Outcome.FAIL


def test_a_download_limit_alone_does_not_wedge_the_queue():
    """A seeder occupies a total-active slot, never a download slot.

    With max_active_torrents unlimited, completed torrents pile up harmlessly
    and the download slots keep rotating. Flagging this would fail most healthy
    stacks, since max_active_downloads is bounded on nearly all of them.
    """
    q = qbt_with(**(WEDGE | {"max_active_torrents": -1}))
    assert check(q, NO_GOALS).outcome is Outcome.PASS


def test_all_limits_unlimited_passes():
    q = qbt_with(max_active_downloads=-1, max_active_uploads=-1, max_active_torrents=-1)
    assert check(q, NO_GOALS).outcome is Outcome.PASS


def test_queueing_disabled_passes():
    """With no queue there is nothing to wedge: the limits stop applying."""
    q = qbt_with(**(WEDGE | {"queueing_enabled": False}))
    assert check(q, NO_GOALS).outcome is Outcome.PASS


def test_a_category_share_limit_prevents_the_conflict():
    """A category's own ratio limit releases its torrents' slots."""
    q = qbt_with(**(WEDGE | {"categories": {"tv": {"ratio_limit": 2.0, "seeding_time_limit": -2}}}))
    assert check(q, NO_GOALS).outcome is Outcome.PASS


def test_a_category_seeding_time_limit_prevents_the_conflict():
    """Both category share limits count, not just the ratio one."""
    own_time = {"tv": {"ratio_limit": -2, "seeding_time_limit": 20160}}
    assert check(qbt_with(**(WEDGE | {"categories": own_time})), NO_GOALS).outcome is Outcome.PASS


def test_a_category_ratio_limit_of_zero_prevents_the_conflict():
    """0 is a category's own limit — the strictest one — not "inherit global".

    Only -2 inherits. Reading 0 as inheritance would report a FAIL on a stack
    whose categories stop seeding the instant a torrent completes.
    """
    stop_at_once = {"tv": {"ratio_limit": 0.0, "seeding_time_limit": -2}}
    q = qbt_with(**(WEDGE | {"categories": stop_at_once}))
    assert check(q, NO_GOALS).outcome is Outcome.PASS


def test_a_category_that_inherits_the_global_limits_does_not_prevent_it():
    q = qbt_with(**(WEDGE | {"categories": {"tv": {"ratio_limit": -2, "seeding_time_limit": -2}}}))
    assert check(q, NO_GOALS).outcome is Outcome.FAIL


def test_a_null_category_map_is_no_categories_not_an_unknown():
    """A client that reports null categories has none, so none override."""
    q = qbt_with(**(WEDGE | {"categories": None}))
    assert check(q, NO_GOALS).outcome is Outcome.FAIL


def test_an_unknown_required_fact_skips_rather_than_passing():
    q = qbt_with(max_ratio_enabled=Unknown("field-absent", "max_ratio_enabled"))
    f = check(q, NO_GOALS)
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["qbt.no_global_ratio"]


def test_an_unreadable_limit_skips_rather_than_passing():
    """Unlimited elsewhere is not evidence that the unread limit is survivable."""
    q = qbt_with(
        max_active_torrents=-1,
        max_active_downloads=Unknown("field-absent", "max_active_downloads"),
    )
    f = check(q, NO_GOALS)
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["qbt.no_slot_for_a_first_download"]


def test_a_limit_read_as_something_other_than_a_number_skips():
    """A string where an int belongs is a fact we do not have, not a zero."""
    q = qbt_with(max_active_torrents=_fact("unlimited"))
    assert check(q, NO_GOALS).outcome is Outcome.SKIP


# --- Known(None): a key we read that carried no value ------------------------
#
# facts.read() returns Known(None) when a key is present and null, and
# combinator.premise() already treats a read null and an unread field the same
# way: both mean "cannot decide". The predicate has to agree, or a null arrives
# here as a confident False and the invariant reports PASS on a stack it never
# managed to classify — the exact silent green this project exists to refuse.


def test_a_null_protocol_skips_rather_than_passing():
    """``"protocol": null`` is not "not a torrent"."""
    f = check(wedged_qbt(), UNCLASSIFIABLE_NO_GOALS)
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["arr.indexer_without_seed_criteria"]


def test_a_protocol_that_is_not_a_string_skips_rather_than_passing():
    """A protocol read as a number is a fact we do not have, not a usenet indexer."""
    weird = _arrs(_indexer(seed_ratio=_NO_RATIO, protocol=7))
    assert check(wedged_qbt(), weird).outcome is Outcome.SKIP


def test_null_enable_toggles_skip_rather_than_passing():
    """All toggles null: we cannot say the indexer is off, so we cannot clear it."""
    nulls = _arrs(
        _indexer(seed_ratio=_NO_RATIO, rss=None, automatic=None, interactive=None, enabled=None)
    )
    f = check(wedged_qbt(), nulls)
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["arr.indexer_without_seed_criteria"]


def test_one_toggle_that_is_on_settles_the_classification():
    """Three-valued OR: an unreadable toggle cannot take back an enabled one.

    Both flavours of unreadable are present, because the predicate collapses
    them and this is the only test that proves it does not wait on either: a
    key read back as null, and a key never read at all. Ordering the unknown
    check first — the obvious shape — turns this stack's FAIL into a SKIP, and
    a checker reporting "could not look" at a wedge it could see is the failure
    this file exists to prevent.
    """
    partly_null = _arrs(
        _indexer(
            seed_ratio=_NO_RATIO,
            rss=True,
            automatic=_fact(None),
            interactive=Unknown("field-absent", "enable_interactive_search"),
        )
    )
    assert check(wedged_qbt(), partly_null).outcome is Outcome.FAIL


def test_a_null_share_limit_preference_skips_rather_than_conflicting():
    """``"max_ratio_enabled": null`` must not read as "the limit is off".

    Without this, ``not None`` is True and a null settles a premise as holding
    — a FAIL asserted from a value the client never sent.
    """
    q = qbt_with(**(WEDGE | {"max_ratio_enabled": _fact(None)}))
    f = check(q, NO_GOALS)
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["qbt.no_global_ratio"]


# --- The enable toggles, one at a time ---------------------------------------


def test_a_search_only_indexer_is_still_a_torrent_source():
    """RSS off with automatic search on is an ordinary Sonarr configuration.

    Nothing about it stops a grab, and every torrent it grabs seeds like any
    other. Reading only ``enable_rss`` would classify it not-a-torrent-source
    and drop it from the predicate.
    """
    search_only = _arrs(
        _indexer(seed_ratio=_NO_RATIO, rss=False, automatic=True, interactive=False)
    )
    assert check(wedged_qbt(), search_only).outcome is Outcome.FAIL


def test_an_rss_only_indexer_is_still_a_torrent_source():
    rss_only = _arrs(_indexer(seed_ratio=_NO_RATIO, rss=True, automatic=False, interactive=False))
    assert check(wedged_qbt(), rss_only).outcome is Outcome.FAIL


def test_an_interactive_search_only_indexer_is_still_a_torrent_source():
    """An operator can grab a release by hand, and it seeds like any other.

    ``enable_interactive_search`` is collected and carried; leaving it out of
    the toggle set means an indexer with the other two off is classified as no
    torrent source at all, and the stack reports PASS.
    """
    hand_picked = _arrs(
        _indexer(seed_ratio=_NO_RATIO, rss=False, automatic=False, interactive=True)
    )
    assert check(wedged_qbt(), hand_picked).outcome is Outcome.FAIL


# --- Seed criteria -----------------------------------------------------------


def test_a_null_seed_ratio_is_not_a_seed_goal():
    """Sonarr reports a cleared criterion as ``value: null``.

    Reading "present but null" as a goal would clear the indexer whose goals
    the operator had explicitly removed — a PASS on a configuration that seeds
    forever.
    """
    cleared = _arrs(_indexer(seed_ratio=_fact(None)))
    assert check(wedged_qbt(), cleared).outcome is Outcome.FAIL


def test_a_season_pack_seed_time_alone_is_not_a_seed_goal():
    """It bounds season packs only; single-episode torrents still seed forever."""
    packs_only = _arrs(_indexer(seed_ratio=_NO_RATIO, season_pack_seed_time=_fact(20160)))
    assert check(wedged_qbt(), packs_only).outcome is Outcome.FAIL


#: Shapes a seed criterion can arrive in that are not numbers, plus ``()`` as a
#: non-JSON control. No arr emits any of them, which is exactly why nothing
#: validated them; a plugin or a future API revision can. (Not a reverse proxy
#: answering with its own body — ``_indexer_payloads`` rejects that whole
#: response before any field is read.)
#:
#: ``"2.0"`` is in here deliberately. A numeric *string* is the tempting one to
#: coerce, and coercing it would invent a goal the arr never reported — the same
#: refusal ``_as_limit`` already makes on qBittorrent's side of this question.
#:
#: ``False`` and ``True`` are in here because ``isinstance(True, int)`` is True
#: in Python, so a guard written as ``isinstance(value, (int, float))`` admits
#: them unless it excludes ``bool`` first.
_UNUSABLE_SEED_VALUES = ("not-a-number", "2.0", {"a": 1}, [], (), False, True)


@pytest.mark.parametrize("value", _UNUSABLE_SEED_VALUES, ids=repr)
def test_an_unusable_seed_ratio_is_not_a_seed_goal(value):
    """A value nobody can read is not a configured goal.

    Before this guard every value here produced a **PASS on the homelab#393
    wedge** — byte-identical to a real ratio of 2.0 — so the flagship check was
    disarmed by a payload the tool could not interpret. That is a false PASS,
    which this project ranks above a crash.
    """
    junk = _arrs(_indexer(seed_ratio=_fact(value)))
    assert check(wedged_qbt(), junk).outcome is Outcome.FAIL


@pytest.mark.parametrize("value", _UNUSABLE_SEED_VALUES, ids=repr)
def test_an_unusable_seed_time_is_not_a_seed_goal(value):
    """Both criteria go through the same loop, so both need the same guard.

    Separate from the ratio case on purpose: a guard applied to one field only
    would leave the other disarming the check, and a test that varies just
    ``seed_ratio`` cannot see that.
    """
    junk = _arrs(_indexer(seed_ratio=_NO_RATIO, seed_time=_fact(value)))
    assert check(wedged_qbt(), junk).outcome is Outcome.FAIL
    # Co-located restatement of ``test_a_seed_time_goal_alone_prevents_the_conflict``
    # above, which is what actually kills a mutant dropping ``seed_time`` from
    # ``_seed_criteria`` (measured). It is repeated here because with
    # ``seed_ratio`` absent the check is armed whatever ``seed_time`` says, so
    # the assertion above also passes against an implementation that ignores
    # ``seed_time`` altogether — and a reader of this test cannot see that from
    # here. Do not delete the original in favour of this one.
    assert check(wedged_qbt(), WITH_SEED_TIME_ONLY).outcome is Outcome.PASS


@pytest.mark.parametrize("value", [2.0, 2])
def test_a_numeric_seed_goal_still_clears_the_indexer(value):
    """The control for the two tests above, co-located with them.

    Without a control of some kind they pass on any change that arms the check
    unconditionally, which would make every healthy stack FAIL;
    ``test_per_indexer_seed_goals_prevent_the_conflict`` covers the ``2.0`` half
    elsewhere. ``int`` is listed beside ``float`` because an operator who typed
    ``2`` into Sonarr has set a goal, and nothing else in the suite says so.
    """
    assert check(wedged_qbt(), _arrs(_indexer(seed_ratio=_fact(value)))).outcome is Outcome.PASS


#: Seed criteria that are numbers and are still not goals, because every
#: negative value reaches qBittorrent as "no limit".
#:
#: Measured from source, not reasoned — see
#: ``docs/measurements/2026-10-05-sonarr-seed-ratio-range.md``. Sonarr passes the
#: value through verbatim (``SeedConfigProvider``: ``Ratio = seedCriteria.SeedRatio``)
#: and only ``AsWarning()``s a non-positive one, so it saves and it travels.
#: qBittorrent's ``processTorrentShareLimits`` then tests ``ratioLimit >= 0``
#: before enforcing anything, and gates ``seedingTimeLimit`` on the identical
#: test in the same function.
#:
#: ``-1`` is in here as the sentinel the ticket suspected. ``-5`` and ``-0.5``
#: are in here because the ticket was *wrong* about them: it read a
#: negative-but-not-``-1`` as junk closer to an unreadable payload, and the
#: measurement says a ``-5`` seeds forever in precisely the way a ``-1`` does.
#: ``-2`` has its own test below, because its reason is a third one again.
_NO_LIMIT_SEED_VALUES = (-1, -1.0, -5, -0.5, float("inf"))

#: ``inf`` is in the set above rather than in a test of its own because it is
#: the same defect wearing the opposite sign: ``inf >= 0`` is True, so the
#: *lower* end of the range test admits it. A code review found it as a live
#: PASS after that rule had already landed. ``json`` decodes both ``1e400`` and
#: the non-standard ``Infinity`` token to it, so it is reachable through
#: collect.
#:
#: **Its stated reason used to be wrong, and it no longer has a reason of its
#: own.** This comment said a ratio limit of ``inf`` "is never reached by
#: ``realRatio()``"; lintarr#43 measured that ``Torrent::MAX_RATIO`` *is*
#: infinity and ``realRatio()`` returns it when
#: ``download == 0 && upload != 0``, so ``inf >= inf`` would release the slot.
#: What excludes ``inf`` now is the *upper* end —
#: ``MAX_REACHABLE_SEED_RATIO`` — the same bound that excludes ``1e308``. That
#: is the point: the two have identical reachability and used to be classified
#: differently. The dedicated ``math.isfinite`` guard is gone. See
#: ``docs/measurements/2026-10-12-qbittorrent-real-ratio-ceiling.md``.
#:
#: ``-inf`` is deliberately NOT here: it fails ``>= 0`` on its own and would
#: pass this test against an implementation with no finiteness guard at all.


@pytest.mark.parametrize("value", _NO_LIMIT_SEED_VALUES, ids=repr)
def test_a_negative_seed_ratio_is_not_a_seed_goal(value):
    """An indexer configured to seed forever is the homelab#393 wedge itself.

    Before the range rule every value here produced a **PASS**, byte-identical
    to a real ratio of ``2.0`` (#14 measured all four). So the flagship check
    was disarmed by the one configuration it exists to catch — a false PASS, in
    the direction this project refuses.
    """
    forever = _arrs(_indexer(seed_ratio=_fact(value)))
    assert check(wedged_qbt(), forever).outcome is Outcome.FAIL


@pytest.mark.parametrize("value", _NO_LIMIT_SEED_VALUES, ids=repr)
def test_a_negative_seed_time_is_not_a_seed_goal(value):
    """Both criteria go through the same loop, so both need the same range rule.

    Separate from the ratio case for the reason
    ``test_an_unusable_seed_time_is_not_a_seed_goal`` gives: a rule applied to
    one field only would leave the other disarming the check. qBittorrent's
    ``seedingTimeLimit`` is gated on the same ``>= 0`` test as ``ratioLimit``,
    so the two are not merely symmetrical by taste.
    """
    forever = _arrs(_indexer(seed_ratio=_NO_RATIO, seed_time=_fact(value)))
    assert check(wedged_qbt(), forever).outcome is Outcome.FAIL
    # Same co-located restatement, and for the same reason: with ``seed_ratio``
    # absent the check is armed whatever ``seed_time`` says, so the assertion
    # above also passes against an implementation that ignores ``seed_time``.
    assert check(wedged_qbt(), WITH_SEED_TIME_ONLY).outcome is Outcome.PASS


def test_a_use_global_seed_ratio_is_not_an_indexer_goal():
    """``-2`` is not "no limit" — it is "defer to the global setting".

    Its own test because its reason is its own. Sonarr's add path treats ``-2``
    identically to an unset ratio (``if (ratioLimit != -2 || always)`` omits the
    parameter), and on the explicit ``setShareLimits`` call it sends ``-2``,
    which qBittorrent reads as ``DEFAULT_RATIO_LIMIT``. Either way the
    *indexer* has set no goal of its own, so this premise must stay armed —
    whether the global setting saves the stack is a different fact, and
    ``_category_sets_its_own_limit`` is where this file already reads it.
    """
    deferring = _arrs(_indexer(seed_ratio=_fact(-2)))
    assert check(wedged_qbt(), deferring).outcome is Outcome.FAIL


@pytest.mark.parametrize("value", [0, 0.0])
def test_a_zero_seed_ratio_is_still_a_seed_goal(value):
    """The control that keeps the range rule at ``>= 0`` instead of ``> 0``.

    ``0`` is a real goal and the most aggressive one there is: qBittorrent's
    ``ratio >= ratioLimit`` is satisfied the moment the torrent
    finishes, so the slot is released immediately and nothing wedges. Writing
    the rule as ``> 0`` would FAIL a stack that cannot wedge, and no other test
    here can tell the two spellings apart.

    Sonarr does warn on it ("Should be greater than zero"), but a warning saves
    — and the operator's intent is beside the point when the behaviour is
    measured.
    """
    immediate = _arrs(_indexer(seed_ratio=_fact(value)))
    assert check(wedged_qbt(), immediate).outcome is Outcome.PASS


def test_a_nan_seed_ratio_is_not_a_seed_goal():
    """Pinned because it passes for a reason no other test states.

    Every comparison against ``nan`` is False, so it fails the range test
    without the finiteness guard having to catch it. That is the safe
    direction, and it is luck rather than design until something says so: a
    future rewrite to ``not (value < 0)`` would invert it silently and admit
    ``nan`` as a goal.
    """
    nonsense = _arrs(_indexer(seed_ratio=_fact(float("nan"))))
    assert check(wedged_qbt(), nonsense).outcome is Outcome.FAIL


def test_an_integer_too_large_for_a_float_does_not_crash_the_check():
    """The finiteness guard must not answer ``OverflowError``.

    Only a ``float`` can be non-finite; a Python ``int`` always is. But
    ``math.isfinite`` converts its argument, so on an ``int`` too large for a
    ``float`` it raises instead of answering ``True`` — and ``json`` decodes a
    401-digit integer literal to exactly such an ``int``. A bare
    ``math.isfinite(fact.value)`` in ``_is_a_seed_goal`` turned a junk payload
    into a traceback, which this project ranks below even a false PASS.

    **lintarr#43 closed that hole by construction rather than by a guard**, and
    this test stays to keep it closed. The finiteness call is gone: the range
    rule now has an upper end, ``MAX_REACHABLE_SEED_RATIO``, and a comparison
    between a Python ``int`` of any size and a ``float`` is exact and never
    raises. Kept pointed at a 401-digit literal because the reason the guard
    existed is that ``json`` really decodes one, so a rewrite back to a
    finiteness test would reopen it silently.

    **The verdict flipped with it, and that is not what this test is for.** The
    stack now FAILs: the value is above every ratio a torrent can reach, so it
    is not a goal and the check is armed. This docstring used to say such a
    threshold "has no measurable boundary, so none is invented here" and called
    the PASS it then asserted "not very defensible" in the same breath. The
    boundary turned out to be measurable;
    ``test_an_unreachable_seed_ratio_is_not_a_seed_goal`` is where it is argued.
    """
    absurd = _arrs(_indexer(seed_ratio=_fact(10**400)))
    assert check(wedged_qbt(), absurd).outcome is Outcome.FAIL


#: Three limits above ``MAX_REACHABLE_SEED_RATIO``. ``3.4e38`` is here because
#: ``tests/strategies.py`` draws ``st.floats(..., width=32)``, whose maximum is
#: float32's, so the oracle property in
#: ``tests/invariants/test_seed_criteria_states.py`` really generates this
#: range; ``1e308`` is near the double ceiling; ``10**400`` is the ``int``
#: ``json`` decodes from a 401-digit literal and is above every float.
_UNREACHABLE_SEED_VALUES = (1e308, 3.4e38, 10**400)

#: Spelled out rather than ``ids=repr``, which renders the 401-digit ``int`` as
#: 401 digits in every failure line and in every mutation round's output.
_UNREACHABLE_IDS = ("1e308", "float32-max", "401-digit-int")


@pytest.mark.parametrize("value", _UNREACHABLE_SEED_VALUES, ids=_UNREACHABLE_IDS)
def test_an_unreachable_seed_ratio_is_not_a_seed_goal(value):
    """lintarr#14 wearing a large positive sign, and lintarr#43 is its measurement.

    A ratio limit no torrent can ever reach never releases a slot, which is
    exactly what a ``-1`` does. Before #43 all three of these values **PASSed**,
    byte-identically to a real ratio of ``2.0`` — the false-PASS shape this
    file's whole range rule exists to close, arriving from the end nobody had
    measured.

    #43 declined to prescribe a bound until someone established the largest
    ratio ``realRatio()`` can return, because a guessed threshold is this
    project's cardinal sin.
    ``docs/measurements/2026-10-12-qbittorrent-real-ratio-ceiling.md`` is that
    read: for any torrent holding data — the only kind that can wedge a download
    queue — ``realRatio()`` is ``all_time_upload / (qreal)download`` with both
    ``int64_t`` and ``download >= 1``, so it cannot exceed ``(double)INT64_MAX``.
    That is ``MAX_REACHABLE_SEED_RATIO``, and it is a property of the C++ types
    rather than of anyone's sense of plausibility.

    The companion control is
    ``test_the_largest_reachable_seed_ratio_is_still_a_seed_goal``: without it
    this test passes just as well against a bound set absurdly low, and a bound
    set too low is a **false FAIL** — it sends an operator to re-set a goal that
    was already fine.
    """
    unreachable = _arrs(_indexer(seed_ratio=_fact(value)))
    assert check(wedged_qbt(), unreachable).outcome is Outcome.FAIL


def test_the_ratio_ceiling_is_the_int64_division_it_models():
    """The constant, pinned to its derivation rather than to itself.

    Every other test here feeds ``MAX_REACHABLE_SEED_RATIO`` to the predicate
    and asks what the predicate says, so none of them can see the constant
    itself being wrong: expectation and subject are the same symbol. A bound
    mistyped as ``2.0**64`` would pass all of them, because no test value falls
    between ``2**63`` and ``2**64``.

    So pin it to the computation it models —
    ``int64_t upload / static_cast<qreal>(download)`` at its extreme, which is
    ``INT64_MAX`` over a divisor of one — rather than to a repeated literal:

    * ``INT64_MAX / 1.0`` is the largest value that expression can produce,
      since ``download >= 1`` on that branch.
    * It equals ``2.0**63`` exactly, because ``INT64_MAX`` is not representable
      as a ``double`` and the division rounds up. Asserted so the equality is a
      recorded property rather than a coincidence a reader has to trust.

    See ``docs/measurements/2026-10-12-qbittorrent-real-ratio-ceiling.md`` §1.
    """
    int64_max = 2**63 - 1
    assert MAX_REACHABLE_SEED_RATIO == int64_max / 1.0
    # The rounding property itself, stated without naming the constant — so this
    # line records what the docstring claims rather than restating a literal a
    # future edit would move in both places at once.
    assert int64_max / 1.0 == 2.0**63
    # The unreachable set's BREADTH, not just its contents. An aggregate over a
    # collection is vacuously true of an empty one, and an empty ``parametrize``
    # is a *skip* rather than a failure: narrowing both tuples to ``()`` reads
    # ``1323 passed, 2 skipped`` and the six assertions that pin lintarr#43's
    # false PASS stop running with nothing going red. Measured, not supposed.
    assert len(_UNREACHABLE_SEED_VALUES) == len(_UNREACHABLE_IDS) == 3
    # And every member really is above the bound, which is what makes those
    # tests about the ceiling rather than about an arbitrary line.
    assert all(v > MAX_REACHABLE_SEED_RATIO for v in _UNREACHABLE_SEED_VALUES)


def test_the_largest_reachable_seed_ratio_is_still_a_seed_goal():
    """The bound is inclusive, and that is measured rather than stylistic.

    ``MAX_REACHABLE_SEED_RATIO`` is ``(double)INT64_MAX``, which is not an
    unattainable supremum: ``INT64_MAX / 1.0`` *is* that double — the value a
    torrent reaches having uploaded ``INT64_MAX`` bytes against one byte
    downloaded. So the comparison has to be ``<=``; a ``<`` would file the one
    attainable extreme as unreachable.

    This is the upper half of the pair whose lower half is
    ``test_a_zero_seed_ratio_is_still_a_seed_goal``. Both exist for the same
    reason — a range rule needs a case on each side of each end, or an
    off-by-one at that end is indistinguishable from the rule working.
    """
    at_the_ceiling = _arrs(_indexer(seed_ratio=_fact(MAX_REACHABLE_SEED_RATIO)))
    assert check(wedged_qbt(), at_the_ceiling).outcome is Outcome.PASS


def test_the_largest_representable_seed_time_is_still_a_seed_goal():
    """The ratio-derived bound must not break the criterion it is shared with.

    ``_is_a_seed_goal`` is applied to ``seed_ratio`` **and** ``seed_time``, so a
    magnitude rule measured from the ratio lands on the time as well — and the
    seeding-time arm of ``processTorrentShareLimits`` has no ceiling of its own:
    it compares ``finishedTime() / 60``, which grows with the wall clock.

    What makes the shared bound safe is an arithmetic coincidence rather than a
    design, so it is asserted rather than assumed. Sonarr's ``SeedTime`` is an
    ``int?`` of minutes (``SeedCriteriaSettings.cs``), so ``2**31 - 1`` is the
    largest value that field can carry, and ``MAX_REACHABLE_SEED_RATIO`` is
    ``4294967298.0`` times larger — more than nine orders of magnitude. Every
    representable seed-time limit therefore stays a goal.

    **If the ratio bound ever has to drop near ``2**31``, this test is what goes
    red**, and the answer then is to split the predicate per criterion rather
    than to loosen it. That is the value of pinning the real cap here instead of
    a round number.
    """
    at_the_cap = _arrs(_indexer(seed_ratio=_NO_RATIO, seed_time=_fact(2**31 - 1)))
    assert check(wedged_qbt(), at_the_cap).outcome is Outcome.PASS
    # The co-located restatement this file uses throughout: with ``seed_ratio``
    # absent the stack PASSes only if ``seed_time`` was read as the goal, so the
    # assertion above cannot pass against an implementation that ignores it.
    assert check(wedged_qbt(), WITH_SEED_TIME_ONLY).outcome is Outcome.PASS


@pytest.mark.parametrize("value", _UNREACHABLE_SEED_VALUES, ids=_UNREACHABLE_IDS)
def test_an_unreachable_seed_time_is_not_a_seed_goal_either(value):
    """The predicate does not special-case magnitude per field, and must not.

    Weaker than its ratio twin on purpose, and the difference is worth stating
    rather than leaving a reader to assume. These three values are **not**
    representable seed-time limits: Sonarr's field is an ``int?``, and if such a
    value did somehow reach qBittorrent, ``setShareLimitsAction`` reads a
    ``qlonglong`` and narrows it into ``setSeedingTimeLimit(int)``, where
    anything below ``DEFAULT_SEEDING_TIME_LIMIT`` becomes
    ``NO_SEEDING_TIME_LIMIT`` — no limit at all. So this test pins lintarr's
    handling of a value it should never see, not seed-time semantics.

    It is here because a value lintarr should never see is exactly what a junk or
    corrupted payload delivers, and FAIL is the safe answer for one: the
    narrowing above makes such a limit "seed forever" on the client, which is the
    wedge. Keeping the shared predicate free of per-field magnitude special-cases
    is what makes that fall out rather than need arranging.
    """
    unreachable = _arrs(_indexer(seed_ratio=_NO_RATIO, seed_time=_fact(value)))
    assert check(wedged_qbt(), unreachable).outcome is Outcome.FAIL
    # Control: with ``seed_ratio`` absent, a stack whose ``seed_time`` IS a goal
    # PASSes — so the FAIL above is attributable to this value rather than to
    # ``seed_time`` being ignored.
    assert check(wedged_qbt(), WITH_SEED_TIME_ONLY).outcome is Outcome.PASS


@pytest.mark.parametrize("value", [0, 0.0])
def test_a_zero_seed_time_is_still_a_seed_goal(value):
    """The twin of the zero-ratio control, and it was missing.

    A code review mutated ``seed_time`` alone to ``> 0`` — the rule a developer
    would plausibly write after reading Sonarr's "Should be greater than zero"
    warning beside a field labelled *minutes* — and the entire suite stayed
    green. The ratio control could not see it, because the two criteria only
    share a loop by convention and this file does not trust that convention
    anywhere else (see the unusable- and negative-seed-time tests).

    ``0`` is a goal here for the same measured reason as the ratio:
    qBittorrent compares ``finishedTime() / 60 >= seedingTimeLimit``, which is
    satisfied the instant the torrent completes.
    """
    immediate = _arrs(_indexer(seed_ratio=_NO_RATIO, seed_time=_fact(value)))
    assert check(wedged_qbt(), immediate).outcome is Outcome.PASS


def test_a_use_global_seed_time_is_not_an_indexer_goal():
    """The ``-2`` twin, ratio-only until a code review pointed it out.

    ``DEFAULT_SEEDING_TIME_LIMIT`` is ``-2`` exactly as the ratio's is, and
    ``effectiveSeedingTimeLimit()`` redirects it to the category the same way.
    Covered by ``_NO_LIMIT_SEED_VALUES`` only for the ratio, and a rule can be
    got wrong one field at a time.
    """
    deferring = _arrs(_indexer(seed_ratio=_NO_RATIO, seed_time=_fact(-2)))
    assert check(wedged_qbt(), deferring).outcome is Outcome.FAIL


def test_a_negative_seed_ratio_is_not_reported_as_unreadable():
    """Armed, yes — but not with the wrong explanation.

    "This value is not a number" is a false sentence about ``-1``. lintarr read
    it exactly right; it is the *arr* that cannot enforce it. An operator sent
    that note would go and look at a field whose value was never in doubt,
    which is the same class of wrong-remedy failure
    ``test_a_finding_names_the_indexer_whose_seed_criterion_could_not_be_read``
    exists to prevent, arriving from the other side.

    This is the test that pins ``_is_an_unusable_seed_criterion`` to
    ``_is_a_readable_seed_criterion`` rather than to ``_is_a_seed_goal``. Both
    wirings arm the check, so every other assertion in this section passes
    against either one.
    """
    forever = _arrs(_indexer(seed_ratio=_fact(-1)))
    f = check(wedged_qbt(), forever)
    assert f.outcome is Outcome.FAIL
    assert f.detail == ""
    # The control: an actually-unreadable payload still collects the note, so
    # the assertion above is not passing because the note was deleted outright.
    junk = check(wedged_qbt(), _arrs(_indexer(seed_ratio=_fact("not-a-number"))))
    assert "not a number" in junk.detail


def test_a_finding_names_the_indexer_whose_seed_criterion_could_not_be_read():
    """Arming the check is not enough — the remedy has to be the right one.

    "This indexer sets no seed goal" is a true sentence about an absent value
    and a false one about an unreadable value: an operator who can see a ratio
    in Sonarr's UI would read the finding as lintarr being wrong, and go and
    re-set a goal that is already set. The premise cannot carry that
    distinction (it is a bool), so the detail does.
    """
    junk = _arrs(_indexer(seed_ratio=_fact("not-a-number")))
    f = check(wedged_qbt(), junk)
    assert f.outcome is Outcome.FAIL
    assert "sonarr[main]/1337x" in f.detail
    assert "not a number" in f.detail
    # Two controls, because "unreadable" has to stay narrower than "no goal".
    # An absent criterion and a null one are both *unset* — the ordinary case on
    # every stack measured — and neither is a payload anyone failed to read, so
    # neither may collect this note.
    assert check(wedged_qbt(), NO_GOALS).detail == ""
    assert check(wedged_qbt(), _arrs(_indexer(seed_ratio=_fact(None)))).detail == ""


def test_the_note_does_not_displace_the_detail_a_skip_already_had():
    """A SKIP's own detail explains the verdict; the note only adds to it."""
    junk = _arrs(_indexer(seed_ratio=_fact({"a": 1}), protocol=None))
    f = check(wedged_qbt(), junk)
    assert f.outcome is Outcome.SKIP
    assert "required inputs could not be read" in f.detail
    assert "sonarr[main]/1337x" in f.detail


def test_the_note_stays_off_a_verdict_that_never_read_a_seed_criterion():
    """A starvation finding must not carry a sentence about seed criteria.

    Its "Therefore" line ends "Share limits are not involved, so turning them on
    will not help", and the premises it lists are the two active-limit ones. A
    seed-criteria sentence between those two is the coupling defect
    ``Finding.conflict`` exists to prevent — see the comment above ``THEREFORE``
    in ``clients/qbittorrent/therefore.py``.
    """
    junk = _arrs(_indexer(seed_ratio=_fact("not-a-number")))
    f = check(qbt_with(max_active_torrents=0), junk)
    assert f.outcome is Outcome.FAIL
    assert f.conflict == "no-slot-for-a-first-download"
    assert f.detail == ""
    # Control: the same junk value on the seeding conflict does carry the note,
    # so the assertion above is about the conflict and not about the guard being
    # switched off altogether.
    assert "sonarr[main]/1337x" in check(wedged_qbt(), junk).detail


def test_an_unreadable_criterion_on_an_excluded_indexer_wedges_nothing():
    """Three shapes that carry one and still leave the stack PASSing.

    A disabled indexer and a usenet one are outside the predicate by design, and
    one whose *other* criterion is a real goal cleared itself. Each is the sole
    indexer here, so the stack passes — and a PASS has nothing to explain.
    """
    disabled = _arrs(_indexer(seed_ratio=_fact("not-a-number"), enabled=False))
    usenet = _arrs(_indexer(seed_ratio=_fact("not-a-number"), protocol="usenet"))
    has_a_goal = _arrs(_indexer(seed_ratio=_fact("not-a-number"), seed_time=_fact(2880)))
    for arrs in (disabled, usenet, has_a_goal):
        f = check(wedged_qbt(), arrs)
        assert f.outcome is Outcome.PASS
        assert f.detail == ""


def test_the_note_names_only_the_indexers_the_premise_actually_read():
    """The mixed stack, which is the only shape that tests the filter.

    The three excluded shapes above cannot reach it on their own: alone, each
    leaves the stack PASSing, so the conflict gate suppresses the note before the
    filter is consulted and a mutant dropping the filter SURVIVED. It takes a
    *fourth* indexer that genuinely wedges the stack to produce a seeding FAIL
    with excluded indexers still in the list — and then naming them sends an
    operator to go and look at three indexers this verdict cleared.
    """
    f = check(
        wedged_qbt(),
        _arrs(
            _indexer(name="1337x", seed_ratio=_fact("not-a-number")),
            _indexer(name="NZBgeek", seed_ratio=_fact({"a": 1}), protocol="usenet"),
            _indexer(name="Nyaa", seed_ratio=_fact([]), enabled=False),
            _indexer(name="EZTV", seed_ratio=_fact("2.0"), seed_time=_fact(2880)),
        ),
    )
    assert f.outcome is Outcome.FAIL
    assert f.conflict == "seeders-absorb-every-slot"
    assert "sonarr[main]/1337x" in f.detail
    for cleared in ("NZBgeek", "Nyaa", "EZTV"):
        assert cleared not in f.detail


def test_an_unclassifiable_indexer_keeps_its_note():
    """The companion to the test above: ``None`` is not ``False``.

    An indexer nobody could classify is the one that forces the SKIP, so it is
    exactly where the explanation is needed. A filter written as
    ``_is_a_torrent_source(indexer)`` rather than ``is not False`` would drop it.
    """
    f = check(wedged_qbt(), _arrs(_indexer(seed_ratio=_fact("not-a-number"), protocol=None)))
    assert f.outcome is Outcome.SKIP
    assert "sonarr[main]/1337x" in f.detail


def test_a_clean_run_carries_no_note():
    """A stack that cannot wedge is a PASS, and a PASS has nothing to explain."""
    f = check(repaired_qbt(), WITH_GOALS)
    assert f.outcome is Outcome.PASS
    assert f.detail == ""


def test_an_unreadable_criterion_cannot_clear_even_a_repaired_stack():
    """Changed by lintarr#33, and it is the cost of that fix rather than a bug.

    This assertion used to read PASS, and it passed for the reason #33 reports:
    ``_overrides_the_share_limit`` resolved "could not read" to *not overriding*,
    which disarmed the three override routes and handed back a clean bill of
    health on an input nobody had read. It is now an unread input like any
    other, and ``tests/test_properties.py``'s
    ``test_a_qbt_preference_that_was_never_read_never_passes`` states this
    project's rule for those on exactly this healthy base: SKIP, never PASS.

    So the repaired stack SKIPs, and the note is what makes that actionable —
    an operator gets the indexer's name rather than a bare "could not read".
    A readable criterion on the same stack still PASSes silently, which is the
    test above.
    """
    junk = _arrs(_indexer(seed_ratio=_fact("not-a-number")))
    f = check(repaired_qbt(), junk)
    assert f.outcome is Outcome.SKIP
    assert "sonarr[main]/1337x" in f.detail
    assert "not a number" in f.detail


# --- No arr data at all ------------------------------------------------------


def test_no_arr_instances_skips_rather_than_passing():
    """homelab#393 with no arr configured. "We never looked" is not "we looked".

    ``check(wedged_qbt(), ())`` returning PASS was the incident itself reported
    green. Which *kind* of "no arr" this is gets decided in run.py; here it can
    only be undecided.
    """
    f = check(wedged_qbt(), ())
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["arr.indexer_without_seed_criteria"]


def test_no_arr_instances_does_not_hide_a_starved_client():
    """A limit at zero is provable without any arr, so it must still FAIL."""
    assert check(qbt_with(max_active_torrents=0), ()).outcome is Outcome.FAIL


def test_an_arr_that_reported_no_indexers_is_a_read_we_performed():
    """An arr with no indexers grabs nothing, so it cannot leave seeders behind."""
    empty = (arr_with(homelab_arr(name="main"), indexers=()),)
    assert check(wedged_qbt(), empty).outcome is Outcome.PASS


def test_a_pass_says_so_when_the_arr_answered_with_no_indexers():
    """A bare PASS reads as "we examined the indexers"; here there were none.

    The verdict is right, but an operator who expected indexers in their Sonarr
    has a collection problem, and nothing else in the output would show it.
    """
    empty = (arr_with(homelab_arr(name="main"), indexers=()),)
    f = check(wedged_qbt(), empty)
    assert "sonarr[main]" in f.detail
    assert "no indexers" in f.detail


def test_a_pass_over_real_indexers_does_not_claim_the_arr_answered_with_none():
    """The other direction: the note must not fire on an arr we did examine."""
    assert "no indexers" not in check(wedged_qbt(), WITH_GOALS).detail


# --- Category share limits ---------------------------------------------------


def test_a_category_missing_a_share_limit_key_does_not_set_its_own_limit():
    """An absent key is information: this client cannot express such a limit.

    A category that never reports ``seeding_time_limit`` has no seeding-time
    limit of its own to release its torrents' slots with, so the wedge stands.
    Reading the absence as unknown instead made the flagship conflict
    permanently undecidable on every stack whose client omits these keys.
    """
    q = qbt_with(**(WEDGE | {"categories": {"tv": {"ratio_limit": -2}}}))
    assert check(q, NO_GOALS).outcome is Outcome.FAIL


def test_qbittorrents_default_arr_categories_do_not_hide_the_incident():
    """#393's own shape: ``tv-sonarr`` and ``radarr`` carrying no share limits.

    This is what ``GET /api/v2/torrents/categories`` returns on a client that
    does not expose per-category share limits, and it is qBittorrent's default
    arr integration — so a rule that made it undecidable would take the
    motivating incident with it.
    """
    arr_categories = {
        "tv-sonarr": {"name": "tv-sonarr", "savePath": "/data/torrents/tv"},
        "radarr": {"name": "radarr", "savePath": "/data/torrents/movies"},
    }
    q = qbt_with(**(WEDGE | {"categories": arr_categories}))
    assert check(q, NO_GOALS).outcome is Outcome.FAIL


def test_a_category_that_is_not_an_object_skips_rather_than_being_ignored():
    """A category we cannot parse is not evidence that it inherits."""
    q = qbt_with(**(WEDGE | {"categories": {"tv": "unparseable"}}))
    assert check(q, NO_GOALS).outcome is Outcome.SKIP


def test_a_string_share_limit_skips_rather_than_being_ignored():
    q = qbt_with(
        **(WEDGE | {"categories": {"tv": {"ratio_limit": "2.0", "seeding_time_limit": -2}}})
    )
    assert check(q, NO_GOALS).outcome is Outcome.SKIP


def test_a_boolean_share_limit_skips_rather_than_counting_as_zero():
    """``True`` is an int in Python and would read as a category limit of 1."""
    booleans = {"tv": {"ratio_limit": False, "seeding_time_limit": -2}}
    assert check(qbt_with(**(WEDGE | {"categories": booleans})), NO_GOALS).outcome is Outcome.SKIP


def test_a_category_map_that_is_not_a_map_skips_however_empty_it_is():
    """An empty list and a non-empty one must not give opposite answers."""
    assert check(qbt_with(**(WEDGE | {"categories": []})), NO_GOALS).outcome is Outcome.SKIP
    assert check(qbt_with(**(WEDGE | {"categories": ["tv"]})), NO_GOALS).outcome is Outcome.SKIP


def test_one_readable_category_limit_settles_it_despite_an_unreadable_neighbour():
    """A proved override releases slots however unparseable the next category is.

    Asserted on the premise rather than on the verdict since lintarr#61, and
    that is a narrowing of the test rather than of the behaviour it guards.
    `ACTION` now reads each category's `share_limit_action` as well, and an
    unparseable category body is a category whose *action* nobody can read
    either — so the surviving verdict is that route's honest SKIP, on a
    question this test was never about. What it is about is the limits
    premise, where `_any_of` must not lose the override `tv` already proved;
    reading the unparseable neighbour as "inherits" there would put this stack
    back at FAIL.
    """
    mixed = {
        "tv": {"ratio_limit": 2.0, "seeding_time_limit": -2},
        "films": "unparseable",
    }
    qbt = qbt_with(**(WEDGE | {"categories": mixed}))
    assert _no_category_sets_its_own_limit(qbt) is False
    finding = check(qbt, NO_GOALS)
    assert finding.outcome is Outcome.SKIP
    assert finding.conflict == ACTION
    assert [p.label for p in finding.premises] == ["qbt.share_limit_action_frees_no_slot"]


# --- Limits ------------------------------------------------------------------


def test_a_limit_read_as_a_boolean_skips_rather_than_counting_as_zero():
    """``False`` is ``0`` to ``int``, and 0 is this check's most severe verdict.

    A preference that came back as a bool is a fact we do not have; coercing it
    would report a confident FAIL on a value qBittorrent never sent as a limit.
    """
    q = qbt_with(max_active_torrents=_fact(False))
    f = check(q, NO_GOALS)
    assert f.outcome is Outcome.SKIP
    assert [p.label for p in f.premises] == ["qbt.no_slot_for_a_first_download"]


def test_a_null_limit_skips_rather_than_counting_as_zero():
    q = qbt_with(max_active_torrents=_fact(None))
    assert check(q, NO_GOALS).outcome is Outcome.SKIP


# --- Which conflict decided the finding --------------------------------------


def test_each_conflict_is_named_on_the_finding_it_produced():
    """Downstream explanation keys on this, so the two must never share a name."""
    starved = check(qbt_with(max_active_torrents=0), NO_GOALS)
    seeding = check(wedged_qbt(), NO_GOALS)
    assert starved.outcome is seeding.outcome is Outcome.FAIL
    assert starved.conflict == "no-slot-for-a-first-download"
    assert seeding.conflict == "seeders-absorb-every-slot"


def test_a_skip_names_the_conflict_it_could_not_decide():
    f = check(wedged_qbt(), ())
    assert f.outcome is Outcome.SKIP
    assert f.conflict == "seeders-absorb-every-slot"
