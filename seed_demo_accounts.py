"""
Seed fictional demo donor, NGO, and volunteer accounts for the Food Redistribution System.
Run this from the project folder to create or update demo accounts:
    python seed_demo_accounts.py
    python seed_demo_accounts.py --donor-only

NGO and volunteer accounts use the password Demo@123.
Set DEMO_DONOR_PASSWORD to choose the donor passwords; it defaults to Demo@123.
These are fictional presentation accounts, not real NGOs or people.
"""

import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash
from config import Config

DEMO_PASSWORD = "Demo@123"
DEMO_DONOR_PASSWORD = os.environ.get(
    "DEMO_DONOR_PASSWORD", DEMO_PASSWORD
)

DONOR_AREAS = [
    "Kondapur", "Madhapur", "Gachibowli", "Kukatpally", "Miyapur",
    "Hitech City", "Manikonda", "Nallagandla", "Chandanagar",
    "Serilingampally", "Jubilee Hills", "Banjara Hills", "Ameerpet",
    "Begumpet", "Secunderabad", "Kompally", "LB Nagar", "Dilsukhnagar",
    "Uppal", "Tarnaka", "Mehdipatnam", "Attapur", "Tolichowki",
    "Alwal", "KPHB"
]

DONOR_FOODS = [
    "Vegetable Rice", "Chapati and Dal", "Idli and Sambar",
    "Vegetable Curry Meals", "Packed Lunch", "Vegetable Pulao",
    "Lemon Rice Meals", "Fresh Rotis", "Vegetable Biryani",
    "Pongal Breakfast", "Curd Rice", "Tomato Rice",
    "Mixed Vegetable Curry", "Upma Breakfast", "Rice and Dal Meals",
    "Fresh Chapati Meals", "Peas Pulao", "Sambar Rice",
    "Poha Breakfast", "Jeera Rice Meals", "Chole and Rice",
    "Vegetable Khichdi", "Coconut Rice", "Paratha Meals",
    "Fresh Fruit Packs"
]

DEMO_FOOD_IMAGES = [
    "images/demo-meal.svg",
    "images/demo-bread.svg",
    "images/demo-breakfast.svg",
    "images/demo-curry.svg",
    "images/demo-fruit.svg"
]


def image_is_available(food_image):
    if not food_image:
        return False

    if food_image.startswith(("http://", "https://")):
        return True

    static_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "static")
    )
    image_path = os.path.abspath(
        os.path.join(static_root, food_image)
    )

    try:
        return (
            os.path.commonpath((static_root, image_path)) == static_root
            and os.path.isfile(image_path)
        )
    except ValueError:
        return False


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

def main(donor_only=False):
    if not DEMO_DONOR_PASSWORD:
        raise RuntimeError("DEMO_DONOR_PASSWORD cannot be empty.")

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
    donor_created = 0
    donor_updated = 0
    donors_verified = 0
    sample_donations_added = 0
    donation_images_added = 0
    donation_images_preserved = 0
    skipped = 0

    try:
        for index in range(1, 26):
            email = f"donor{index:02d}@example.com"
            name = f"Demo Donor {index:02d}"
            area = DONOR_AREAS[index - 1]
            donor_password_hash = generate_password_hash(
                DEMO_DONOR_PASSWORD
            )

            cursor.execute(
                "SELECT id, role FROM users WHERE email = %s",
                (email,)
            )
            donor = cursor.fetchone()

            if donor:
                if donor[1] != "donor":
                    raise ValueError(
                        f"{email} exists but is not a donor account."
                    )

                donor_id = donor[0]
                cursor.execute(
                    "UPDATE users SET password = %s WHERE id = %s",
                    (donor_password_hash, donor_id)
                )
                donor_updated += 1
            else:
                cursor.execute(
                    """
                    INSERT INTO users
                        (name, email, password, phone, address, role,
                         is_available, reward_points)
                    VALUES (%s, %s, %s, %s, %s, 'donor', 1, 0)
                    """,
                    (
                        name,
                        email,
                        donor_password_hash,
                        str(9000000000 + index),
                        f"{area}, Hyderabad, Telangana"
                    )
                )
                donor_id = cursor.lastrowid
                donor_created += 1

            cursor.execute(
                "SELECT role, password FROM users WHERE id = %s",
                (donor_id,)
            )
            stored_donor = cursor.fetchone()
            if (
                not stored_donor
                or stored_donor[0] != "donor"
                or not check_password_hash(
                    stored_donor[1], DEMO_DONOR_PASSWORD
                )
            ):
                raise RuntimeError(
                    f"Password verification failed for {email}."
                )
            donors_verified += 1

            cursor.execute(
                """
                SELECT id, food_image
                FROM donations
                WHERE donor_id = %s
                ORDER BY id
                """,
                (donor_id,)
            )
            existing_donations = cursor.fetchall()

            if existing_donations:
                for donation_index, donation in enumerate(existing_donations):
                    donation_id, food_image = donation
                    if image_is_available(food_image):
                        donation_images_preserved += 1
                        continue

                    image_path = DEMO_FOOD_IMAGES[
                        (index - 1 + donation_index)
                        % len(DEMO_FOOD_IMAGES)
                    ]
                    cursor.execute(
                        """
                        UPDATE donations
                        SET food_image = %s
                        WHERE id = %s
                          AND (food_image IS NULL OR food_image = %s)
                        """,
                        (image_path, donation_id, food_image)
                    )
                    if cursor.rowcount == 1:
                        donation_images_added += 1
                continue

            expiry_time = (
                datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None)
                + timedelta(days=2)
            )
            cursor.execute(
                """
                INSERT INTO donations
                    (donor_id, food_name, food_type, quantity,
                     location, description, expiry_time, food_image, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Available')
                """,
                (
                    donor_id,
                    DONOR_FOODS[index - 1],
                    "Cooked Meals",
                    "25 meals",
                    f"{area}, Hyderabad",
                    "Demo food donation for local redistribution.",
                    expiry_time,
                    DEMO_FOOD_IMAGES[(index - 1) % len(DEMO_FOOD_IMAGES)]
                )
            )
            sample_donations_added += 1
            donation_images_added += 1

        if not donor_only:
            for role, records, prefix in (
                ("ngo", NGOS, "ngo"),
                ("volunteer", VOLUNTEERS, "volunteer"),
            ):
                for index, (name, area) in enumerate(records, start=1):
                    email = f"{prefix}{index:02d}@example.com"
                    phone = str(
                        9000000000
                        + (100 if role == "ngo" else 200)
                        + index
                    )
                    address = f"{area}, Hyderabad, Telangana"

                    cursor.execute(
                        "SELECT id FROM users WHERE email = %s",
                        (email,)
                    )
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
        print(f"Donor accounts created: {donor_created}")
        print(f"Existing donor passwords reset: {donor_updated}")
        print(f"Donor passwords verified: {donors_verified}")
        print(f"Sample donations added: {sample_donations_added}")
        print(f"Missing donation images added: {donation_images_added}")
        print(f"Existing donation images preserved: {donation_images_preserved}")

        if not donor_only:
            print(f"New NGO accounts created: {created['ngo']}")
            print(f"New volunteer accounts created: {created['volunteer']}")
            print(f"Existing demo emails skipped: {skipped}")
            print(f"Password for NGO/volunteer accounts: {DEMO_PASSWORD}")
            print("\nNGO login emails: ngo01@example.com through ngo25@example.com")
            print("Volunteer login emails: volunteer01@example.com through volunteer25@example.com")

    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()

if __name__ == "__main__":
    main(donor_only="--donor-only" in sys.argv)
