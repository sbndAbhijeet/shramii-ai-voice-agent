# Repair call scenario results

All eight cases passed in `tests/test_workflow.py`. The full suite passed
36 tests on Python 3.14.2. Each case started with 10 pending visits for
tomorrow, 3 technicians and 4 waiting customers in isolated PostgreSQL
tables. The tests used controlled extraction results and captured the events
in memory. They checked the saved responses, booking state and handoff count.

| Case | Customer input | Observed response and reason | PostgreSQL result |
|---|---|---|---|
| 1 | Presses 7 | Asked for 1, 2 or 3 because 7 is invalid. | Saved the input. Visit stayed pending. |
| 2 | No answer | Ended the call because there was no response. | Saved a missed call. Visit stayed pending. |
| 3 | Presses 1, then “Actually, I will not be home” | Asked about rescheduling because the customer withdrew availability. | Original 09:00 visit stayed pending. |
| 4 | “Come sometime after lunch, maybe”, then “Maybe sometime later” | Asked for an exact hour, then handed off because the time remained unclear. | Original visit stayed pending. |
| 5 | Presses 3, asks for 10:00–11:00, then accepts 12:00–13:00 | Offered noon because all three technicians were booked at 10:00. Waited for acceptance. | Original slot stayed reserved until acceptance. The move confirmed the noon visit and scheduled a waiting customer at 09:00. |
| 6 | Reports a burning smell | Handed off immediately because of a potential appliance hazard. | Visit stayed pending. |
| 7 | “How much will the repair cost?” | Acknowledged the missing price and handed off because the FAQ covers only inspection fees. | Visit stayed pending. |
| 8 | “Do not call me again” | Recorded the opt-out and blocked the next call attempt. | Customer opted out. Visit stayed pending. |

## Separate live checks

The first English run prompted for clarification because the slot parser
rejected Groq's `9 to 10 AM` output. After the parser fix, live English and
Hindi calls both confirmed 09:00–10:00. The live repair-price question
produced one `human_handoff` event and a pending visit. The script checked
the SQL responses and the MongoDB events, then rolled back the temporary
PostgreSQL data. MongoDB retains the mock audit records.

Run the controlled suite with `python -m pytest -q`. Run the three live
checks with `python -m scripts.test_live_workflow` and configured Groq
credentials. Both commands require local PostgreSQL. The live script also
requires MongoDB.
