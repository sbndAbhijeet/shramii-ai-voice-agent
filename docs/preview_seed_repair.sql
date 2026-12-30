-- Prepared only. For the original mock seed, visits 4 and 5 have swapped techs.
-- Run only after reviewing the locked pair. Temporary release avoids a unique-key collision.
BEGIN;
DO $$
DECLARE a visits%ROWTYPE; b visits%ROWTYPE;
BEGIN
 SELECT * INTO STRICT a FROM visits WHERE id=4 AND technician_id=1 AND appliance='Microwave' AND status='pending' FOR UPDATE;
 SELECT * INTO STRICT b FROM visits WHERE id=5 AND technician_id=2 AND appliance='AC' AND status='pending' FOR UPDATE;
 IF a.visit_date <> b.visit_date OR a.time_slot <> b.time_slot THEN RAISE EXCEPTION 'Unexpected seed pair'; END IF;
 UPDATE visits SET status='cancelled' WHERE id=4;
 UPDATE visits SET technician_id=1 WHERE id=5;
 UPDATE visits SET technician_id=2,status='pending' WHERE id=4;
END $$;
ROLLBACK; -- Preview only. Change to COMMIT only after verifying the local demo rows.
