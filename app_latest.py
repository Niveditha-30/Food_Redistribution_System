
import secrets
from datetime import datetime
from functools import wraps

import mysql.connector
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

from config import Config

app = Flask(__name__)
app.config.from_object(Config)


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_db_connection():
    return mysql.connector.connect(
        host=app.config["MYSQL_HOST"],
        port=3306,
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        database=app.config["MYSQL_DB"]
    )


# ==================================================
# LOGIN REQUIRED
# ==================================================

def login_required(role=None):
    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))

            if role and session.get("role") != role:
                flash("You are not authorized to access this page.")
                return redirect(url_for("dashboard"))

            return function(*args, **kwargs)
        return wrapper
    return decorator


# ==================================================
# HOME
# ==================================================

@app.route("/")
def home():
    return render_template("index.html")


# ==================================================
# REGISTER
# ==================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        raw_password = request.form.get("password", "")
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        role = request.form.get("role", "").strip()

        if not name or not email or not raw_password:
            flash("Please fill in all required fields.")
            return redirect(url_for("register"))

        if len(raw_password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("register"))

        if role not in ["donor", "ngo", "volunteer"]:
            flash("Please select a valid account type.")
            return redirect(url_for("register"))

        if phone and not phone.isdigit():
            flash("Enter a valid phone number.")
            return redirect(url_for("register"))

        password = generate_password_hash(raw_password)

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute("""
                INSERT INTO users
                (name, email, password, phone, address, role)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (name, email, password, phone, address, role))

            db.commit()
            flash("Account created successfully. Please login.")
            return redirect(url_for("login"))

        except mysql.connector.IntegrityError:
            db.rollback()
            flash("This email address is already registered.")
            return redirect(url_for("register"))

        finally:
            cursor.close()
            db.close()

    return render_template("register.html")


# ==================================================
# LOGIN
# ==================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT *
                FROM users
                WHERE email = %s
            """, (email,))

            user = cursor.fetchone()

        finally:
            cursor.close()
            db.close()

        if user and check_password_hash(user["password"], password):

            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]

            return redirect(url_for("dashboard"))

        flash("Invalid email or password.")

    return render_template("login.html")


# ==================================================
# DASHBOARD REDIRECTION
# ==================================================

@app.route("/dashboard")
@login_required()
def dashboard():

    role = session["role"]

    if role == "donor":
        return redirect(url_for("donor_dashboard"))

    if role == "ngo":
        return redirect(url_for("ngo_dashboard"))

    if role == "volunteer":
        return redirect(url_for("volunteer_dashboard"))

    if role == "admin":
        return redirect(url_for("admin_dashboard"))

    return redirect(url_for("home"))


# ==================================================
# PROFILE
# ==================================================

@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        if request.method == "POST":

            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()

            if not name:
                flash("Name cannot be empty.")
            else:
                cursor.execute("""
                    UPDATE users
                    SET name = %s,
                        phone = %s,
                        address = %s
                    WHERE id = %s
                """, (name, phone, address, session["user_id"]))

                db.commit()
                session["name"] = name
                flash("Profile updated successfully.")

        cursor.execute("""
            SELECT id, name, email, phone, address, role
            FROM users
            WHERE id = %s
        """, (session["user_id"],))

        user = cursor.fetchone()

        return render_template("profile.html", user=user)

    finally:
        cursor.close()
        db.close()


# ==================================================
# DONOR DASHBOARD
# ==================================================

@app.route("/donor_dashboard")
@login_required("donor")
def donor_dashboard():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM donations
            WHERE donor_id = %s
            ORDER BY id DESC
        """, (session["user_id"],))

        donations = cursor.fetchall()

        return render_template(
            "donor_dashboard.html",
            donations=donations
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# ADD DONATION
# ==================================================

@app.route("/add_donation", methods=["GET", "POST"])
@login_required("donor")
def add_donation():

    if request.method == "POST":

        food_name = request.form.get("food_name", "").strip()
        food_type = request.form.get("food_type", "").strip()
        quantity = request.form.get("quantity", "").strip()
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()
        expiry_time = request.form.get("expiry_time", "").strip()

        if not all([food_name, quantity, location, expiry_time]):
            flash("Please complete all required donation fields.")
            return redirect(url_for("add_donation"))

        try:
            expiry = datetime.strptime(expiry_time, "%Y-%m-%dT%H:%M")

            if expiry <= datetime.now():
                flash("Collection deadline must be in the future.")
                return redirect(url_for("add_donation"))

        except ValueError:
            flash("Please enter a valid collection deadline.")
            return redirect(url_for("add_donation"))

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute("""
                INSERT INTO donations
                (
                    donor_id, food_name, food_type, quantity,
                    location, description, expiry_time, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'Available')
            """, (
                session["user_id"],
                food_name,
                food_type,
                quantity,
                location,
                description,
                expiry
            ))

            db.commit()
            flash("Food donation published successfully.")

        except Exception as error:
            db.rollback()
            flash("Unable to publish donation: " + str(error))

        finally:
            cursor.close()
            db.close()

        return redirect(url_for("donor_dashboard"))

    return render_template("add_donation.html")


# ==================================================
# NGO DASHBOARD
# ==================================================

@app.route("/ngo_dashboard")
@login_required("ngo")
def ngo_dashboard():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ngo_id = session["user_id"]

        cursor.execute("""
            SELECT
                d.*,
                u.name AS donor_name,
                0 AS match_score,
                '' AS match_reasons
            FROM donations d
            JOIN users u ON d.donor_id = u.id
            WHERE d.status = 'Available'
            AND d.expiry_time > NOW()
            ORDER BY d.expiry_time ASC
        """)

        donations = cursor.fetchall()

        cursor.execute("""
            SELECT
                r.id AS request_id,
                r.request_status,
                r.requested_at,
                d.food_name,
                d.food_type,
                d.quantity,
                d.location
            FROM donation_requests r
            JOIN donations d ON r.donation_id = d.id
            WHERE r.ngo_id = %s
            ORDER BY r.id DESC
        """, (ngo_id,))

        requests = cursor.fetchall()

        cursor.execute("""
            SELECT *
            FROM ngo_requirements
            WHERE ngo_id = %s
            ORDER BY id DESC
        """, (ngo_id,))

        requirements = cursor.fetchall()

        cursor.execute("""
            SELECT
                de.id AS delivery_id,
                de.donation_id,
                de.status,
                de.pickup_verified,
                de.delivery_verified,
                de.delivery_otp,
                d.food_name,
                d.quantity,
                d.location,
                v.name AS volunteer_name
            FROM deliveries de
            JOIN donations d ON de.donation_id = d.id
            JOIN donation_requests r
                ON r.donation_id = de.donation_id
                AND r.ngo_id = %s
                AND r.request_status = 'Approved'
            LEFT JOIN users v ON de.volunteer_id = v.id
            ORDER BY de.id DESC
        """, (ngo_id,))

        deliveries = cursor.fetchall()

        total_available = len(donations)
        total_requests = len(requests)

        pending_requests = sum(
            1 for item in requests
            if item["request_status"] == "Pending"
        )

        cursor.execute("""
            SELECT COUNT(*) AS delivered_count
            FROM deliveries de
            JOIN donation_requests r
                ON r.donation_id = de.donation_id
                AND r.ngo_id = %s
                AND r.request_status = 'Approved'
            WHERE de.status = 'Delivered'
        """, (ngo_id,))

        delivered_count = cursor.fetchone()["delivered_count"]

        cursor.execute("""
            SELECT COUNT(*) AS urgent_count
            FROM donations
            WHERE status = 'Available'
            AND expiry_time > NOW()
            AND expiry_time <= DATE_ADD(NOW(), INTERVAL 24 HOUR)
        """)

        urgent_count = cursor.fetchone()["urgent_count"]

        cursor.execute("""
            SELECT
                DATE_FORMAT(r.requested_at, '%b %Y') AS month,
                COUNT(*) AS total
            FROM donation_requests r
            WHERE r.ngo_id = %s
            AND r.requested_at >= DATE_SUB(NOW(), INTERVAL 6 MONTH)
            GROUP BY
                YEAR(r.requested_at),
                MONTH(r.requested_at),
                DATE_FORMAT(r.requested_at, '%b %Y')
            ORDER BY YEAR(r.requested_at), MONTH(r.requested_at)
        """, (ngo_id,))

        monthly_data = cursor.fetchall()

        return render_template(
            "ngo_dashboard.html",
            donations=donations,
            requests=requests,
            requirements=requirements,
            deliveries=deliveries,
            total_available=total_available,
            total_requests=total_requests,
            pending_requests=pending_requests,
            delivered_count=delivered_count,
            urgent_count=urgent_count,
            monthly_data=monthly_data
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# NGO ADD REQUIREMENT
# ==================================================

@app.route("/add_requirement", methods=["POST"])
@login_required("ngo")
def add_requirement():

    food_type = request.form.get("food_type", "").strip()
    quantity_needed = request.form.get("quantity_needed", "").strip()
    location = request.form.get("location", "").strip()
    description = request.form.get("description", "").strip()

    if not food_type or not quantity_needed or not location:
        flash("Complete the required food requirement details.")
        return redirect(url_for("ngo_dashboard"))

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            INSERT INTO ngo_requirements
            (ngo_id, food_type, quantity_needed, location, description)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            session["user_id"],
            food_type,
            quantity_needed,
            location,
            description
        ))

        db.commit()
        flash("Food requirement published successfully.")

    except Exception as error:
        db.rollback()
        flash("Unable to save requirement: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("ngo_dashboard"))


# ==================================================
# NGO REQUEST DONATION
# ==================================================

@app.route("/request_donation/<int:donation_id>", methods=["POST"])
@login_required("ngo")
def request_donation(donation_id):

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            SELECT id
            FROM donations
            WHERE id = %s
            AND status = 'Available'
            AND expiry_time > NOW()
            FOR UPDATE
        """, (donation_id,))

        donation = cursor.fetchone()

        if not donation:
            db.rollback()
            flash("This donation is no longer available.")
            return redirect(url_for("ngo_dashboard"))

        cursor.execute("""
            INSERT INTO donation_requests
            (donation_id, ngo_id, request_status)
            VALUES (%s, %s, 'Pending')
        """, (donation_id, session["user_id"]))

        cursor.execute("""
            UPDATE donations
            SET status = 'Requested'
            WHERE id = %s
            AND status = 'Available'
        """, (donation_id,))

        if cursor.rowcount != 1:
            raise ValueError("Donation is no longer available.")

        db.commit()
        flash("Food request submitted successfully.")

    except mysql.connector.IntegrityError:
        db.rollback()
        flash("You have already requested this donation.")

    except Exception as error:
        db.rollback()
        flash("Unable to request donation: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("ngo_dashboard"))


# ==================================================
# NGO APPROVE OR REJECT REQUEST
# ==================================================

@app.route("/manage_request/<int:request_id>/<action>", methods=["POST"])
@login_required("ngo")
def manage_request(request_id, action):

    if action not in ["approve", "reject"]:
        flash("Invalid request action.")
        return redirect(url_for("ngo_dashboard"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                r.id,
                r.donation_id,
                r.request_status,
                d.status AS donation_status
            FROM donation_requests r
            JOIN donations d ON r.donation_id = d.id
            WHERE r.id = %s
            AND r.ngo_id = %s
            FOR UPDATE
        """, (request_id, session["user_id"]))

        record = cursor.fetchone()

        if not record or record["request_status"] != "Pending":
            db.rollback()
            flash("Request cannot be changed.")
            return redirect(url_for("ngo_dashboard"))

        if action == "approve":

            if record["donation_status"] != "Requested":
                db.rollback()
                flash("Donation is no longer available.")
                return redirect(url_for("ngo_dashboard"))

            # Only available volunteers without active deliveries
            # can receive a new assignment.

            cursor.execute("""
                SELECT u.id
                FROM users u
                WHERE u.role = 'volunteer'
                AND u.is_available = 1
                AND NOT EXISTS (
                    SELECT 1
                    FROM deliveries de
                    WHERE de.volunteer_id = u.id
                    AND de.status IN ('Assigned', 'Picked Up')
                )
                ORDER BY u.id
                LIMIT 1
                FOR UPDATE
            """)

            volunteer = cursor.fetchone()

            if not volunteer:
                db.rollback()
                flash("No available volunteer. Request remains pending.")
                return redirect(url_for("ngo_dashboard"))

            delivery_otp = str(secrets.randbelow(9000) + 1000)

            cursor.execute("""
                UPDATE donation_requests
                SET request_status = 'Approved'
                WHERE id = %s
                AND ngo_id = %s
                AND request_status = 'Pending'
            """, (request_id, session["user_id"]))

            cursor.execute("""
                UPDATE donations
                SET status = 'Assigned'
                WHERE id = %s
                AND status = 'Requested'
            """, (record["donation_id"],))

            if cursor.rowcount != 1:
                raise ValueError("Could not assign donation.")

            cursor.execute("""
                INSERT INTO deliveries
                (
                    donation_id,
                    volunteer_id,
                    delivery_otp,
                    pickup_verified,
                    delivery_verified,
                    status
                )
                VALUES (%s, %s, %s, 0, 0, 'Assigned')
            """, (
                record["donation_id"],
                volunteer["id"],
                delivery_otp
            ))

            db.commit()
            flash("Request approved and volunteer assigned successfully.")

        else:

            cursor.execute("""
                UPDATE donation_requests
                SET request_status = 'Rejected'
                WHERE id = %s
                AND ngo_id = %s
            """, (request_id, session["user_id"]))

            cursor.execute("""
                SELECT COUNT(*) AS active_count
                FROM donation_requests
                WHERE donation_id = %s
                AND request_status IN ('Pending', 'Approved')
            """, (record["donation_id"],))

            active_count = cursor.fetchone()["active_count"]

            if active_count == 0:
                cursor.execute("""
                    UPDATE donations
                    SET status = 'Available'
                    WHERE id = %s
                    AND status = 'Requested'
                """, (record["donation_id"],))

            db.commit()
            flash("Donation request rejected.")

    except Exception as error:
        db.rollback()
        flash("Unable to process request: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("ngo_dashboard"))


# ==================================================
# VOLUNTEER AVAILABILITY TOGGLE
# ==================================================

@app.route("/toggle_availability", methods=["POST"])
@login_required("volunteer")
def toggle_availability():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT is_available
            FROM users
            WHERE id = %s
            FOR UPDATE
        """, (session["user_id"],))

        user = cursor.fetchone()

        if not user:
            flash("Volunteer account not found.")
            return redirect(url_for("volunteer_dashboard"))

        new_status = 0 if user["is_available"] else 1

        cursor.execute("""
            UPDATE users
            SET is_available = %s
            WHERE id = %s
        """, (new_status, session["user_id"]))

        db.commit()

        if new_status:
            flash("You are now Available for new deliveries.")
        else:
            flash("You are now Unavailable for new deliveries.")

    except Exception as error:
        db.rollback()
        flash("Unable to update availability: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("volunteer_dashboard"))


# ==================================================
# VOLUNTEER DASHBOARD
# ==================================================

@app.route("/volunteer_dashboard")
@login_required("volunteer")
def volunteer_dashboard():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        volunteer_id = session["user_id"]

        cursor.execute("""
            SELECT is_available, reward_points
            FROM users
            WHERE id = %s
        """, (volunteer_id,))

        volunteer_info = cursor.fetchone()

        # Delivery and donor/NGO details.
        # OTP is deliberately NOT selected.

        cursor.execute("""
            SELECT
                de.id AS delivery_id,
                de.donation_id,
                de.status AS delivery_status,
                de.pickup_verified,
                de.delivery_verified,
                de.delivered_at,

                d.food_name,
                d.food_type,
                d.quantity,
                d.location,
                d.description,
                d.expiry_time,
                d.status AS donation_status,

                donor.name AS donor_name,
                donor.phone AS donor_phone,
                donor.email AS donor_email,
                donor.address AS donor_address,

                ngo.name AS ngo_name,
                ngo.phone AS ngo_phone,
                ngo.email AS ngo_email,
                ngo.address AS ngo_address

            FROM deliveries de

            JOIN donations d
                ON de.donation_id = d.id

            JOIN users donor
                ON d.donor_id = donor.id

            JOIN (
                SELECT donation_id, MAX(id) AS latest_request_id
                FROM donation_requests
                WHERE request_status = 'Approved'
                GROUP BY donation_id
            ) latest_r
                ON latest_r.donation_id = d.id

            JOIN donation_requests r
                ON r.id = latest_r.latest_request_id

            JOIN users ngo
                ON r.ngo_id = ngo.id

            WHERE de.volunteer_id = %s
            ORDER BY de.id DESC
        """, (volunteer_id,))

        deliveries = cursor.fetchall()

        assigned_count = len(deliveries)

        delivered_count = sum(
            1 for item in deliveries
            if item["delivery_verified"] == 1
        )

        active_count = sum(
            1 for item in deliveries
            if item["delivery_status"] in ["Assigned", "Picked Up"]
        )

        completed_deliveries = [
            item for item in deliveries
            if item["delivery_verified"] == 1
        ]

        active_deliveries = [
            item for item in deliveries
            if item["delivery_status"] in ["Assigned", "Picked Up"]
        ]

        # Urgent active deliveries: deadline within 24 hours.

        cursor.execute("""
            SELECT
                de.id AS delivery_id,
                d.food_name,
                d.quantity,
                d.location,
                d.expiry_time,
                de.status AS delivery_status
            FROM deliveries de
            JOIN donations d ON de.donation_id = d.id
            WHERE de.volunteer_id = %s
            AND de.status IN ('Assigned', 'Picked Up')
            AND d.expiry_time > NOW()
            AND d.expiry_time <= DATE_ADD(NOW(), INTERVAL 24 HOUR)
            ORDER BY d.expiry_time ASC
        """, (volunteer_id,))

        urgent_deliveries = cursor.fetchall()

        # Monthly contribution history.

        cursor.execute("""
            SELECT
                DATE_FORMAT(delivered_at, '%b %Y') AS month,
                COUNT(*) AS total_deliveries
            FROM deliveries
            WHERE volunteer_id = %s
              AND delivery_verified = 1
              AND delivered_at IS NOT NULL
              AND delivered_at >= DATE_SUB(NOW(), INTERVAL 6 MONTH)
            GROUP BY
                DATE_FORMAT(delivered_at, '%Y-%m'),
                DATE_FORMAT(delivered_at, '%b %Y')
            ORDER BY DATE_FORMAT(delivered_at, '%Y-%m')
        """, (volunteer_id,))

        monthly_impact = cursor.fetchall()

        # Top 10 volunteers leaderboard.

        cursor.execute("""
            SELECT id, name, reward_points
            FROM users
            WHERE role = 'volunteer'
            ORDER BY reward_points DESC, id ASC
            LIMIT 10
        """)

        leaderboard = cursor.fetchall()

        # Current volunteer rank.

        cursor.execute("""
            SELECT COUNT(*) + 1 AS volunteer_rank
            FROM users
            WHERE role = 'volunteer'
            AND reward_points > %s
        """, (volunteer_info["reward_points"],))

        volunteer_rank = cursor.fetchone()["volunteer_rank"]

        return render_template(
            "volunteer_dashboard.html",
            deliveries=deliveries,
            active_deliveries=active_deliveries,
            completed_deliveries=completed_deliveries,
            urgent_deliveries=urgent_deliveries,
            assigned_count=assigned_count,
            delivered_count=delivered_count,
            active_count=active_count,
            volunteer_info=volunteer_info,
            monthly_impact=monthly_impact,
            leaderboard=leaderboard,
            volunteer_rank=volunteer_rank
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# VOLUNTEER CONFIRMS FOOD PICKUP
# NO OTP REQUIRED
# ==================================================

@app.route("/mark_picked_up/<int:delivery_id>", methods=["POST"])
@login_required("volunteer")
def mark_picked_up(delivery_id):

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT id, status, pickup_verified
            FROM deliveries
            WHERE id = %s
            AND volunteer_id = %s
            FOR UPDATE
        """, (delivery_id, session["user_id"]))

        delivery = cursor.fetchone()

        if not delivery:
            db.rollback()
            flash("Delivery not found.")
            return redirect(url_for("volunteer_dashboard"))

        if delivery["status"] != "Assigned":
            db.rollback()
            flash("This delivery cannot be marked as picked up.")
            return redirect(url_for("volunteer_dashboard"))

        cursor.execute("""
            UPDATE deliveries
            SET pickup_verified = 1,
                status = 'Picked Up'
            WHERE id = %s
            AND volunteer_id = %s
            AND status = 'Assigned'
        """, (delivery_id, session["user_id"]))

        if cursor.rowcount != 1:
            raise ValueError("Pickup status could not be updated.")

        db.commit()
        flash("Food pickup confirmed successfully. No OTP was required.")

    except Exception as error:
        db.rollback()
        flash("Unable to update pickup: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("volunteer_dashboard"))


# ==================================================
# FINAL DELIVERY OTP VERIFICATION
# OTP REQUIRED ONLY AT NGO DELIVERY
# ==================================================

@app.route("/verify_otp/<int:delivery_id>", methods=["POST"])
@login_required("volunteer")
def verify_otp(delivery_id):

    entered_otp = request.form.get("otp", "").strip()

    if not entered_otp.isdigit() or len(entered_otp) != 4:
        flash("Enter a valid 4-digit OTP.")
        return redirect(url_for("volunteer_dashboard"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                de.id,
                de.donation_id,
                de.delivery_otp,
                de.pickup_verified,
                de.delivery_verified,
                de.status,
                d.expiry_time

            FROM deliveries de

            JOIN donations d
                ON de.donation_id = d.id

            WHERE de.id = %s
            AND de.volunteer_id = %s

            FOR UPDATE
        """, (delivery_id, session["user_id"]))

        delivery = cursor.fetchone()

        if not delivery:
            db.rollback()
            flash("Delivery not found.")
            return redirect(url_for("volunteer_dashboard"))

        if delivery["delivery_verified"]:
            db.rollback()
            flash("Delivery is already verified.")
            return redirect(url_for("volunteer_dashboard"))

        if not delivery["pickup_verified"] or delivery["status"] != "Picked Up":
            db.rollback()
            flash("Confirm food pickup before verifying final delivery.")
            return redirect(url_for("volunteer_dashboard"))

        saved_otp = str(delivery["delivery_otp"] or "")

        if not secrets.compare_digest(entered_otp, saved_otp):
            db.rollback()
            flash("Incorrect delivery OTP. Please ask the NGO to confirm it.")
            return redirect(url_for("volunteer_dashboard"))

        # Check if the donation is urgent at completion time.
        cursor.execute("""
            SELECT
                CASE
                    WHEN expiry_time > NOW()
                    AND expiry_time <= DATE_ADD(NOW(), INTERVAL 24 HOUR)
                    THEN 1
                    ELSE 0
                END AS is_urgent
            FROM donations
            WHERE id = %s
        """, (delivery["donation_id"],))

        urgency = cursor.fetchone()
        urgent_bonus = 15 if urgency["is_urgent"] else 0

        # 20 points for every successful delivery.
        points_earned = 20 + urgent_bonus

        # Complete delivery and save actual completion time.
        cursor.execute("""
            UPDATE deliveries
            SET delivery_verified = 1,
                status = 'Delivered',
                delivered_at = NOW()
            WHERE id = %s
            AND volunteer_id = %s
            AND status = 'Picked Up'
            AND delivery_verified = 0
        """, (delivery_id, session["user_id"]))

        if cursor.rowcount != 1:
            raise ValueError("Delivery status could not be updated.")

        # Update donation.
        cursor.execute("""
            UPDATE donations
            SET status = 'Delivered'
            WHERE id = %s
        """, (delivery["donation_id"],))

        # Award points only after successful OTP verification.
        # This update is in the same transaction as delivery completion.
        cursor.execute("""
            UPDATE users
            SET reward_points = reward_points + %s
            WHERE id = %s
            AND role = 'volunteer'
        """, (points_earned, session["user_id"]))

        if cursor.rowcount != 1:
            raise ValueError("Volunteer reward points could not be updated.")

        db.commit()

        if urgent_bonus:
            flash(
                "Delivery completed! You earned 35 points "
                "(20 delivery + 15 urgent bonus)."
            )
        else:
            flash("Delivery completed successfully! You earned 20 points.")

    except Exception as error:
        db.rollback()
        flash("Verification failed: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("volunteer_dashboard"))


# ==================================================
# ADMIN DASHBOARD
# ==================================================

@app.route("/admin_dashboard")
@login_required("admin")
def admin_dashboard():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("SELECT COUNT(*) AS total_users FROM users")
        users = cursor.fetchone()

        cursor.execute("SELECT COUNT(*) AS total_donations FROM donations")
        donations = cursor.fetchone()

        cursor.execute("""
            SELECT COUNT(*) AS delivered
            FROM donations
            WHERE status = 'Delivered'
        """)
        delivered = cursor.fetchone()

        return render_template(
            "admin_dashboard.html",
            users=users,
            donations=donations,
            delivered=delivered
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# LOGOUT
# ==================================================

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ==================================================
# RUN APPLICATION
# ==================================================

if __name__ == "__main__":
    app.run(debug=True)
