"""Every declared need must change a verdict somewhere, or the declaration lies.

A `NEEDS` entry nothing depends on is dead weight that makes SKIP fire for no
reason; a fact the predicate reads but does not declare escapes this check
entirely, which is why the pairs below are written by hand rather than derived
from the implementation.
"""

import pytest

from lintarr.clients.qbittorrent.queue_liveness import NEEDS, check
from lintarr.outcomes import Outcome
from tests.fixtures.homelab import qbt_with
from tests.invariants.test_queue_liveness import (
    DISABLED_NO_GOALS,
    NO_GOALS,
    UNCATEGORISED_NO_GOALS,
    USENET_NO_GOALS,
    WITH_GOALS,
)

# fact -> (overrides that should FAIL, overrides that should PASS)
#
# Each pair must differ in EXACTLY the named fact and produce different
# verdicts. Two traps to avoid, both of which the first draft of this table fell
# into: an override that merely restates what _WEDGE already sets is a no-op, so
# the two halves are identical and the pair proves nothing; and a need that the
# shipped predicate does not actually read cannot have a load-bearing pair at
# all — remove it from NEEDS instead of inventing one.
_PAIRS: dict[str, tuple[dict, dict]] = {
    "qbt.queueing_enabled": ({"queueing_enabled": True}, {"queueing_enabled": False}),
    # 5 binds so seeders can fill it; -1 is unlimited so they never can.
    "qbt.max_active_torrents": ({"max_active_torrents": 5}, {"max_active_torrents": -1}),
    "qbt.dont_count_slow_torrents": (
        {"dont_count_slow_torrents": False},
        {"dont_count_slow_torrents": True},
    ),
    "qbt.max_ratio_enabled": ({"max_ratio_enabled": False}, {"max_ratio_enabled": True}),
    "qbt.max_seeding_time_enabled": (
        {"max_seeding_time_enabled": False},
        {"max_seeding_time_enabled": True},
    ),
    # -2 inherits the global limits, so it does not break the wedge; a
    # category's own (>= 0) ratio limit releases its torrents' slots.
    "qbt.categories": (
        {"categories": {"tv": {"ratio_limit": -2, "seeding_time_limit": -2}}},
        {"categories": {"tv": {"ratio_limit": 2.0, "seeding_time_limit": -2}}},
    ),
}

# The seeding-conjunction wedge: limits bind, nothing releases a seeder.
# max_active_downloads stays at its healthy 6 here, because the shipped
# predicate deliberately excludes it from the seeding path — a finished torrent
# is not downloading, so download slots keep rotating regardless of seeders.
_WEDGE = {
    "max_active_torrents": 5,
    "dont_count_slow_torrents": False,
    "max_ratio_enabled": False,
    "max_seeding_time_enabled": False,
}

# Needs whose load-bearing pair cannot be expressed as a same-base diff against
# _WEDGE, each covered by its own dedicated test instead of an entry in
# _PAIRS. `qbt.max_active_downloads` is read only by the starvation conflict
# and never appears inside the seeding conjunction; the two are evaluated
# independently and combined as a disjunction, so on the _WEDGE base the
# seeding conflict already reaches FAIL and both halves of any pair merged onto
# it come out FAIL whatever this fact says. It needs a healthy base instead.
# The three `arr.*` needs vary an indexer fixture rather than a qbt preference.
_TESTED_ELSEWHERE: frozenset[str] = frozenset(
    {
        "qbt.max_active_downloads",
        # `qbt.max_ratio_act` is read only by ACTION, which is the one route that
        # needs the share limits ON and reachable. On the _WEDGE base both globals
        # are off, so SEEDING FAILs whatever the action says and both halves of any
        # pair come out FAIL — the same shape as max_active_downloads above. It
        # needs a healthy base, so it gets its own test.
        "qbt.max_ratio_act",
        # `qbt.max_ratio` is read only when `max_ratio_enabled` is True, and
        # _WEDGE turns that flag off — so on this base the value is never read
        # and both halves of any pair come out FAIL. Same shape as the two
        # above: it needs a base with the flag on, so it gets its own test.
        "qbt.max_ratio",
        "arr.indexer_protocol",
        "arr.indexer_enabled",
        "arr.indexer_seed_criteria",
        # `arr.download_client_category` is read only by ACTION, on the same
        # healthy base `qbt.max_ratio_act` needs, and it varies an arr fixture
        # rather than a qbt preference — so it fails both halves of the _PAIRS
        # shape and gets its own test.
        "arr.download_client_category",
    }
)


def test_every_declared_need_has_a_pair():
    """A NEEDS entry with no pair is either untested or a lie. Both matter."""
    missing = [n for n in NEEDS if n not in _PAIRS and n not in _TESTED_ELSEWHERE]
    assert not missing, f"NEEDS entries with no load-bearing pair: {missing}"


def test_no_pair_names_a_fact_the_predicate_does_not_declare():
    """The reverse direction: a stale pair hides that a need was dropped.

    _TESTED_ELSEWHERE is checked alongside _PAIRS because it is the softer of
    the two tables — an entry there is exempted from the pair requirement, so
    without this a need could be quietly deleted from NEEDS while its exemption
    stayed behind and nothing failed. A fact the predicate reads but no longer
    declares is exactly the lie this file exists to catch.
    """
    stale = sorted(n for n in (*_PAIRS, *_TESTED_ELSEWHERE) if n not in NEEDS)
    assert not stale, f"covered here but not in NEEDS: {stale}"


@pytest.mark.parametrize("need", sorted(_PAIRS))
def test_each_need_changes_the_verdict(need):
    failing, passing = _PAIRS[need]
    assert failing != passing, f"{need}: the pair does not differ, so it proves nothing"
    a = check(qbt_with(**(_WEDGE | failing)), NO_GOALS).outcome
    b = check(qbt_with(**(_WEDGE | passing)), NO_GOALS).outcome
    assert a != b, f"{need} is declared in NEEDS but changes no verdict"


def test_the_arr_need_changes_the_verdict():
    wedged = qbt_with(**_WEDGE)
    assert check(wedged, NO_GOALS).outcome != check(wedged, WITH_GOALS).outcome


def test_the_indexer_protocol_need_changes_the_verdict():
    """Only a torrent indexer can leave seeders in the slots.

    The arr pairs vary one indexer fact against NO_GOALS rather than one qbt
    preference, so they get their own tests rather than an entry in _PAIRS.
    """
    wedged = qbt_with(**_WEDGE)
    a = check(wedged, NO_GOALS).outcome
    b = check(wedged, USENET_NO_GOALS).outcome
    assert a != b, "arr.indexer_protocol is declared in NEEDS but changes no verdict"


def test_the_indexer_enabled_need_changes_the_verdict():
    """A disabled indexer grabs nothing, so it can seed nothing."""
    wedged = qbt_with(**_WEDGE)
    a = check(wedged, NO_GOALS).outcome
    b = check(wedged, DISABLED_NO_GOALS).outcome
    assert a != b, "arr.indexer_enabled is declared in NEEDS but changes no verdict"


def test_max_active_downloads_changes_the_verdict():
    """0 starves the queue outright; the repaired default of 6 does not.

    Tested against a healthy base rather than _WEDGE: the seeding conjunction
    already reaches FAIL on max_active_torrents alone, so a pair merged onto
    _WEDGE would be FAIL on both sides regardless of this fact's value.
    """
    a = check(qbt_with(max_active_downloads=0), NO_GOALS).outcome
    b = check(qbt_with(max_active_downloads=6), NO_GOALS).outcome
    assert a != b, "qbt.max_active_downloads is declared in NEEDS but changes no verdict"


def test_the_global_ratio_value_need_changes_the_verdict():
    """``inf`` is a limit `realRatio()` can never reach; 2.0 is one it does.

    Measured against a base with ``max_ratio_enabled`` ON, because that flag is
    what makes the value load-bearing at all — ``_no_global_ratio`` does not
    read ``max_ratio`` when the flag is off, so a pair merged onto ``_WEDGE``
    (where it is off) would be FAIL on both sides and prove nothing.

    Reachable rather than theoretical: ``appcontroller.cpp`` derives
    ``max_ratio_enabled`` as ``globalMaxRatio() >= 0.``, and ``inf >= 0.`` is
    True, so a real client reports exactly this pair (lintarr#33).
    """
    base = {
        "max_active_torrents": 5,
        "dont_count_slow_torrents": False,
        "max_ratio_enabled": True,
        "max_seeding_time_enabled": False,
    }
    wedged = check(qbt_with(**base, max_ratio=float("inf")), NO_GOALS).outcome
    drained = check(qbt_with(**base, max_ratio=2.0), NO_GOALS).outcome
    assert wedged is Outcome.FAIL, f"an infinite global ratio limit frees nothing, got {wedged}"
    assert drained is Outcome.PASS, f"a finite global ratio limit drains, got {drained}"


def test_the_share_limit_action_need_changes_the_verdict():
    """A reached limit frees a slot only if the action stops or removes the torrent.

    Measured against `_SLOTS` rather than `_WEDGE`: this is the route that fires
    on a stack whose share limits are all correctly set, so the base has to be
    one every other route leaves at PASS.
    """
    base = {"max_active_torrents": 5, "dont_count_slow_torrents": False}
    stops = check(qbt_with(**base, max_ratio_act=0), NO_GOALS).outcome
    super_seeds = check(qbt_with(**base, max_ratio_act=2), NO_GOALS).outcome
    assert stops is Outcome.PASS, f"Stop should free the slot, got {stops}"
    assert super_seeds is Outcome.FAIL, f"EnableSuperSeeding frees nothing, got {super_seeds}"


def test_the_download_client_category_need_changes_the_verdict():
    """Which route an arr files into decides whether a wedge is proved or unread.

    Global EnableSuperSeeding with category `tv` set to Stop. An arr that files
    into `tv` leaves the global route's torrents hypothetical, so the honest
    answer is SKIP; an arr whose download client names no category puts its own
    downloads on that route, so the same stack is a proved FAIL (lintarr#83).

    Both halves differ in exactly that one field of exactly one download
    client, and neither is PASS — the gate can weaken a verdict and never
    manufacture a clean bill of health.
    """
    base = {"max_active_torrents": 5, "dont_count_slow_torrents": False, "max_ratio_act": 2}
    categories = {"categories": {"tv": {"share_limit_action": "Stop"}}}
    unread = check(qbt_with(**base, **categories), NO_GOALS).outcome
    proved = check(qbt_with(**base, **categories), UNCATEGORISED_NO_GOALS).outcome
    assert unread is Outcome.SKIP, f"the global route is unread here, got {unread}"
    assert proved is Outcome.FAIL, f"an arr files uncategorised here, got {proved}"
