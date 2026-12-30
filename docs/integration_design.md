# Booking platform integration

**Proposal, not implemented.** The booking platform owns customer and visit
intake. The agent service owns call processing and technician-hour allocation
for the visits it manages. The platform consumes the resulting status events
rather than independently allocating those same hours.

```mermaid
flowchart LR
    P[Booking platform] -->|Visit and waitlist updates| A[Booking adapter]
    A -->|Start eligible calls| G[LangGraph]
    V[Call provider] -->|Keypad, transcript or missed call| A
    G -->|Next prompt| A
    A -->|Prompt or transfer| V
    G -->|Booking and outbox transaction| S[(PostgreSQL)]
    G -->|Transcript and decisions| M[(MongoDB)]
    S -->|Pending events| W[Webhook worker]
    W -->|Booking changes and handoffs| P
```

**Inbound API.** The platform sends `POST /visits` with its visit ID, customer,
appliance, date and requested hour. The adapter checks opt-out before
`POST /calls`. The provider sends signed callbacks to `POST /calls/{id}/input`
with an event ID, input type and reply. The adapter verifies the signature,
serializes callbacks per call, and uses a durable inbox keyed by provider
event ID. Redelivery of a completed event returns its recorded result
without advancing the graph again.

**Storage.** PostgreSQL links `customers` and `technicians` to `visits`.
`waiting_list` holds customer preferences and `call_responses` records
each reply by visit. The proposal adds a unique external visit ID mapping,
a callback `inbox` and an `outbox`. A booking change and its outbound event
commit together. MongoDB `call_events` records call IDs, transcripts,
extracted fields and decision reasons. Handoff events also enter the outbox,
without changing the booking.

**Delivery and recovery.** The worker sends signed webhooks for confirmations,
cancellations, moves, opt-outs and handoffs. Each carries a unique event ID,
visit ID, status and reason. Retry failed deliveries with backoff and let
the receiver deduplicate by event ID. A slot conflict triggers a fresh
availability check. A missed call retains the reservation. Model failures
route to a human. If a callback's outcome is uncertain, reconcile its SQL
result and session state before replaying it. Retry failed MongoDB audit
writes by event ID without repeating the booking transaction.
