
import mysql.connector
from werkzeug.security import generate_password_hash
from config import Config
from datetime import datetime, timedelta

db = mysql.connector.connect(
    host=Config.MYSQL_HOST,
    port=Config.MYSQL_PORT,
    user=Config.MYSQL_USER,
    password=Config.MYSQL_PASSWORD,
    database=Config.MYSQL_DB
)

cursor = db.cursor(dictionary=True)


# ------------------------------------------------
# 1. CREATE THREE DEMONSTRATION ACCOUNTS
# ------------------------------------------------

accounts = [
    {
        "name": "Green Leaf Restaurant",
        "email": "donor@foodconnect.com",
        "password": "Donor@123",
        "phone": "9876543210",
        "address": "Kondapur, Hyderabad",
        "role": "donor"
    },
    {
        "name": "Helping Hands NGO",
        "email": "ngo@foodconnect.com",
        "password": "Ngo@123",
        "phone": "9876543211",
        "address": "Madhapur, Hyderabad",
        "role": "ngo"
    },
    {
        "name": "Rahul Volunteer",
        "email": "volunteer@foodconnect.com",
        "password": "Volunteer@123",
        "phone": "9876543212",
        "address": "Gachibowli, Hyderabad",
        "role": "volunteer"
    }
]

user_ids = {}

for account in accounts:

    cursor.execute(
        "SELECT id FROM users WHERE email = %s",
        (account["email"],)
    )

    user = cursor.fetchone()

    if user:
        user_id = user["id"]

        # Keep the demonstration account role correct.
        cursor.execute(
            "UPDATE users SET role = %s WHERE id = %s",
            (account["role"], user_id)
        )

    else:
        cursor.execute("""
            INSERT INTO users
            (name, email, password, phone, address, role)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            account["name"],
            account["email"],
            generate_password_hash(account["password"]),
            account["phone"],
            account["address"],
            account["role"]
        ))

        user_id = cursor.lastrowid

    user_ids[account["role"]] = user_id


donor_id = user_ids["donor"]
ngo_id = user_ids["ngo"]
volunteer_id = user_ids["volunteer"]


# ------------------------------------------------
# 2. ADD SAMPLE FOOD DONATIONS
# ------------------------------------------------

sample_food = [
    (
        "Vegetable Rice",
        "Rice",
        "40 meals",
        "Kondapur, Hyderabad",
        "Freshly prepared vegetable rice.",
        3
    ),
    (
        "Chapati and Dal",
        "Indian Meals",
        "30 meals",
        "Madhapur, Hyderabad",
        "Packed chapati and dal meals.",
        8
    ),
    (
        "Idli and Sambar",
        "Breakfast",
        "25 meals",
        "Gachibowli, Hyderabad",
        "Fresh breakfast meals.",
        12
    ),
    (
        "Vegetable Curry",
        "Vegetables",
        "15 kg",
        "Kondapur, Hyderabad",
        "Fresh vegetable curry.",
        24
    ),
    (
        "Packed Lunch",
        "Packed Meals",
        "50 meals",
        "Madhapur, Hyderabad",
        "Fresh packed lunch meals.",
        36
    )
]

food_ids = []

for food in sample_food:

    cursor.execute("""
        SELECT id FROM donations
        WHERE donor_id = %s AND food_name = %s
    """, (donor_id, food[0]))

    existing = cursor.fetchone()

    if existing:
        food_id = existing["id"]

    else:
        expiry = datetime.now() + timedelta(hours=food[5])

        cursor.execute("""
            INSERT INTO donations
            (donor_id, food_name, food_type, quantity,
             location, description, expiry_time, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'Available')
        """, (
            donor_id,
            food[0],
            food[1],
            food[2],
            food[3],
            food[4],
            expiry
        ))

        food_id = cursor.lastrowid

    food_ids.append(food_id)


# ------------------------------------------------
# 3. ADD AN NGO DONATION REQUEST
# ------------------------------------------------

request_food_id = food_ids[0]

cursor.execute("""
    SELECT id FROM donation_requests
    WHERE donation_id = %s AND ngo_id = %s
""", (request_food_id, ngo_id))

if not cursor.fetchone():

    cursor.execute("""
        INSERT INTO donation_requests
        (donation_id, ngo_id)
        VALUES (%s, %s)
    """, (request_food_id, ngo_id))

    cursor.execute("""
        UPDATE donations
        SET status = 'Requested'
        WHERE id = %s
    """, (request_food_id,))


# ------------------------------------------------
# 4. CREATE A VOLUNTEER DELIVERY ASSIGNMENT
# ------------------------------------------------

delivery_food_id = food_ids[1]

cursor.execute("""
    SELECT * FROM deliveries
    WHERE donation_id = %s AND volunteer_id = %s
""", (delivery_food_id, volunteer_id))

if not cursor.fetchone():

    # Check which columns exist in the deliveries table.
    cursor.execute("SHOW COLUMNS FROM deliveries")
    columns = cursor.fetchall()

    available_columns = {
        column["Field"]: column for column in columns
    }

    delivery_values = {
        "donation_id": delivery_food_id,
        "volunteer_id": volunteer_id,
        "status": "Assigned"
    }

    insert_values = {
        key: value for key, value in delivery_values.items()
        if key in available_columns
    }

    required_missing = []

    for column_name, column in available_columns.items():

        if (
            column["Null"] == "NO"
            and column["Default"] is None
            and "auto_increment" not in str(column["Extra"]).lower()
            and column_name not in insert_values
        ):
            required_missing.append(column_name)

    if not required_missing:

        names = ", ".join(insert_values.keys())
        placeholders = ", ".join(["%s"] * len(insert_values))

        cursor.execute(
            f"INSERT INTO deliveries ({names}) VALUES ({placeholders})",
            tuple(insert_values.values())
        )

        print("Volunteer delivery assignment created.")

    else:
        print(
            "Delivery not inserted. Additional required columns:",
            required_missing
        )


# ------------------------------------------------
# 5. SAVE ALL DATA
# ------------------------------------------------

db.commit()

cursor.close()
db.close()

print("\n================================")
print("FOODCONNECT DEMO DATA CREATED")
print("================================")

print("Donor: donor@foodconnect.com")
print("NGO: ngo@foodconnect.com")
print("Volunteer: volunteer@foodconnect.com")

print("\nDemo accounts created successfully!")
