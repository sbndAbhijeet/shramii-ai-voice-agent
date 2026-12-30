# Repair call flow

The simulator starts a call only for an active visit whose customer accepts
calls. Each turn carries the call ID, visit ID, history, intent and collected
details. Each graph invocation consumes one customer reply; the graph exits
when it needs another reply, ends the call or records a handoff. It does not
wait for user input inside a node.

## Main Architecture Diagram
```mermaid
flowchart TD
    U[Customer] --> C[Calling Agent]

    C -->|Confirm or reschedule| T[Detail Agent]
    C -->|Cancel| D[Decision Agent]
    C -->|No answer| E[End Call]
    C -->|Invalid key| C

    T --> L[LangChain + Groq]
    L -->|Structured details| D

    T -->|Customer question| R[FAQ Retrieval - RAG]
    R -->|Answer found| U
    R -->|Answer unavailable| H[Human Handoff]

    T -->|Urgent or unclear| H

    D --> S[Transactional Scheduler]
    S -->|Booking updated| E
    S -->|Slot full| A[Offer Available Slots]
    A --> U

    D -->|Requires review| H

    S <--> P[(PostgreSQL)]
    C -.-> P

    C -.-> M[(MongoDB)]
    T -.-> M
    D -.-> M
    H -.-> M
```

## Booking Decision Flow
```mermaid
flowchart TD
    A[Customer Details] --> B[Validate Request]
    B --> C[Check Technician Availability]

    C -->|Available| D[Commit Booking]
    C -->|Full| E[Offer Alternatives]

    E --> F[Customer Selects Slot]
    F --> C

    D --> G[Check Waiting List]
    G --> H[Update Schedule]

    B -->|Unclear or urgent| I[Human Handoff]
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
