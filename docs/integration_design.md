# Booking platform integration

Proposed interface for an existing repair platform. The local simulator
currently runs directly against the agents and databases.

```mermaid
flowchart LR
    P[Booking platform] -->|Visit and waitlist updates| A[Booking adapter]
    A -->|Start eligible calls| G[LangGraph]
    V[Call provider] -->|Keypad, transcript or missed call| A
    G -->|Prompts| V
    G -->|Booking transaction| S[(PostgreSQL)]
    G -->|Transcript and decisions| M[(MongoDB)]
    S -->|Pending events| W[Webhook worker]
    W -->|Booking changes and handoffs| P
```

**Inbound API.** The platform sends `POST /visits` with its visit ID, customer,
appliance, date and requested hour. The adapter checks opt-out before
`POST /calls`. The provider sends signed callbacks to `POST /calls/{id}/input`
with an event ID, input type and reply. The adapter verifies the signature
and rejects duplicate event IDs before invoking the graph.

**Storage.** PostgreSQL links `customers` and `technicians` to `visits`.
`waiting_list` holds customer preferences and `call_responses` records
each reply by visit. A proposed `outbox` table would store outgoing events
in the same transaction as the booking. MongoDB `call_events` records
call IDs, transcripts, extracted fields and decision reasons.

**Delivery and recovery.** The worker sends signed webhooks for confirmations,
cancellations, moves, opt-outs and handoffs. Each carries a unique event ID,
visit ID, status and reason. Retry failed deliveries with backoff and let
the receiver deduplicate by event ID. A slot conflict triggers a fresh
availability check. A missed call retains the reservation. Model failures
route to a human. If MongoDB is unavailable, retry the audit write using
the event ID without repeating the booking transaction.
