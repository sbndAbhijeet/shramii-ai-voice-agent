
from datetime import date, timedelta

from sqlalchemy import select, func

from backend.database.postgres import SessionLocal
from backend.database.models import (
    Customer,
    Technician,
    Visit,
    WaitingList,
)


def seed_database():
    db = SessionLocal()

    try:
        existing = db.scalar(
            select(func.count()).select_from(Customer)
        )

        if existing:
            print("Database already contains customers.")
            print("Skipping seed to avoid duplicate records.")
            return

        # 1. Create technicians
        technicians = [
            Technician(
                name="Arjun Sharma",
                phone="9000000001",
                skills="AC, Refrigerator, Washing Machine",
            ),
            Technician(
                name="Rahul Verma",
                phone="9000000002",
                skills="Microwave, Refrigerator, AC",
            ),
            Technician(
                name="Suresh Kumar",
                phone="9000000003",
                skills="Washing Machine, Microwave, AC",
            ),
        ]

        db.add_all(technicians)
        db.flush()

        # 2. Existing customers with appointments
        customer_data = [
            ("Amit Patel", "9100000001", "Banjara Hills", "Road No. 12"),
            ("Priya Reddy", "9100000002", "Madhapur", "Near Metro Station"),
            ("Kiran Rao", "9100000003", "Kukatpally", "Near JNTU"),
            ("Sneha Sharma", "9100000004", "Gachibowli", "Near DLF"),
            ("Vikram Singh", "9100000005", "Miyapur", "Near Miyapur Metro"),
            ("Anjali Nair", "9100000006", "Kondapur", "Near Botanical Garden"),
            ("Rohit Das", "9100000007", "Ameerpet", "Near Metro Station"),
            ("Meera Joshi", "9100000008", "Manikonda", "Near Lanco Hills"),
            ("Sanjay Gupta", "9100000009", "Begumpet", "Near Airport Road"),
            ("Divya Iyer", "9100000010", "Nizampet", "Near Bachupally Road"),
        ]

        customers = [
            Customer(
                name=name,
                phone=phone,
                address=address,
                landmark=landmark,
            )
            for name, phone, address, landmark in customer_data
        ]

        db.add_all(customers)
        db.flush()

        # 3. Existing visits for tomorrow
        tomorrow = date.today() + timedelta(days=1)

        appointments = [
            (0, 0, "09:00-10:00", "AC", "Cooling is insufficient"),
            (1, 1, "09:00-10:00", "Refrigerator", "Not cooling properly"),
            (2, 2, "09:00-10:00", "Washing Machine", "Drum is not spinning"),
            (3, 0, "10:00-11:00", "Microwave", "Not heating food"),
            (4, 1, "10:00-11:00", "AC", "Water leakage"),
            (5, 2, "10:00-11:00", "Washing Machine", "Excessive vibration"),
            (6, 0, "11:00-12:00", "Refrigerator", "Unusual noise"),
            (7, 1, "11:00-12:00", "Microwave", "Display not working"),
            (8, 2, "11:00-12:00", "AC", "Remote not responding"),
            (9, 0, "12:00-13:00", "Refrigerator", "Freezer not working"),
        ]

        visits = [
            Visit(
                customer_id=customers[customer_index].id,
                technician_id=technicians[technician_index].id,
                visit_date=tomorrow,
                time_slot=slot,
                appliance=appliance,
                problem_description=problem,
                status="pending",
                priority="normal",
            )
            for (
                customer_index,
                technician_index,
                slot,
                appliance,
                problem,
            ) in appointments
        ]

        db.add_all(visits)

        # 4. Four additional waiting-list customers
        waiting_data = [
            ("Neha Kapoor", "9200000001", "AC", "09:00-10:00"),
            ("Aarav Mehta", "9200000002", "Refrigerator", "10:00-11:00"),
            ("Pooja Shah", "9200000003", "Washing Machine", "11:00-12:00"),
            ("Ravi Teja", "9200000004", "Microwave", "12:00-13:00"),
        ]

        waiting_customers = [
            Customer(
                name=name,
                phone=phone,
                address="Hyderabad",
                landmark="Landmark to be collected",
            )
            for name, phone, _, _ in waiting_data
        ]

        db.add_all(waiting_customers)
        db.flush()

        waiting_list = [
            WaitingList(
                customer_id=waiting_customers[index].id,
                appliance=appliance,
                preferred_slot=slot,
                priority="normal",
                status="waiting",
            )
            for index, (_, _, appliance, slot) in enumerate(waiting_data)
        ]

        db.add_all(waiting_list)

        db.commit()

        print("\nDatabase seeded successfully!")
        print(f"Tomorrow's date: {tomorrow}")
        print(f"Technicians: {len(technicians)}")
        print(f"Existing visits: {len(visits)}")
        print(f"Waiting-list customers: {len(waiting_list)}")
        print(f"Total customers: {len(customers) + len(waiting_customers)}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
