"""Which of an arr's download clients is a given client, shared by arr-aware checks.

Moved out of ``hardlink_futility`` so other checks can match arr to client the
same way. Behaviour and strings are unchanged.

The matcher takes the client's *kind* and its save paths rather than the
``ClientInstance`` they came off, because those two are all it reads.
``queue_liveness`` is why that matters: it is handed a backend-specific
``QbtInstance`` and no neutral instance at all (lintarr#83), and asking it to
build one to query a matcher that never looks at the rest would be ceremony.
"""

from collections.abc import Mapping

from lintarr.facts import Fact, is_known
from lintarr.models import ArrDownloadClient, ArrInstance, ClientInstance

NO_ARR_SENDS_HERE = "no collected arr sends downloads to this client"


def tuple_of[T](fact: Fact[object], kind: type[T]) -> tuple[T, ...] | None:
    """*fact*'s value when it is a readable tuple of *kind*, else ``None``."""
    if not is_known(fact) or not isinstance(fact.value, tuple):
        return None
    if not all(isinstance(item, kind) for item in fact.value):
        return None
    return fact.value


def mapping_of(fact: Fact[object]) -> Mapping[str, object] | None:
    """*fact*'s value when it is a readable mapping, else ``None``.

    Taken on the fact rather than on the instance so a backend holding the
    same fact un-wrapped — ``qbittorrent.save_paths(qbt)`` — asks the question
    the same way instead of re-deciding what "readable" means.
    """
    if not is_known(fact) or not isinstance(fact.value, Mapping):
        return None
    return fact.value


def save_paths_of(instance: ClientInstance) -> Mapping[str, object] | None:
    return mapping_of(instance.common.save_paths)


def arr_label(arr: ArrInstance) -> str:
    return f"{arr.kind}[{arr.name}]"


def is_this_client(
    d: ArrDownloadClient, kind: str, save_paths: Mapping[str, object] | None
) -> bool:
    """Spec step 1. With ``save_paths`` unread, any enabled ``D`` of *kind* may be ``C``."""
    if not d.enabled:
        return False
    if d.implementation.lower() != kind:
        return False
    return save_paths is None or d.category in save_paths


def is_well_formed(d: ArrDownloadClient) -> bool:
    """Every field ``is_this_client`` and ``translate`` read has the type they assume."""
    return (
        isinstance(d.enabled, bool)
        and isinstance(d.implementation, str)
        and isinstance(d.category, str)
        and (d.host is None or isinstance(d.host, str))
    )


def clients_that_are(
    arr: ArrInstance, kind: str, save_paths: Mapping[str, object] | None
) -> tuple[ArrDownloadClient, ...] | str:
    """The arr's download clients that are this client, or why they can't be told."""
    label = arr_label(arr)
    clients = tuple_of(arr.download_clients, ArrDownloadClient)
    if clients is None:
        return f"{label}: its download clients could not be read"
    malformed = [d.name for d in clients if not is_well_formed(d)]
    if malformed:
        return f"{label}: download client {malformed[0]!r} has fields that could not be read"
    return tuple(d for d in clients if is_this_client(d, kind, save_paths))
