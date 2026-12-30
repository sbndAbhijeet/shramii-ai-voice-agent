# Repair call flow

The simulator starts a call only for an active visit whose customer accepts
calls. Each turn carries the call ID, visit ID, history, intent and collected
details. The caller passes the returned state into the next turn.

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
    H -->|Web only| O[Wait for operator]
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
validating the latest details. A full slot keeps its reservation until the
customer selects another hour. LangSmith can trace each graph invocation.
