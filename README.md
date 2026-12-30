# Shramii Voice AI Agent

A local repair-booking simulator for 10 visits tomorrow, 3 technicians and
4 waiting-list customers. It confirms, cancels or reschedules mock visits,
fills released slots and hands uncertain cases to a human. Use the terminal
simulator or the browser phone; neither places real calls.

![Overview of System Architecture](image.png)
[Demo](https://youtu.be/Wg80Gi71e58)

[Architecture](docs/architecture.md) · [Integration design](docs/integration_design.md) ·
[Eight scenario results and submission evidence](docs/scenario_results.md)

## Local setup

From the repository root in PowerShell, start Docker Desktop and create a
virtual environment. The verified local suite used Python 3.14.2.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For a fresh setup, replace the placeholders in `.env` with the local database
credentials from `docker-compose.yml` and your Groq key and model ID. Keep
your existing `.env` if you already have one. Start the databases and wait
for PostgreSQL to report healthy before initializing the schema.

```powershell
docker compose up -d
docker compose ps
python -m scripts.check_databases
python -m scripts.init_db
python -m scripts.seed_data
python -m pytest -q
```

The initial seed creates 10 visits for tomorrow, 3 technicians and 4
waiting customers. Seeding skips an existing customer table with data.
For a repeatable run with a fresh date, the workflow tests use temporary
tables. The [schedule query](docs/sql_queries.sql) lists confirmed and
scheduled visits by technician.

PostgreSQL is the source of truth for customers, technicians, visits, the
waiting list and call responses. Foreign keys link those records; a unique
index prevents two active visits from occupying the same technician-hour.
The final schedule is queried from visits, and a cancellation or move and
any resulting waiting-list promotion commit together. MongoDB groups
transcript, extraction and decision events by call ID so it can store
different event shapes without changing the booking schema. The audit write
is separate from the booking transaction, so the two stores can fail independently.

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

## Architecture and tracing

See the [call flow](docs/architecture.md) and [proposed integration](docs/integration_design.md).
For private LangSmith traces, configure `LANGSMITH_API_KEY` and
`LANGSMITH_PROJECT` in `.env`. Set `LANGSMITH_ENDPOINT` and
`LANGSMITH_WORKSPACE_ID` if required by your workspace. Run
`python -m scripts.trace_workflow` to capture a live booking and a controlled
extraction failure. The script checks the database outcomes and prints the
run IDs for a tracing-only key. A key with read access also allows the script
to verify the traces and print their URLs. The script enables tracing for
those turns only. Set `LANGSMITH_TRACING=true` to trace ordinary simulator calls.

For AWS US, set `LANGSMITH_ENDPOINT=https://aws.api.smith.langchain.com`.
The [scenario results](docs/scenario_results.md) include the verified run IDs.
Run `python -m scripts.show_evidence` to display the demo schedule, saved
responses and MongoDB handoff query. The original trace documents appear
when the local MongoDB instance contains those calls.

## Browser phone demo (PowerShell)

The existing schedule may be dated yesterday relative to tomorrow's demo. Do not reset it. The launcher creates a new SQL schema, verifies its search path, and seeds **only that schema** for tomorrow. Use one worker and loopback only. Each launch creates another isolated fixture.

~~~powershell
.\.venv\Scripts\Activate.ps1
python -m scripts.check_databases
python -m pytest -q -p no:cacheprovider
$env:SHRAMII_OPERATOR_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "Local operator password" -AsSecureString)).Password
$env:OPERATOR_WAIT_SECONDS = '60'
python -m scripts.demo_phone
~~~

Open http://127.0.0.1:8000 and start mock visit **1**. For text-only terminal calls, use **python -m scripts.simulate_call 1**; that command targets your configured database, not the isolated web schema. Natural language uses the configured Groq account. Keypad, known hazards and opt-outs do not require a model call. Browser speech support depends on browser permissions; dictation may use the browser vendor's service. Review dictated text before sending.

**Retention and recovery.** Use fictional inputs. Web calls disable LangSmith tracing. Mongo phone checkpoints expire after 30 minutes from call start; Mongo's TTL monitor deletes asynchronously. Expiration does not erase SQL reservations, opt-outs or the required audit trail. Treat the tab token as a credential. Mock SQL schemas and transcript events remain until the owner removes them after review; there is no automatic audit purge. If SQL succeeds but Mongo fails, inspect schedule, responses and events before taking another action; these stores do not share a transaction. An interrupted web turn can remain blocked rather than replaying it. Transfer timeout is enforced on the next request, including the client's countdown refresh. The demo console is a local same-screen simulation, not a multi-tenant operator service.

### Three-minute recording

| Time | Action and talking point |
|---|---|
| 0:00–0:25 | Show the isolated seed counts. Start visit 1, press 7, then 1. A wrong key is saved; 1 records intent, not a booking. |
| 0:25–1:10 | Say “My air conditioner is not cooling near the temple; which slots are available?” Show extraction and available hours. Reply “Book 09:00-10:00”. Show the decision reason. |
| 1:10–1:45 | Start another call. Ask the inspection fee, then “Does that include parts?” Contrast the grounded answer with an unknown total repair cost. |
| 1:45–2:10 | Accept the transfer with the local operator credential. Show the stopped timer, summary and reply. |
| 2:10–2:40 | Show the previously prepared output of **python -m scripts.show_evidence**: schedule, sample Mongo event and handoff query. |
| 2:40–3:00 | Show the successful LangSmith run and the failed extraction inside the recovered run. Point to the eight-case report and JSONL examples. |

### Twenty-minute technical review

- **0–4 min: trace one turn.** Calling saves the reply; the graph follows the returned route and stops when another user input is needed. Contrast IVR intention with a committed schedule change.
- **4–8 min: explain the trust boundary.** Groq via LangChain extracts facts into a Pydantic schema. Corrections can replace prior facts. The model cannot issue SQL, allocate capacity or invent FAQ prices.
- **8–12 min: defend allocation.** Tomorrow's active reservations occupy a technician-hour; aliases normalize skills, the current visit is excluded from its own conflict check, and allocation rechecks availability inside a transaction. Explain the unique index and oldest eligible waiting entry.
- **12–15 min: defend escalation.** Distinguish missing details, unresolved ambiguity, unknown pricing, model failure and immediate hazards. Operator text does not commit appointments.
- **15–18 min: show evidence.** Explain PostgreSQL temporary-table fixtures vs actual Mongo audit events, model-stub regressions vs recorded live runs, public vs workspace-only traces.
- **18–20 min: acknowledge limits.** No real calls, no distributed transaction, no production identity service. Explain why an uncertain write should be reconciled rather than retried blindly.

### Using the redesigned simulator

Select a visit from the live list, then click **Start call**. The list contains tomorrow's active reservations in this launcher's schema, excluding opted-out customers. **1/2/3/7 are keypad replies, not visit IDs**. Pressing **2** cancels the visit; **End call** only hangs up. Reloading the tab resumes a current call; restarting the launcher starts a different isolated schema, so start a new call rather than reusing an expired session.

The speaker reads new agent and operator replies automatically when enabled. To interrupt playback, switch the speaker off or choose **Dictate reply**. Dictation is push-to-talk: select the recognition language, speak, check the transcription and press **Send**. The mic is not left listening while the agent speaks. Hindi/Hinglish accuracy and installed playback voices depend on the browser/OS; use text if the browser denies microphone access or hears nothing. The operator console appears during transfer; **Accept** stops the countdown. A non-urgent operator reply resumes detail collection, while urgent cases close without making a booking.

**Verification:** All ten visits were started and ended through the browser. A separate automated regression starts every catalog visit, submits an invalid key, ends the call, and checks unavailable visits, opt-out filtering and stale session tokens. A fresh Python 3.14 environment in a temporary clone with the pending submission files overlaid also passed the 41-test suite against the existing local database services. This was not a fresh database installation. Browser testing covered text input, keypad, urgent transfer, speaker toggle, mute and dictation startup; audible output and real spoken-word accuracy were not independently verified.

Choose **English**, **हिन्दी**, or **Hinglish** before starting the call. Change the selector before sending a reply, or type a language-only request such as **Hinglish please**. CLI example: `python -m scripts.simulate_call 1 --language hi`. Customer-entered names, landmarks and appliance terms are not translated. Operator replies are shown and spoken verbatim; operators should reply in the customer's language. Hindi and Hinglish request a Hindi voice; if none is installed the browser controls fallback pronunciation.
