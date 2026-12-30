from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


class CustomerDetails(BaseModel):
    name: Optional[str] = None
    phone: str = Field(min_length=7, max_length=20)
    address: Optional[str] = None
    landmark: Optional[str] = None


class BookingDetails(BaseModel):
    appliance: Optional[str] = None
    problem_description: Optional[str] = None
    preferred_date: Optional[date] = None
    preferred_time_slot: Optional[str] = None

    # Whether the customer has explicitly confirmed the booking.
    customer_confirmed: bool = False


class AgentDecision(BaseModel):
    action: Literal[
        "continue",
        "confirm_booking",
        "suggest_alternatives",
        "human_handoff",
        "end_call",
        "opt_out",
    ]

    reason: Optional[str] = None
    response_message: str


class CustomerInput(BaseModel):
    call_id: str
    message: str = ""
    input_type: Literal["text", "keypad", "no_answer"] = "text"


class DetailExtraction(BaseModel):
    """Facts explicitly stated in one English or Hindi customer turn."""

    intent: Literal["confirm", "reschedule", "cancel", "opt_out", "question", "unknown"] = "unknown"
    appliance: Optional[str] = None
    problem_description: Optional[str] = None
    landmark: Optional[str] = None
    preferred_time_slot: Optional[str] = None
    urgent: bool = False
    asks_booking_status: bool = False
    asks_availability: bool = False
    keep_original_slot: bool = False
    retracts_slot: bool = False
    unrelated: bool = False
    ambiguous_time: bool = False
    customer_available: Optional[bool] = None
    faq_question: Optional[str] = None
