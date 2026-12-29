# Shramii Voice AI Agent

## Booking decisions

For an existing local database, run `python -m scripts.migrate_opt_out` once
before starting calls. It adds the customer-level opt-out flag. Fresh databases
created with `python -m scripts.init_db` already have it.

Run `python -m pytest -q` against local PostgreSQL. The reservation test needs a
seeded pending visit. The decision tests create their own temporary tables,
seed tomorrow's appointments and roll back the fixture after each test.

The scheduler checks pending, confirmed and scheduled visits for conflicts.
It prefers the assigned technician when qualified and available, then the
lowest eligible technician ID. A full hour triggers an offer that requires
a new customer choice. A cancellation or move releases the old hour to the
first qualified waiting customer who requested it, ordered by creation time
and then entry ID. PostgreSQL commits the booking and waiting-list change
together. The agent writes the reason to MongoDB after that commit.

## FAQ and prices

The simulator uses a mock ₹199 inspection fee in `data/knowledge_base/faq.json`.
The FAQ lookup normalizes the customer's question and retrieves a matching
English or Hindi entry as a LangChain document. It returns the approved text
and logs the entry ID in MongoDB. Unsupported questions, including total
repair costs, request human help. Run `python -m pytest -q tests/test_faq.py`
to test retrieval and escalation locally.

## Text call simulator

With PostgreSQL and MongoDB running and the demo data seeded, run
`python -m scripts.simulate_call 1` for mock visit 1. Substitute another
active visit ID if needed. Free-text replies use the configured Groq model
(`GROQ_API_KEY` and `GROQ_MODEL` in `.env`). Press Enter on an empty line
to simulate a missed call. Confirming, rescheduling, cancelling or opting
out writes to the local demo database.

The simulator passes the returned state into the next LangGraph invocation.
Each invocation consumes one reply and stops at a prompt, an ended call or a
human handoff. The running process holds the conversation state. PostgreSQL
stores responses and bookings. MongoDB stores the audit trail, including
handoffs visible with `db.call_events.find({event_type: "human_handoff"})`.

Run `python -m pytest -q tests/test_workflow.py` to exercise the eight
assignment cases with controlled model outputs and isolated PostgreSQL data.

See [scenario results](docs/scenario_results.md) for the outcomes. To run
the separate live English, Hindi and repair-price checks, use
`python -m scripts.test_live_workflow`. It sends three mock replies to Groq,
rolls back the temporary SQL fixtures and retains the MongoDB audit events.

The ten examples in `data/training_examples.jsonl` pair each customer reply
with the expected `DetailExtraction` fields. Omitted fields take the schema
defaults. These are examples for review and evaluation.
