"""Explicit migration: pending visits must reserve technician slots too.

Run without --apply for a read-only preflight. --apply changes only the index,
never visit data; existing conflicting visits must be resolved separately.
"""

import argparse

from sqlalchemy import text

from backend.database.postgres import engine


DUPLICATES = text("""
    SELECT technician_id, visit_date, time_slot, count(*) AS visits
    FROM visits
    WHERE technician_id IS NOT NULL
      AND status IN ('pending', 'confirmed', 'scheduled')
    GROUP BY technician_id, visit_date, time_slot
    HAVING count(*) > 1
""")

INDEX_SQL = text("""
    CREATE UNIQUE INDEX uq_active_technician_slot
    ON visits (technician_id, visit_date, time_slot)
    WHERE technician_id IS NOT NULL
      AND status IN ('pending', 'confirmed', 'scheduled')
""")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="replace the reservation index")
    args = parser.parse_args()

    with engine.begin() as db:
        if args.apply:
            # Block concurrent writes while checking and replacing the index.
            db.execute(text("LOCK TABLE visits IN ACCESS EXCLUSIVE MODE"))
        conflicts = db.execute(DUPLICATES).all()
        current = db.execute(text("""
            SELECT indexdef FROM pg_indexes
            WHERE tablename = 'visits' AND indexname = 'uq_active_technician_slot'
        """)).scalar_one_or_none()
        print("Current index:", current or "missing")
        print("Conflicting occupied slots:", len(conflicts))
        for row in conflicts:
            print(tuple(row))
        if not args.apply:
            print("Read-only preflight; no changes made. Use --apply after review.")
            return
        if conflicts:
            raise RuntimeError("Resolve conflicting visits before changing the index")
        if current and "'pending'" in current:
            print("Reservation index already includes pending visits.")
            return
        db.execute(text("DROP INDEX IF EXISTS uq_active_technician_slot"))
        db.execute(INDEX_SQL)
        print("Reservation index now protects pending, confirmed and scheduled visits.")


if __name__ == "__main__":
    main()
