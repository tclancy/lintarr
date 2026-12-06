"""One mutation round for lintarr#83, for ``docs/83-the-global-route-needs-evidence.md``.

Every mutant breaks one half of what the gate is supposed to guarantee: that an
unproved route is *unknown* and never empty, that the evidence is read from the
right fields, that the FAIL's sentence names only routes the FAIL rests on, and
that the SKIP's sentence fires exactly where it is true. The round is only
evidence if every one of them turns the suite red. Run as::

    python3 docs/83-mutation-round.py <repo root>

It edits files in ``src/`` and restores them with ``git checkout --`` in a
``finally``, re-running the control after each restore, and refuses to start
when ``src/`` or ``tests/`` has uncommitted changes. It is demo scaffolding;
nothing in ``src/`` or ``tests/`` imports it.
"""

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(sys.argv[1])
QL = "src/lintarr/clients/qbittorrent/queue_liveness.py"
TESTS = [
    "tests/invariants/test_share_limit_action.py",
    "tests/invariants/test_queue_liveness.py",
    "tests/test_needs_are_load_bearing.py",
    "tests/test_properties.py",
]

MUTANTS = [
    (
        "an unproved route reads as empty, not unknown",
        QL,
        "    return True if arr_routes.uncategorised else None",
        "    return True if arr_routes.uncategorised else False",
    ),
    (
        "the gate is off: every route counts, as before #83",
        QL,
        """    if category != UNCATEGORISED:
        return True
    return True if arr_routes.uncategorised else None""",
        """    if category != UNCATEGORISED:
        return True
    return True""",
    ),
    (
        "an arr filing with no category is not evidence",
        QL,
        "            uncategorised = uncategorised or d.category == UNCATEGORISED",
        "            uncategorised = uncategorised or False",
    ),
    (
        "the post-import category is not a route",
        QL,
        "(d.category, d.imported_category)",
        "(d.category,)",
    ),
    (
        "an arr's own category is not added to the routes",
        QL,
        "    return tuple(dict.fromkeys((UNCATEGORISED, *named, *sorted(arr_routes.categories))))",
        "    return tuple(dict.fromkeys((UNCATEGORISED, *named)))",
    ),
    (
        "the FAIL names routes on the ungated state",
        QL,
        "    if _frees_no_slot_on_a_populated_route(qbt, category, arr_routes) is not True:",
        "    if _frees_no_slot_in(qbt, category) is not True:",
    ),
    (
        "the SKIP says nothing about the global route",
        QL,
        """    if _frees_no_slot_in(qbt, UNCATEGORISED) is not True:
        return finding
    detail = _NO_TORRENT_KNOWN_TO_BE_UNCATEGORISED""",
        """    if _frees_no_slot_in(qbt, UNCATEGORISED) is not True:
        return finding
    return finding""",
    ),
    (
        "the SKIP sentence fires on a global that releases too",
        QL,
        """    if _frees_no_slot_in(qbt, UNCATEGORISED) is not True:
        return finding
    detail""",
        """    if False:
        return finding
    detail""",
    ),
    (
        "an arr whose download clients are unreadable counts as no evidence at all",
        QL,
        """        clients = clients_that_are(arr, KIND, paths)
        if isinstance(clients, str):
            continue""",
        """        clients = clients_that_are(arr, KIND, paths)
        if isinstance(clients, str):
            uncategorised = True
            continue""",
    ),
]


def run_tests() -> tuple[int, str]:
    r = subprocess.run(
        ["uv", "run", "--quiet", "--frozen", "pytest", "-q", *TESTS],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    tail = [ln for ln in r.stdout.strip().splitlines() if ln.strip()][-1]
    # The run time is the one part of pytest's summary that differs every run,
    # and this round's output is captured into a doc. Drop it.
    return r.returncode, re.sub(r" in [0-9.]+s$", "", tail)


def restore(path: str) -> None:
    subprocess.run(["git", "checkout", "--", path], cwd=REPO, check=True)


def main() -> int:
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", "src", "tests"],
        cwd=REPO,
        capture_output=True,
        text=True,
    ).stdout
    if dirty.strip():
        print("refusing to mutate a dirty tree:\n" + dirty)
        return 2

    code, tail = run_tests()
    print(f"{'CONTROL (no mutation)':<58} {'GREEN' if code == 0 else 'RED':<8} {tail}")
    if code != 0:
        return 2

    survived = []
    for name, rel, old, new in MUTANTS:
        path = REPO / rel
        src = path.read_text()
        assert src.count(old) == 1, f"{name}: {src.count(old)} matches in {rel}"
        path.write_text(src.replace(old, new))
        try:
            code, tail = run_tests()
        finally:
            restore(rel)
        verdict = "KILLED" if code != 0 else "SURVIVED"
        if code == 0:
            survived.append(name)
        print(f"{name:<58} {verdict:<8} {tail}")
        control, _ = run_tests()
        assert control == 0, "control went red after restoring; aborting"

    print()
    print("survivors:", ", ".join(survived) if survived else "none")
    return 1 if survived else 0


sys.exit(main())
