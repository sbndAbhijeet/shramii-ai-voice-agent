# Repair call scenario results

**30 December 2026:** All eight assignment cases passed in the
[workflow tests](../tests/test_workflow.py); the full suite passed **91 tests**
on Python 3.14.2. Each case started with 10 pending visits for tomorrow,
3 technicians and 4 waiting customers in isolated PostgreSQL tables. These
tests use controlled model outputs and capture audit events in memory. The
separate checks below cover live Groq extraction and MongoDB readback.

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

Reproduce the scenario matrix with `python -m pytest -q tests/test_workflow.py`
or run the full suite with `python -m pytest -q`. Run the three live
checks with `python -m scripts.test_live_workflow` and configured Groq
credentials. Both commands require local PostgreSQL. The live script also
requires MongoDB.

## LangSmith traces

Both runs were verified in the private `shramii-voice-agent` project on
29 December 2026. The tracing key submitted the runs to AWS US, and the
signed-in dashboard showed both results.

| Run | ID | Observed result |
|---|---|---|
| [Confirmed repair visit](https://aws.smith.langchain.com/public/fc70e2e7-9b37-4e8d-85b5-5b30019a0de2/r/12a773bd-c308-493b-bd5b-52489eea5fea?start_time=2026-12-29T13%3A44%3A05.965376Z) | `12a773bd-c308-493b-bd5b-52489eea5fea` | Live ChatGroq extraction followed by the Decision Agent confirming 09:00–10:00. |
| Extraction failure and handoff | `7d44c913-06a0-4341-9433-6a25f4d90b54` | A controlled extraction exception triggered human handoff. The graph completed its recovery and left the visit pending. |

## Evidence for the demo

Run `python -m scripts.show_evidence` from the project root. The script uses
temporary PostgreSQL tables and controlled extraction to demonstrate a
confirmation and a cancellation. It runs the [schedule query](sql_queries.sql)
before rolling back the fixture. The verified run showed a confirmed AC visit
for Arjun Sharma and a waiting-list AC visit scheduled for Rahul Verma,
both at 09:00–10:00. It also printed the three saved customer responses.

The script reads the original MongoDB events for the two traced calls when
available in the local database. Show the booking's `detail_extraction` document
and `agent_decision` reason, then the failed extraction and `human_handoff`
document. The query below filters for handoffs; its count depends on the
local mock call history.

```javascript
db.call_events.find(
  { event_type: "human_handoff" },
  { _id: 0, call_id: 1, "payload.reason": 1 }
)
```

In LangSmith, open the public booking trace and expand `ChatGroq` and
`decision_agent`. For the private failure trace, open the signed-in
`shramii-voice-agent` project and select **Extraction failure and handoff**.
Show the error inside **Extract and validate repair details** and the
subsequent `human_handoff` node. The graph recovered from the error, so its
outer run shows success. Reviewers need workspace access to open this trace
directly. The demo recording can show the private trace on screen.

## Final submission check (30 December 2026)

| Assignment deliverable | Verification |
|---|---|
| Runnable three-agent text simulation, LangGraph routing and handoff | All eight cases above passed as part of the 91-test suite. The tests use controlled extraction; the live Groq checks above are separate evidence. |
| LangChain extraction and FAQ/price retrieval | Regression tests cover structured extraction, grounded FAQ answers and handoff when no approved answer is available. |
| PostgreSQL and MongoDB evidence | A fresh run of `python -m scripts.show_evidence` showed a confirmed visit, a waiting-list promotion and three saved responses. MongoDB returned the original trace audit documents and 19 mock handoff records. The count varies with local demo history. |
| Setup, flow diagram and one-page integration design | [README](../README.md), [call flow](architecture.md) and [integration design](integration_design.md). The integration design describes a proposed adapter, not deployed endpoints. |
| Ten JSONL samples | [Training examples](../data/training_examples.jsonl); all ten outputs validate against `DetailExtraction`. |
| One successful and one failed LangSmith trace | Both were previously verified in LangSmith. The booking trace is public; the failed extraction trace remains private and reviewer access is unverified. |
| Three-minute demo video | No recording was found in the repository during this check. The README contains a recording outline. |

The final run used the existing local environment. It did not rerun Groq or
upload traces. A prior fresh Python environment check passed before the latest
conversation changes; a fresh install of this final revision was not verified.
