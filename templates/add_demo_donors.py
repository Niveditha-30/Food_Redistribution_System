
from datetime import datetime, timedelta

import mysql.connector
from werkzeug.security import generate_password_hash
from config import Config

db = mysql.connector.connect(
    host=Config.MYSQL_HOST,
    port=3306,
    user=Config.MYSQL_USER,
    password=Config.MYSQL_PASSWORD,
    database=Config.MYSQL_DB
)

cursor = db.cursor()

donors = [
    ("Rahul Sharma", "rahul.demo@foodbridge.com", "9876500001", "Kondapur"),
    ("Priya Reddy", "priya.demo@foodbridge.com", "9876500002", "Madhapur"),
    ("Arjun Kumar", "arjun.demo@foodbridge.com", "9876500003", "Gachibowli"),
    ("Sneha Rao", "sneha.demo@foodbridge.com", "9876500004", "Kukatpally"),
    ("Kiran Varma", "kiran.demo@foodbridge.com", "9876500005", "Miyapur"),
    ("Ananya Gupta", "ananya.demo@foodbridge.com", "9876500006", "Hitech City"),
    ("Vikram Reddy", "vikram.demo@foodbridge.com", "9876500007", "Manikonda"),
    ("Divya Sharma", "divya.demo@foodbridge.com", "9876500008", "Nallagandla"),
    ("Rohit Mehta", "rohit.demo@foodbridge.com", "9876500009", "Begumpet"),
    ("Meera Nair", "meera.demo@foodbridge.com", "9876500010", "Ameerpet"),
    ("Sanjay Rao", "sanjay.demo@foodbridge.com", "9876500011", "Jubilee Hills"),
    ("Pooja Verma", "pooja.demo@foodbridge.com", "9876500012", "Secunderabad")
]

foods = [
    ("Vegetable Rice", "Vegetarian", "40 meals"),
    ("Chapati and Curry", "Vegetarian", "25 meals"),
    ("Fresh Idli", "Vegetarian", "50 pieces"),
    ("Tomato Rice", "Vegetarian", "30 meals"),
    ("Fruit Packets", "Fruits", "20 packets"),
    ("Veg Biryani", "Vegetarian", "35 meals"),
    ("Lemon Rice", "Vegetarian", "25 meals"),
    ("Fresh Bread", "Bakery", "40 pieces"),
    ("Curd Rice", "Vegetarian", "20 meals"),
    ("Biscuits and Snacks", "Snacks", "30 packets"),
    ("Dal Rice", "Vegetarian", "25 meals"),
    ("Fresh Food Packets", "Mixed", "35 meals")
]

password_hash = generate_password_hash("Demo@12345")

created = 0

try:
    for i, donor in enumerate(donors):

        name, email, phone, address = donor

        cursor.execute(
            "SELECT id FROM users WHERE email = %s",
            (email,)
        )
        existing = cursor.fetchone()

        if existing:
            donor_id = existing[0]
        else:
            cursor.execute("""
                INSERT INTO users
                (name, email, password, phone, address, role)
                VALUES (%s, %s, %s, %s, %s, 'donor')
            """, (
                name,
                email,
                password_hash,
                phone,
                address
            ))

            donor_id = cursor.lastrowid
            created += 1

        cursor.execute("""
            SELECT id FROM donations
            WHERE donor_id = %s
            LIMIT 1
        """, (donor_id,))

        if cursor.fetchone():
            continue

        food_name, food_type, quantity = foods[i]

        expiry = datetime.now() + timedelta(days=2 + i % 4)

        cursor.execute("""
            INSERT INTO donations
            (
                donor_id, food_name, food_type, quantity,
                location, description, expiry_time, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'Available')
        """, (
            donor_id,
            food_name,
            food_type,
            quantity,
            address + ", Hyderabad",
            "Demo food donation for FoodBridge presentation.",
            expiry
        ))

    db.commit()

    print("Demo donor setup completed!")
    print("New donor accounts created:", created)
    print("Demo login password: Demo@12345")

except Exception as error:
    db.rollback()
    print("Error:", error)

finally:
    cursor.close()
    db.close()
