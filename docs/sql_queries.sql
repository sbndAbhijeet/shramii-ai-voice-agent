
-- Tomorrow's technician schedule

SELECT
    t.name AS technician,
    v.visit_date,
    v.time_slot,
    c.name AS customer,
    c.phone,
    c.address,
    v.appliance,
    v.problem_description,
    v.status
FROM visits v
JOIN customers c ON c.id = v.customer_id
LEFT JOIN technicians t ON t.id = v.technician_id
WHERE v.visit_date = (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date + 1
  AND v.status IN ('confirmed', 'scheduled')
ORDER BY t.name, v.time_slot;
