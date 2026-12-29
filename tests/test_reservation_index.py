"""Integration check against a seeded local PostgreSQL database."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.database.postgres import engine


def test_duplicate_pending_technician_slot_is_rejected():
    with engine.connect() as db:
        transaction = db.begin()
        try:
            with pytest.raises(IntegrityError):
                db.execute(text("""
                    INSERT INTO visits
                        (customer_id, technician_id, visit_date, time_slot, status, priority)
                    SELECT customer_id, technician_id, visit_date, time_slot,
                           'pending', 'normal'
                    FROM visits
                    WHERE technician_id IS NOT NULL AND status = 'pending'
                    ORDER BY id LIMIT 1
                """))
        finally:
            transaction.rollback()
