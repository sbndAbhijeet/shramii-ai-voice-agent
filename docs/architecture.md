# Repair call flow

The simulator starts a call only for an active visit whose customer accepts
calls. Each turn carries the call ID, visit ID, history, intent and collected
details. Each graph invocation consumes one customer reply; the graph exits
when it needs another reply, ends the call or records a handoff. It does not
wait for user input inside a node.

```mermaid
flowchart TD
    A[Customer reply] --> C[Calling Agent]
    C -->|1 or 3| P[Ask for details]
    C -->|Invalid key| I[Repeat IVR]
    C -->|No answer| E[End call]
    C -->|Cancel or opt out| D[Decision Agent]
    C -->|Free text| T[Detail Agent]
    T -->|Missing details or first unclear time| P
    T -->|FAQ| R[Retrieve approved answer]
    R -->|Known| Q[Answer and resume current stage]
    R -->|Unknown| H[Human handoff]
    T -->|Urgent, unresolved or extraction failure| H
    T -->|Complete details or revised intent| D
    D -->|Full hour| F[Offer available hours]
    D -->|Requires review| H
    D -->|Committed decision| E
    P --> W[Wait for next reply]
    I --> W
    Q --> W
    F --> W
    C -->|Immediate hazard or turn limit| H
    D -->|Availability inquiry, no write| F
    H -->|Browser handles transfer outside LangGraph| O[Wait for operator]
    O -->|Decline or timeout| E
    O -->|Accept, then reply| J[Resume details or close urgent case]
    C -.-> S[(PostgreSQL responses)]
    D -.-> B[(PostgreSQL bookings and waiting list)]
    H -.-> M[(MongoDB call events)]
    T -.-> M
    R -.-> M
    D -.-> M
    C -.-> M
```

Pressing 1 records intent. Only the Decision Agent can confirm a visit after
validating the latest details. If a requested hour is full, the original
reservation stays in place until the customer explicitly selects an alternate
hour and the scheduler rechecks capacity. PostgreSQL commits the schedule
change and any waiting-list promotion together; MongoDB audit writes are separate.

## Runtime boundaries

| Component | Responsibility |
|---|---|
| Calling Agent | Saves the IVR or text response, including invalid input and missed calls, then routes the turn. |
| Detail Agent | Uses a LangChain prompt and Groq structured output validated by Pydantic. Extracted facts guide the next step; the model cannot write a booking. |
| Decision Agent | Reads the current booking and capacity, offers real alternatives and delegates validated mutations to the transactional scheduler. |
| FAQ and handoff | FAQ answers come from the approved bilingual knowledge base, not generated prices. Unsupported questions and other escalation routes converge on the handoff node. |

The terminal simulator keeps the returned state in memory. The local browser
uses FastAPI: `GET /visits` lists eligible demo reservations and `POST /phone`
handles call and operator actions. MongoDB `phone_sessions` holds the current
state with a 30-minute expiration; revision checks reject stale actions.
Expiring a session does not delete booking or audit history. LangSmith tracing
is available for explicit trace runs; ordinary browser calls disable it.
