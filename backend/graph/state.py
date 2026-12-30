from typing import Any
from typing_extensions import NotRequired, TypedDict



class CallState(TypedDict):
    # Call identification
    call_id: str
    customer_phone: NotRequired[str]
    language: NotRequired[str]
    original_slot: NotRequired[str]
    channel: str

    input_type: NotRequired[str]
    call_stage: NotRequired[str]
    intent: NotRequired[str]
    call_outcome: NotRequired[str]

    # Conversation
    conversation_history: list[dict[str, str]]
    latest_customer_input: str
    final_response: str

    # Customer information
    customer_id: NotRequired[int | None]
    customer_name: NotRequired[str | None]
    customer_address: NotRequired[str | None]
    customer_landmark: NotRequired[str | None]

    # Repair information
    appliance: NotRequired[str | None]
    problem_description: NotRequired[str | None]

    # Booking preferences
    awaiting_slot_choice: NotRequired[bool]
    confirm_after_faq: NotRequired[bool]
    offer_other_times: NotRequired[bool]
    appliance_clarification: NotRequired[str | None]
    policy_after_lookup: NotRequired[str | None]
    booking_query: NotRequired[bool]
    availability_query: NotRequired[bool]
    preferred_date: NotRequired[str | None]
    preferred_time_slot: NotRequired[str | None]
    customer_confirmed: NotRequired[bool]

    # Booking result
    booking_id: NotRequired[int | None]
    booking_status: NotRequired[str | None]
    available_slots: NotRequired[list[str]]
    decision_reason: NotRequired[str | None]
    previous_faq: NotRequired[str | None]
    faq_source: NotRequired[str | None]
    promoted_visit_id: NotRequired[int | None]

    # Agent control and safety
    current_agent: NotRequired[str]
    next_action: NotRequired[str]
    handoff_required: NotRequired[bool]
    handoff_reason: NotRequired[str | None]
    do_not_call: NotRequired[bool]
    detail_extraction: NotRequired[dict[str, Any]]
    unrelated_count: NotRequired[int]
    retry_count: NotRequired[int]
    time_clarification_requested: NotRequired[bool]

    # Diagnostics
    errors: NotRequired[list[str]]
    metadata: NotRequired[dict[str, Any]]
