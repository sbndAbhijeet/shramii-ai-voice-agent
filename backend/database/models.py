
from sqlalchemy import (
    Column, Integer, String, Date, Time, DateTime,
    ForeignKey, Text, Boolean, CheckConstraint,
    Index, func, text
)
from sqlalchemy.orm import relationship

from backend.database.postgres import Base


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(20), unique=True, nullable=False)
    address = Column(Text)
    landmark = Column(String(200))
    do_not_call = Column(Boolean, nullable=False, default=False, server_default=text("false"))

    visits = relationship("Visit", back_populates="customer")


class Technician(Base):
    __tablename__ = "technicians"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(20))
    skills = Column(String(300))
    is_active = Column(Boolean, default=True, nullable=False)

    visits = relationship("Visit", back_populates="technician")


class Visit(Base):
    __tablename__ = "visits"

    id = Column(Integer, primary_key=True, index=True)

    customer_id = Column(
        Integer,
        ForeignKey("customers.id"),
        nullable=False
    )

    technician_id = Column(
        Integer,
        ForeignKey("technicians.id"),
        nullable=True
    )

    visit_date = Column(Date, nullable=False)
    time_slot = Column(String(30), nullable=False)

    appliance = Column(String(100))
    problem_description = Column(Text)

    status = Column(
        String(30),
        default="pending",
        nullable=False
    )

    priority = Column(
        String(20),
        default="normal",
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    customer = relationship("Customer", back_populates="visits")
    technician = relationship("Technician", back_populates="visits")

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'scheduled', "
            "'cancelled', 'rescheduled', 'completed', 'human_handoff')",
            name="valid_visit_status"
        ),
        CheckConstraint(
            "priority IN ('normal', 'high', 'urgent')",
            name="valid_visit_priority"
        ),
        Index(
            "uq_active_technician_slot",
            "technician_id",
            "visit_date",
            "time_slot",
            unique=True,
            postgresql_where=text(
                "technician_id IS NOT NULL "
                "AND status IN ('pending', 'confirmed', 'scheduled')"
            )
        ),
    )


class WaitingList(Base):
    __tablename__ = "waiting_list"

    id = Column(Integer, primary_key=True, index=True)

    customer_id = Column(
        Integer,
        ForeignKey("customers.id"),
        nullable=False
    )

    appliance = Column(String(100))
    preferred_slot = Column(String(30))
    priority = Column(String(20), default="normal")

    status = Column(
        String(20),
        default="waiting",
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class CallResponse(Base):
    __tablename__ = "call_responses"

    id = Column(Integer, primary_key=True, index=True)

    visit_id = Column(
        Integer,
        ForeignKey("visits.id"),
        nullable=False
    )

    input_type = Column(String(30), nullable=False)
    raw_input = Column(Text)
    selected_key = Column(String(10))
    outcome = Column(String(50), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
