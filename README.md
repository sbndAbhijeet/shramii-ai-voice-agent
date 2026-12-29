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
