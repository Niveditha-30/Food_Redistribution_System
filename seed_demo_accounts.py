"""
Seed fictional demo NGO and volunteer accounts for the Food Redistribution System.
Run this ONCE from the project folder:
    python seed_demo_accounts.py

All accounts use the password: Demo@123
These are fictional presentation accounts, not real NGOs or people.
"""

import mysql.connector
from werkzeug.security import generate_password_hash
from config import Config

DEMO_PASSWORD = "Demo@123"

NGOS = [
    ("Green Plate Community Kitchen", "Kondapur"),
    ("Hope Food Support Centre", "Madhapur"),
    ("Helping Hands Food Network", "Gachibowli"),
    ("Annadanam Care Foundation", "Kukatpally"),
    ("Feed a Family Trust", "Miyapur"),
    ("Community Meal Support", "Hitech City"),
    ("Happy Homes Food Initiative", "Manikonda"),
    ("CareBridge Relief Centre", "Nallagandla"),
    ("Fresh Start Welfare Group", "Chandanagar"),
    ("Sunrise Community Support", "Serilingampally"),
    ("Share A Meal Foundation", "Jubilee Hills"),
    ("Food for All Centre", "Banjara Hills"),
    ("Little Hearts Support Trust", "Ameerpet"),
    ("Urban Hope Food Collective", "Begumpet"),
    ("Seva Community Kitchen", "Secunderabad"),
    ("Daily Bread Welfare Centre", "Kompally"),
    ("Nourish Community Support", "LB Nagar"),
    ("Kindness Food Relief Group", "Dilsukhnagar"),
    ("People First Care Centre", "Uppal"),
    ("Open Table Welfare Trust", "Tarnaka"),
    ("Care & Share Foundation", "Mehdipatnam"),
    ("New Day Community Kitchen", "Attapur"),
    ("Good Neighbour Food Centre", "Tolichowki"),
    ("Helping Hearts Welfare Group", "Alwal"),
    ("Together We Serve Trust", "KPHB"),
]

VOLUNTEERS = [
    ("Aarav Demo", "Kondapur"),
    ("Diya Demo", "Madhapur"),
    ("Ishaan Demo", "Gachibowli"),
    ("Ananya Demo", "Kukatpally"),
    ("Vihaan Demo", "Miyapur"),
    ("Saanvi Demo", "Hitech City"),
    ("Reyansh Demo", "Manikonda"),
    ("Aadhya Demo", "Nallagandla"),
    ("Advait Demo", "Chandanagar"),
    ("Myra Demo", "Serilingampally"),
    ("Arjun Demo", "Jubilee Hills"),
    ("Ira Demo", "Banjara Hills"),
    ("Kabir Demo", "Ameerpet"),
    ("Anika Demo", "Begumpet"),
    ("Rohan Demo", "Secunderabad"),
    ("Meera Demo", "Kompally"),
    ("Dev Demo", "LB Nagar"),
    ("Tara Demo", "Dilsukhnagar"),
    ("Neil Demo", "Uppal"),
    ("Kiara Demo", "Tarnaka"),
    ("Aditya Demo", "Mehdipatnam"),
    ("Sara Demo", "Attapur"),
    ("Krish Demo", "Tolichowki"),
    ("Navya Demo", "Alwal"),
    ("Rahul Demo", "KPHB"),
]

def main():
    db = mysql.connector.connect(
        host=Config.MYSQL_HOST,
        port=Config.MYSQL_PORT,
        user=Config.MYSQL_USER,
        password=Config.MYSQL_PASSWORD,
        database=Config.MYSQL_DB,
    )
    cursor = db.cursor()

    password_hash = generate_password_hash(DEMO_PASSWORD)
    created = {"ngo": 0, "volunteer": 0}
    skipped = 0

    try:
        for role, records, prefix in (
            ("ngo", NGOS, "ngo"),
            ("volunteer", VOLUNTEERS, "volunteer"),
        ):
            for index, (name, area) in enumerate(records, start=1):
                email = f"{prefix}{index:02d}@example.com"
                phone = str(9000000000 + (100 if role == "ngo" else 200) + index)
                address = f"{area}, Hyderabad, Telangana"

                cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
                if cursor.fetchone():
                    skipped += 1
                    continue

                cursor.execute(
                    """
                    INSERT INTO users
                        (name, email, password, phone, address, role,
                         is_available, reward_points)
                    VALUES (%s, %s, %s, %s, %s, %s, 1, 0)
                    """,
                    (name, email, password_hash, phone, address, role),
                )
                created[role] += 1

        db.commit()
        print("\nDemo account seeding completed.")
        print(f"New NGO accounts created: {created['ngo']}")
        print(f"New volunteer accounts created: {created['volunteer']}")
        print(f"Existing demo emails skipped: {skipped}")
        print(f"Password for all demo accounts: {DEMO_PASSWORD}")
        print("\nNGO login emails: ngo01@example.com through ngo25@example.com")
        print("Volunteer login emails: volunteer01@example.com through volunteer25@example.com")

    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()

if __name__ == "__main__":
    main()
