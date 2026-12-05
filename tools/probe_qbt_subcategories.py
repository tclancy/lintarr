#!/usr/bin/env python3
"""Print which setting decides a subcategory's share-limit action.

Produces the table behind
docs/measurements/2026-12-05-qbt-subcategory-share-limit-action.md. A manual
tool, not a test: it records, it pins nothing. The pins are the subcategory
half of tests/conformance/test_share_limit_actions.py, and both read the same
tables — `tests/conformance/firing.SUBCATEGORY_ACTIONS` and
`SUBCATEGORY_DECIDED_BY` — so the probe cannot drift from them::

    uv run python tools/probe_qbt_subcategories.py

Needs Docker. One container, started by `qbt_with_categories()` with the
subcategory tree already in its config (the 5.2.3 WebAPI can set neither a
category's action nor a subcategory's; see tests/conformance/categories.py).
Each batch adds one complete, peerless torrent per category, arms the global
ratio limit at 0 and waits for every limit to fire — one share-limit pass for
the whole batch.

The last column says whether the observation equals the committed table. A `no`
there is the news: either qBittorrent changed or the table is wrong.
"""

import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))  # the harness lives under tests/, not in the package

from lintarr.clients.qbittorrent.share_limits import effective_action  # noqa: E402
from tests.conformance.categories import qbt_with_categories  # noqa: E402
from tests.conformance.firing import (  # noqa: E402
    FATE_BY_ACTION,
    SUBCATEGORY_ACTIONS,
    SUBCATEGORY_DECIDED_BY,
    Observed,
    arm_ratio_zero,
    disarm,
    expected_fate,
    watch_until_fired,
)
from tests.conformance.image import QBT_IMAGE  # noqa: E402
from tests.conformance.qbt import QbtHarness  # noqa: E402
from tests.conformance.torrents import make_torrent  # noqa: E402
from tests.conformance.watching import SHARE_LIMIT_TIMEOUT, add_settled  # noqa: E402
from tests.fixtures.homelab import qbt_with  # noqa: E402

HEADER = "| category | its own action | decided by | state after | super seeding | matches |"
RULE = "|---|---|---|---|---|---|"

#: `effective_action`'s own answer, printed beside the client's, so the table
#: shows the two agreeing rather than asserting it in prose.
LINTARR_HEADER = "| category | qBittorrent applied | lintarr resolves | agree |"
LINTARR_RULE = "|---|---|---|---|"


def _row(category: str, seen: Observed, global_action: int) -> str:
    fate = expected_fate(category, global_action)
    owner = SUBCATEGORY_DECIDED_BY[category] or "the global"
    agrees = "yes" if seen == fate.observed else f"NO (expected {fate.observed})"
    return (
        f"| {category} | {SUBCATEGORY_ACTIONS[category]} | {owner} "
        f"| {seen.state or 'gone from torrents/info'} "
        f"| {'on' if seen.super_seeding else 'off'} | {agrees} |"
    )


def probe_lintarr(qbt: QbtHarness, global_action: int) -> None:
    """`effective_action` over the live category map, beside what the client did."""
    facts = qbt_with(categories=qbt.categories(), max_ratio_act=global_action)
    rows = []
    for name in SUBCATEGORY_ACTIONS:
        applied = expected_fate(name, global_action).action
        resolved = effective_action(facts, name)
        agree = "yes" if resolved == applied else "NO"
        rows.append(f"| {name} | {applied} | {resolved} | {agree} |")
    print(f"\n### what lintarr resolves from the same map, global {global_action}\n")
    print("\n".join([LINTARR_HEADER, LINTARR_RULE, *rows]))


def probe_batch(qbt: QbtHarness, global_action: int) -> None:
    """Every subcategory's fate at once, under one global action."""
    disarm(qbt, global_action)
    torrents = {
        name: make_torrent(f"probe-sub-{name.replace('/', '-')}-{global_action}")
        for name in SUBCATEGORY_ACTIONS
    }
    for name, t in torrents.items():
        add_settled(qbt, t, complete=True, want="stalledUP", category=name)
    started = time.monotonic()
    arm_ratio_zero(qbt, global_action)
    seen = watch_until_fired(qbt, torrents, SHARE_LIMIT_TIMEOUT)
    named = FATE_BY_ACTION[global_action].name
    took = time.monotonic() - started
    print(f"\n## under global {global_action} ({named}), fired in {took:.1f} s\n")
    print("\n".join([HEADER, RULE, *(_row(name, seen[name], global_action) for name in seen)]))


def main() -> int:
    with TemporaryDirectory(prefix="qbt-subcategories-") as tmp:
        with qbt_with_categories(Path(tmp), SUBCATEGORY_ACTIONS) as qbt:
            print(f"{datetime.now(UTC).isoformat(timespec='seconds')}  image {QBT_IMAGE}")
            print(f"qBittorrent {qbt.version()}")
            print("\ncategories as the endpoint reports them:")
            for name, body in sorted(qbt.categories().items()):
                print(f"  {name}: share_limit_action={body['share_limit_action']!r}")
            qbt.set_prefs({"use_subcategories": True})
            has_flag = "use_subcategories" in qbt.preferences()
            print(f"\nuse_subcategories present in preferences after setting it: {has_flag}")
            for action in (0, 2):
                probe_batch(qbt, action)
                probe_lintarr(qbt, action)
    return 0


if __name__ == "__main__":
    sys.exit(main())
