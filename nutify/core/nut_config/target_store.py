"""Store the targets of the setup wizard without losing the ones already monitored.

History, events and settings refer to a target by id. Running the setup again
therefore updates known targets in place, and a target that is no longer listed
is disabled instead of deleted.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from sqlalchemy import select


def _find_known(rows: List[Dict], values: Dict) -> Optional[Dict]:
    """Return the stored target with the same address, else with the same name."""
    for keys in (('ups_name', 'host', 'port'), ('name', 'ups_name')):
        for row in rows:
            if all(row[key] == values[key] for key in keys):
                return row
    return None


def _unique_name(name: str, taken: set) -> str:
    candidate, suffix = name, 2
    while candidate.lower() in taken:
        candidate = f'{name} {suffix}'
        suffix += 1
    taken.add(candidate.lower())
    return candidate


def store_targets(conn, targets, policies, entries: List[Tuple[Dict, Dict]], timestamp) -> List[int]:
    """Write target and policy values and return the target ids in the same order."""
    unmatched = [dict(row._mapping) for row in conn.execute(
        select(targets.c.id, targets.c.name, targets.c.ups_name, targets.c.host, targets.c.port)
    )]
    known = []
    for values, _ in entries:
        row = _find_known(unmatched, values)
        known.append(row)
        if row is not None:
            unmatched.remove(row)
            # Names are unique: free them first, so that two targets can swap theirs.
            conn.execute(targets.update().where(targets.c.id == row['id']).values(name=f"#{row['id']}"))

    for row in unmatched:
        conn.execute(targets.update().where(targets.c.id == row['id']).values(
            enabled=False, is_primary=False, updated_at=timestamp))

    taken = {row['name'].lower() for row in unmatched}
    stored_ids = []
    for (values, policy), row in zip(entries, known):
        values = {**values, 'name': _unique_name(values['name'], taken), 'updated_at': timestamp}
        if row is None:
            target_id = conn.execute(
                targets.insert().values(created_at=timestamp, **values)
            ).inserted_primary_key[0]
        else:
            target_id = row['id']
            conn.execute(targets.update().where(targets.c.id == target_id).values(**values))

        policy = {**policy, 'updated_at': timestamp}
        updated = conn.execute(policies.update().where(policies.c.target_id == target_id).values(**policy))
        if not updated.rowcount:
            conn.execute(policies.insert().values(target_id=target_id, created_at=timestamp, **policy))
        stored_ids.append(target_id)
    return stored_ids

