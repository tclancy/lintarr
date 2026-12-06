"""The four properties the spec asks for, generatively.

`hypothesis` has been a declared dev dependency since the first commit with no
property test behind it, which is issue #6's last residual. These are those
tests. Where the spec's wording turned out not to describe a true property of
the shipped code, the true neighbouring property is tested and the difference
is recorded here rather than silently narrowed — see
``test_an_unread_arr_fact_can_still_PASS_and_that_is_deliberate``.

Every subset or "no finding ever" assertion in this file is paired with a
**reachability control**: an aggregate over an empty collection is vacuously
true, so a property that only ever sees PASS findings with no premises would
report green while proving nothing. The controls assert the states being
quantified over are actually produced.
"""

import typing
from dataclasses import replace
from itertools import combinations

import pytest
from hypothesis import HealthCheck, find, given, settings
from hypothesis import strategies as st

from lintarr.clients.qbittorrent import queue_liveness
from lintarr.clients.qbittorrent.queue_liveness import (
    NEEDS,
    _action_frees_no_slot,
    _arr_routes,
    _ArrRoutes,
    check,
)
from lintarr.clients.qbittorrent.share_limits import ACTION_BY_NAME
from lintarr.collect.http import ErrorKind
from lintarr.facts import Known, Unknown
from lintarr.models import ErrorRow, StackFacts
from lintarr.outcomes import Finding, Outcome
from lintarr.run import run_checks
from tests.fixtures.clients import as_client
from tests.fixtures.homelab import qbt_with, repaired_qbt, wedged_qbt
from tests.invariants.test_queue_liveness import NO_GOALS, UNCATEGORISED_NO_GOALS, WITH_GOALS
from tests.invariants.test_share_limit_override import (
    OVERRIDES_BOTH,
    OVERRIDES_RATIO,
    OVERRIDES_SEED_TIME,
    SLOTS,
)
from tests.strategies import (
    ARR_INSTANCES,
    CATEGORY_MAPS,
    DECLARED,
    ERROR_KINDS,
    ERRORS,
    MALFORMED_CATEGORY_MAPS,
    MALFORMED_SCALARS,
    MATCHABLE_CATEGORY_NAMES,
    READ_AT,
    SHARE_LIMIT_ACTION_NAMES,
    STACK_FACTS,
    qbt_instances,
)

#: Slower than the rest of the suite by design, and allowed to be: these are
#: the only tests here that search rather than assert a named case.
_SETTINGS = settings(
    max_examples=300,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)

# ---------------------------------------------------------------------------
# Property 1 — a run never crashes.
# ---------------------------------------------------------------------------


@_SETTINGS
@given(STACK_FACTS, DECLARED)
def test_run_checks_never_raises(facts, declared):
    """No snapshot, however malformed, may abort the run with a traceback.

    This is the property the collect layer's error handling exists to uphold
    from the other side: ``collect_stack`` promises one bad service cannot kill
    the others, and this promises the *predicates* cannot either. A limit read
    back as a string, a category map that is a list, a protocol that is a
    float — all of them reach here, because ``read()`` records whatever the
    service said without inspecting it.
    """
    findings = run_checks(facts, declared=declared)
    assert isinstance(findings, tuple)
    assert all(isinstance(f, Finding) for f in findings)


@_SETTINGS
@given(qbt_instances(), st.lists(ARR_INSTANCES, max_size=2).map(tuple))
def test_check_never_raises(qbt, arrs):
    """The same property one layer down, where the predicates actually live."""
    assert isinstance(check(qbt, arrs).outcome, Outcome)


def _as_fact(value):
    return Known(value=value, source="GET /generated", read_at=READ_AT, service_version="v5.2.4")


def test_the_strategies_still_generate_every_shape_they_claim():
    """Reachability control for the two properties above, done properly.

    The version this replaces hand-built one ``Known("5")`` of its own and so
    could not see the thing it claimed to guard: a reviewer narrowed
    ``JUNK_VALUES`` to ``st.booleans()`` and ``CATEGORY_MAPS`` to dicts alone —
    removing every malformed shape ``tests/strategies`` says it deliberately
    includes — and all eighteen property tests stayed green, this control
    included. A control that builds its own input cannot vouch for a
    generator's; it has to read the same constant the generator reads.

    So both halves now come from ``MALFORMED_SCALARS``, and the breadth is
    asserted by type rather than by count: dropping a shape from the tuple
    fails here instead of quietly shrinking the search.
    """
    assert {type(v).__name__ for v in MALFORMED_SCALARS} == {
        "NoneType",
        "bool",
        "str",
        "list",
        "dict",
    }
    for shape in MALFORMED_SCALARS:
        outcome = check(qbt_with(max_active_torrents=_as_fact(shape)), WITH_GOALS).outcome
        assert outcome is Outcome.SKIP, f"{shape!r} as a limit was not treated as unusable"


def test_the_strategies_still_generate_every_category_map_shape_they_claim():
    """The same control for the category map, where the answers differ.

    Two shapes, two correct answers, which is why this cannot be folded into
    the test above: a null category map is a client with no categories and
    settles the premise, while a list or a string means the read did not give
    us categories at all and settles nothing. Asserting them together is what
    keeps either from being "fixed" into the other.
    """
    assert {type(v).__name__ for v in MALFORMED_CATEGORY_MAPS} == {"NoneType", "list", "str"}
    settled_by_shape = {type(None): Outcome.PASS, list: Outcome.SKIP, str: Outcome.SKIP}
    for shape in MALFORMED_CATEGORY_MAPS:
        outcome = check(qbt_with(categories=_as_fact(shape)), WITH_GOALS).outcome
        assert outcome is settled_by_shape[type(shape)], f"{shape!r} as a category map"

    # orphan-inevitability reads a category's action and its inactive limit,
    # under a name an arr's download client actually uses. Every action name
    # qBittorrent reports, ``"Default"`` and one unknown name must stay drawn,
    # and the map must reach a matchable category carrying both keys.
    assert set(SHARE_LIMIT_ACTION_NAMES) - set(ACTION_BY_NAME) == {"Default", "Pause"}
    assert set(ACTION_BY_NAME) <= set(SHARE_LIMIT_ACTION_NAMES)
    assert set(MATCHABLE_CATEGORY_NAMES) == {"tv", "movies"}
    reached = find(
        CATEGORY_MAPS,
        lambda m: (
            isinstance(m, dict)
            and any(
                name in MATCHABLE_CATEGORY_NAMES
                and isinstance(action := body.get("share_limit_action"), str)
                and action in ACTION_BY_NAME
                and "inactive_seeding_time_limit" in body
                for name, body in m.items()
            )
        ),
    )
    assert reached


# ---------------------------------------------------------------------------
# Property 2 — an unread required fact must not produce PASS.
# ---------------------------------------------------------------------------

#: The ``NEEDS`` entries that name a single qBittorrent preference, mapped to
#: the ``QbtInstance`` field each is read from. Written by hand for the same
#: reason ``test_needs_are_load_bearing._PAIRS`` is: deriving it from the
#: implementation would make the test agree with whatever the code does.
_QBT_NEED_FIELDS: dict[str, str] = {
    "qbt.queueing_enabled": "queueing_enabled",
    "qbt.max_active_downloads": "max_active_downloads",
    "qbt.max_active_torrents": "max_active_torrents",
    "qbt.dont_count_slow_torrents": "dont_count_slow_torrents",
    "qbt.max_ratio_enabled": "max_ratio_enabled",
    "qbt.max_ratio": "max_ratio",
    "qbt.max_seeding_time_enabled": "max_seeding_time_enabled",
    "qbt.max_ratio_act": "max_ratio_act",
    "qbt.categories": "categories",
}

#: A fact that was never read at all. Unambiguous for every need.
_NEVER_READ = Unknown(reason="field-absent", detail="generated")

#: A fact read back as ``null``. For eight of the nine needs this is a value we
#: cannot use and must not settle a premise from. ``qbt.categories`` is the
#: documented exception and is excluded below.
_READ_AS_NULL = Known(
    value=None,
    source="GET /generated",
    read_at=READ_AT,
    service_version="v5.2.4",
)

#: The one need for which ``null`` is information rather than a gap: a client
#: reporting a null category map has no categories, so none of them can
#: override the global share limits. Measured and pinned by
#: ``test_a_null_category_map_is_no_categories_not_an_unknown``; this name is
#: what keeps the generative property below from asserting the opposite.
_NULL_IS_A_VALUE: frozenset[str] = frozenset({"qbt.categories"})


#: Every non-empty subset of the qbt needs. **511** of them with nine needs
#: declared, which is cheap and *exhaustive* — the generative version drew 200
#: random subsets and covered 72, 87 and 101 of them on three measured runs.
#: Random search over a space small enough to enumerate buys nothing but
#: non-determinism.
#:
#: The count in this comment was wrong before lintarr#33 and is re-derived here
#: rather than adjusted: it read "127 of them" while the table already held
#: eight needs, so the real figure was 255. 127 is the *null-excluded* count
#: that the second property below parametrizes over — a different number that
#: happened to match an earlier state of the table. Both are measured now:
#: ``len(_NEED_SUBSETS)`` is 511 and the null-excluded slice is 255.
_NEED_SUBSETS: list[frozenset[str]] = [
    frozenset(combo)
    for size in range(1, len(_QBT_NEED_FIELDS) + 1)
    for combo in combinations(sorted(_QBT_NEED_FIELDS), size)
]


def _subset_id(needs: frozenset[str]) -> str:
    return "+".join(sorted(n.removeprefix("qbt.") for n in needs))


def test_every_qbt_need_is_covered_by_the_table():
    """A need added to NEEDS with no entry here would escape the property."""
    uncovered = [n for n in NEEDS if n.startswith("qbt.") and n not in _QBT_NEED_FIELDS]
    assert not uncovered, f"qbt NEEDS entries absent from _QBT_NEED_FIELDS: {uncovered}"
    stale = [n for n in _QBT_NEED_FIELDS if n not in NEEDS]
    assert not stale, f"covered here but no longer in NEEDS: {stale}"


@pytest.mark.parametrize("arrs", [NO_GOALS, WITH_GOALS], ids=["no-goals", "with-goals"])
@pytest.mark.parametrize("needs", _NEED_SUBSETS, ids=_subset_id)
def test_a_qbt_preference_that_was_never_read_never_passes(needs, arrs):
    """Every qBittorrent-side need is load-bearing against PASS.

    Both conflicts are evaluated and combined as a disjunction, so each of
    these facts is required by at least one of them; an unread one must
    surface as SKIP (or as a FAIL the *other* conflict proved without it), and
    never as a clean bill of health. The healthy ``repaired_qbt`` base is what
    makes this sharp — on a wedged base every outcome is FAIL anyway and the
    property would hold for the wrong reason.
    """
    overrides = {_QBT_NEED_FIELDS[n]: _NEVER_READ for n in needs}
    outcome = check(qbt_with(**overrides), arrs).outcome
    assert outcome is not Outcome.PASS, f"PASS with {sorted(needs)} never read"


@pytest.mark.parametrize("arrs", [NO_GOALS, WITH_GOALS], ids=["no-goals", "with-goals"])
@pytest.mark.parametrize(
    "needs", [s for s in _NEED_SUBSETS if not (s & _NULL_IS_A_VALUE)], ids=_subset_id
)
def test_a_qbt_preference_read_as_null_never_passes(needs, arrs):
    """A key present and null is a value we cannot use, not a value.

    Distinct from the property above, and not merely a second spelling of it:
    ``facts.py`` keeps "never read" and "read back as null" apart on purpose,
    so each has to be shown separately to be load-bearing. Coercing a null
    through ``bool()`` or ``int()`` would settle a premise from a setting
    nobody ever set, which is the defaulting this project refuses.

    ``qbt.categories`` is excluded — see ``_NULL_IS_A_VALUE`` and the test
    below it, which is where that exception is stated rather than assumed.
    """
    overrides = {_QBT_NEED_FIELDS[n]: _READ_AS_NULL for n in needs}
    outcome = check(qbt_with(**overrides), arrs).outcome
    assert outcome is not Outcome.PASS, f"PASS with {sorted(needs)} read as null"


def test_a_null_category_map_is_the_one_null_that_can_still_pass():
    """The exception ``_NULL_IS_A_VALUE`` names, asserted rather than assumed.

    Found by the generative property above, which failed on exactly this case
    before the exclusion existed. It is not a defect: a null category map
    means no categories, so none of them can carry a share limit of their own,
    and ``_own_share_limit``'s docstring records what reading that as unknown
    cost — a permanent SKIP for every stack using qBittorrent's default
    categories, including homelab#393 itself.

    No live client reaches this shape today: ``collect_qbt`` builds
    ``categories`` through ``_json_object``, which raises ``bad-response`` on
    anything that is not a JSON object, so a null cannot survive collection.
    ``_no_category_sets_its_own_limit`` handles it anyway and that branch
    deserves a test — but it is defensive code, not a shape qBittorrent sends,
    and a reader should not come away believing otherwise.

    Here so that the exclusion in the property cannot quietly widen: if a
    second need ever joins ``_NULL_IS_A_VALUE``, this test is where it has to
    justify itself.
    """
    assert _NULL_IS_A_VALUE == {"qbt.categories"}
    assert check(qbt_with(categories=_READ_AS_NULL), WITH_GOALS).outcome is Outcome.PASS
    # And the contrast that makes it an exception rather than a blanket rule:
    # never read at all is still undecidable.
    assert check(qbt_with(categories=_NEVER_READ), WITH_GOALS).outcome is Outcome.SKIP


def test_the_healthy_base_really_does_pass():
    """Reachability control for the property above.

    If ``repaired_qbt`` + ``WITH_GOALS`` had stopped passing, every assertion
    in that property would hold trivially and tell us nothing about the needs.
    """
    assert check(repaired_qbt(), WITH_GOALS).outcome is Outcome.PASS


def test_an_unread_arr_fact_can_still_PASS_and_that_is_deliberate():
    """The spec's property 2 is false for the three ``arr.*`` needs, by design.

    The spec says "never PASS with an unknown required fact". Two shapes break
    it, and both are correct:

    * An indexer with seed goals set is dropped from the predicate before its
      protocol is ever consulted — with goals set it cannot leave a torrent
      seeding whatever protocol it speaks, so an unreadable protocol changes
      nothing. ``_indexer_without_seed_criteria`` says as much.
    * ``_lacks_seed_criteria`` is deliberately total rather than three-valued:
      Sonarr reports "no goal set" by omitting the value, so an ``Unknown``
      seed criterion is the ordinary case and not a gap. Treating it as
      undecidable would SKIP on essentially every real stack, including the
      one that motivated the project.

    Encoded as a test rather than left as a comment so that *narrowing* the
    property later is a deliberate act with a failing test behind it.
    """
    with_goals = WITH_GOALS[0].indexers[0]
    unreadable_protocol = replace(
        WITH_GOALS[0],
        indexers=(replace(with_goals, protocol=Unknown("field-absent", "protocol")),),
    )
    assert check(repaired_qbt(), (unreadable_protocol,)).outcome is Outcome.PASS


# ---------------------------------------------------------------------------
# Property 3 — every FAIL carries a non-empty premise set.
# ---------------------------------------------------------------------------


@_SETTINGS
@given(qbt_instances(), st.lists(ARR_INSTANCES, max_size=2).map(tuple))
def test_every_fail_explains_itself(qbt, arrs):
    """A FAIL with no premises is an accusation with no evidence.

    The premise set *is* the explanation in this design — there is no separate
    reasoning trace to fall back on — so an empty one means the CLI prints a
    conflict an operator cannot check. The same holds for SKIP: "could not
    read" has to say what.
    """
    finding = check(qbt, arrs)
    if finding.outcome in (Outcome.FAIL, Outcome.SKIP):
        assert finding.premises, f"{finding.outcome} with no premises"
        assert finding.conflict, f"{finding.outcome} naming no conflict"


@pytest.mark.parametrize(
    ("qbt", "arrs", "expected"),
    [
        (wedged_qbt(), NO_GOALS, Outcome.FAIL),
        (qbt_with(categories=Unknown("field-absent", "categories")), NO_GOALS, Outcome.SKIP),
    ],
)
def test_both_explained_outcomes_are_reachable(qbt, arrs, expected):
    """Reachability control: the property above quantifies over FAIL and SKIP.

    A generator drift that only ever produced PASS would leave it green having
    checked nothing, which is the aggregate-over-empty trap this file opens by
    naming.
    """
    finding = check(qbt, arrs)
    assert finding.outcome is expected
    assert finding.premises


# ---------------------------------------------------------------------------
# Property 4 — every premise a finding reports is a declared one.
# ---------------------------------------------------------------------------

#: Every premise label ``queue_liveness`` may emit. Hand-written: a catalogue
#: derived from the implementation cannot disagree with it.
#:
#: The spec asks for "premises are a subset of declared needs ∪ uses", which is
#: not checkable as written — a premise label is a *derived* name
#: (``qbt.no_global_ratio``), not a need (``qbt.max_ratio_enabled``), and the
#: code publishes no mapping between the two. Closing the label set is the
#: checkable neighbour: it catches a premise invented at runtime, a typo, and a
#: premise added without being declared anywhere.
_PREMISE_LABELS: frozenset[str] = frozenset(
    {
        "qbt.queueing_enabled",
        "qbt.no_slot_for_a_first_download",
        "qbt.max_active_torrents_binds",
        "qbt.slow_exempt_off",
        "qbt.no_global_ratio",
        "qbt.no_global_seed_time",
        # The third release gate (lintarr#32). Sits beside the other two rather
        # than under a route, because no indexer can override it.
        "qbt.no_global_inactive_seed_time",
        # The release action, which defeats all three gates at once (#32).
        "qbt.share_limit_action_frees_no_slot",
        "qbt.no_category_limits",
        "arr.indexer_without_seed_criteria",
        # The three override routes (lintarr#28). Each names its own arr
        # premise rather than reusing the one above, because "sets no goal" and
        # "sets a goal the global cannot override" are different facts with
        # different remedies.
        "arr.indexer_overrides_both_share_limits",
        "arr.indexer_overrides_the_ratio_limit",
        "arr.indexer_overrides_the_seed_time_limit",
    }
)


@_SETTINGS
@given(qbt_instances(), st.lists(ARR_INSTANCES, max_size=2).map(tuple))
def test_no_finding_reports_an_undeclared_premise(qbt, arrs):
    labels = {p.label for p in check(qbt, arrs).premises}
    undeclared = sorted(labels - _PREMISE_LABELS)
    assert not undeclared, f"undeclared premise labels: {undeclared}"


@_SETTINGS
@given(qbt_instances(), st.lists(ARR_INSTANCES, max_size=2).map(tuple))
def test_a_findings_premise_labels_are_unique(qbt, arrs):
    """``conflict_if`` raises on a duplicate label; nothing may reach that."""
    labels = [p.label for p in check(qbt, arrs).premises]
    assert len(labels) == len(set(labels)), f"duplicate premise labels: {labels}"


def test_every_declared_premise_label_is_reachable():
    """Reachability control, and the one that matters most in this file.

    ``labels <= _PREMISE_LABELS`` is true for the empty set, so the property
    above passes unchanged if ``check`` stopped reporting premises entirely.
    Asserting the catalogue is *exhausted* by two known configurations is what
    makes the subset check mean something — and it is the reverse direction
    too: a label deleted from the code but left here fails on this test.
    """
    seen: set[str] = set()
    for qbt, arrs in (
        (wedged_qbt(), NO_GOALS),
        (qbt_with(categories=Unknown("field-absent", "categories")), NO_GOALS),
        (qbt_with(max_active_torrents=0), NO_GOALS),
        # The three override routes. Each needs a stack SEEDING leaves at PASS,
        # which is the whole point of them — with any global limit on, the
        # deferring conjunction cannot fire, so these configurations are the
        # only ones that can reach these labels at all.
        (qbt_with(**SLOTS), OVERRIDES_BOTH),
        (qbt_with(max_seeding_time_enabled=False, **SLOTS), OVERRIDES_RATIO),
        (qbt_with(max_ratio_enabled=False, **SLOTS), OVERRIDES_SEED_TIME),
        # ACTION. Needs a stack every other route leaves at PASS — share
        # limits on and reachable — which is the inverse of all five above.
        (qbt_with(max_ratio_act=2, **SLOTS), NO_GOALS),
    ):
        seen |= {p.label for p in check(qbt, arrs).premises}
    assert seen == _PREMISE_LABELS, (
        f"never reported: {sorted(_PREMISE_LABELS - seen)}; "
        f"reported but undeclared: {sorted(seen - _PREMISE_LABELS)}"
    )


def test_every_conflict_name_is_one_the_cli_explains():
    """A conflict added without a "Therefore" line prints a bare FAIL.

    Renamed from ``..._the_two_the_cli_explains``: there are five of them, and
    the name was the half of this test that still hardcoded the count.

    Not one of the spec's four, but the same class: the CLI keys its
    explanation on ``(invariant, conflict)``, so the set of conflicts a finding
    can carry has to stay in step with the set the CLI can explain.
    """
    from lintarr.clients.qbittorrent.therefore import THEREFORE as _THEREFORE

    explained = {c for inv, c in _THEREFORE if inv == queue_liveness.INVARIANT_ID}
    # Compared against the invariant's own published set, not a second
    # hand-written one. The hardcoded version of this assertion passed
    # unchanged when lintarr#28 added three conflicts to the module and none to
    # the table, which is precisely the failure it was written to catch.
    assert explained == set(queue_liveness.CONFLICTS)
    assert len(queue_liveness.CONFLICTS) == len(set(queue_liveness.CONFLICTS))


@_SETTINGS
@given(STACK_FACTS, DECLARED)
def test_a_findings_instance_is_never_empty(facts, declared):
    """Every finding has to say which instance it is about.

    An operator with a 4K and an anime Sonarr cannot act on a verdict that
    does not name one, and ``StackFacts`` is multi-instance from day one.
    """
    for finding in run_checks(facts, declared=declared):
        assert finding.instance, f"{finding.invariant} finding with no instance"
        assert finding.invariant


def test_a_snapshot_can_produce_findings_of_every_shape_the_property_loops_over():
    """Reachability control for the property above, which loops over findings.

    Hand-built rather than drawn, deliberately: the property needs to know
    that a snapshot carrying a qbt, an arr and an error row yields one
    finding from each path, and a generated snapshot cannot be relied on to
    carry all three at once.
    """
    facts = StackFacts(
        clients=(as_client(wedged_qbt()),),
        arrs=NO_GOALS,
        errors=(ErrorRow("arr[x]", "unreachable", "connection refused"),),
    )
    # Not an arr kind: a failed ``arr[...]`` counts as an attempt at every arr
    # kind, so only a declared non-arr service is left to SKIP as never collected.
    findings = run_checks(facts, declared=frozenset({"deluge"}))
    assert len(findings) >= 3, [f.invariant for f in findings]


def test_the_error_strategy_draws_every_kind_the_alias_admits():
    """Breadth control for ``ERRORS``, which feeds every property above.

    A narrowed generator is the one failure that makes all four properties
    *more* likely to pass: no assertion mentions a kind, so dropping one from
    the draw removes cases silently and the suite stays green over whatever is
    left. The generator therefore reads its values off ``ErrorKind`` rather
    than listing them, and this pins that it did — both that the derivation is
    non-empty and that it matches the alias, since
    ``typing.get_args`` returns ``()`` rather than raising on a shape it does
    not recognise, and ``sampled_from(())`` would then make the properties
    draw no error rows at all.
    """
    assert frozenset(ERROR_KINDS) == frozenset(typing.get_args(ErrorKind.__value__))
    assert len(ERROR_KINDS) >= 4, "the alias has lost kinds, or the derivation broke"

    drawn = set()

    @settings(max_examples=200, deadline=None, suppress_health_check=list(HealthCheck))
    @given(ERRORS)
    def draw(row):
        drawn.add(row.kind)

    draw()
    assert drawn == frozenset(ERROR_KINDS), f"kinds never drawn: {frozenset(ERROR_KINDS) - drawn}"


# ---------------------------------------------------------------------------
# Property 5 — lintarr#83's route gate can cost a FAIL a SKIP and nothing else.
# ---------------------------------------------------------------------------

#: Every route populated, which is the predicate's pre-lintarr#83 reading.
#: The uncategorised route is the only one the gate can leave unproved, so one
#: arr filing without a category turns the gate off entirely — which is what
#: makes this a usable oracle rather than a copy of the implementation.
_EVERY_ROUTE_POPULATED = _ArrRoutes(categories=frozenset(), uncategorised=True)


@_SETTINGS
@given(qbt_instances(), st.lists(ARR_INSTANCES, max_size=2).map(tuple))
def test_the_route_gate_never_resolves_the_action_premise_to_false(qbt, arrs):
    """The guarantee lintarr#83 was taken on, over every shape the strategies draw.

    Reading an arr's download-client categories could in principle *clear* the
    ACTION route — "no arr files there, so nothing wedges" — and that would buy
    a PASS on a stack a hand-added torrent still wedges, which is the objection
    the issue was filed with. It cannot: ``_route_is_populated`` answers True or
    None and never False, so ``_all_of`` can only turn a route's True into None,
    and ``_any_of`` resolves None to False nowhere.

    So the gate is one-directional: a FAIL may become a SKIP, and nothing can
    become a PASS that was not one already.
    """
    gated = _action_frees_no_slot(qbt, _arr_routes(qbt, arrs))
    ungated = _action_frees_no_slot(qbt, _EVERY_ROUTE_POPULATED)
    if gated is False:
        assert ungated is False, "the gate cleared a route the pre-#83 predicate wedged"


@pytest.mark.parametrize(
    ("arrs", "gated", "ungated"),
    [
        (NO_GOALS, None, True),
        (UNCATEGORISED_NO_GOALS, True, True),
    ],
    ids=["arr-files-into-tv", "arr-files-uncategorised"],
)
def test_the_gate_is_reachable_in_both_directions(arrs, gated, ungated):
    """Reachability control: the property above is vacuous on a gate that never fires.

    ``if gated is False`` holds for every example in which the gate never
    withheld anything, so the two rows here state that the withholding happens
    at all — the first is the issue's own stack, where the global action frees
    no slot and only the gate stands between it and a FAIL.
    """
    qbt = qbt_with(**SLOTS, max_ratio_act=2, categories={"tv": {"share_limit_action": "Stop"}})
    assert _action_frees_no_slot(qbt, _arr_routes(qbt, arrs)) is gated
    assert _action_frees_no_slot(qbt, _EVERY_ROUTE_POPULATED) is ungated
