import os
import re
import secrets
import csv
import io
from datetime import datetime, timedelta, timezone
from functools import wraps

import mysql.connector
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, Response
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from config import Config


app = Flask(__name__)
app.config.from_object(Config)
csrf = CSRFProtect(app)


# ==================================================
# FOOD IMAGE UPLOAD CONFIGURATION
# ==================================================

UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def allowed_image(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS
    )


# ==================================================
# FOOD DEADLINE URGENCY LEVELS
# ==================================================

def get_food_urgency(expiry_time):
    if not expiry_time:
        return {
            "urgency_level": "Deadline unavailable",
            "urgency_class": "urgency-normal",
            "time_remaining": "Deadline unavailable"
        }

    remaining_seconds = (expiry_time - datetime.now()).total_seconds()

    if remaining_seconds <= 0:
        return {
            "urgency_level": "Expired",
            "urgency_class": "urgency-expired",
            "time_remaining": "Deadline passed"
        }

    total_minutes = int(remaining_seconds // 60)
    days, remainder = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(remainder, 60)

    if days:
        remaining_text = f"{days}d {hours}h remaining"
    elif hours:
        remaining_text = f"{hours}h {minutes}m remaining"
    else:
        remaining_text = f"{minutes}m remaining"

    if remaining_seconds <= 3 * 60 * 60:
        level, css_class = "Critical", "urgency-critical"
    elif remaining_seconds <= 12 * 60 * 60:
        level, css_class = "Urgent", "urgency-urgent"
    elif remaining_seconds <= 24 * 60 * 60:
        level, css_class = "Approaching", "urgency-approaching"
    else:
        level, css_class = "Normal", "urgency-normal"

    return {
        "urgency_level": level,
        "urgency_class": css_class,
        "time_remaining": remaining_text
    }


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_db_connection():
    return mysql.connector.connect(
        host=app.config["MYSQL_HOST"],
        port=app.config["MYSQL_PORT"],
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        database=app.config["MYSQL_DB"]
    )


def ensure_donation_extension_columns(cursor):
    columns = {
        "donation_type": "VARCHAR(30) NOT NULL DEFAULT 'cooked'",
        "storage_condition": "VARCHAR(255) NULL",
        "shelf_life": "VARCHAR(100) NULL"
    }

    for column_name, definition in columns.items():
        cursor.execute(
            "SHOW COLUMNS FROM donations LIKE %s",
            (column_name,)
        )

        if not cursor.fetchone():
            cursor.execute(
                f"ALTER TABLE donations ADD COLUMN {column_name} {definition}"
            )


def ensure_pickup_scheduling_columns(cursor):
    additions = [
        ("donations", "preferred_pickup_at", "DATETIME NULL"),
        ("deliveries", "scheduled_pickup_at", "DATETIME NULL"),
        (
            "deliveries",
            "pickup_schedule_status",
            "VARCHAR(20) NOT NULL DEFAULT 'Pending'"
        )
    ]

    for table_name, column_name, definition in additions:
        cursor.execute(
            f"SHOW COLUMNS FROM {table_name} LIKE %s",
            (column_name,)
        )

        if not cursor.fetchone():
            cursor.execute(
                f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"
            )


def ensure_delivery_otp_columns(cursor):
    additions = [
        ("otp_failed_attempts", "INT NOT NULL DEFAULT 0"),
        ("otp_locked_until", "DATETIME NULL")
    ]

    for column_name, definition in additions:
        cursor.execute(
            "SHOW COLUMNS FROM deliveries LIKE %s",
            (column_name,)
        )

        if not cursor.fetchone():
            cursor.execute(
                f"ALTER TABLE deliveries ADD COLUMN {column_name} {definition}"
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
# SMART DONATION MATCHING
# ==================================================

def get_text_match_score(value1, value2):

    words1 = set(
        re.findall(r"[a-z0-9]+", str(value1 or "").lower())
    )

    words2 = set(
        re.findall(r"[a-z0-9]+", str(value2 or "").lower())
    )

    if not words1 or not words2:
        return 0

    if words1.issubset(words2) or words2.issubset(words1):
        return 1

    common_words = words1.intersection(words2)

    return len(common_words) / min(len(words1), len(words2))


def get_quantity_match_score(donation_quantity, required_quantity):

    pattern = r"(\d+(?:\.\d+)?)\s*([a-zA-Z]+)?"

    donation_match = re.search(
        pattern, str(donation_quantity or "").lower()
    )

    requirement_match = re.search(
        pattern, str(required_quantity or "").lower()
    )

    if not donation_match or not requirement_match:
        return 0

    donation_amount = float(donation_match.group(1))
    required_amount = float(requirement_match.group(1))

    donation_unit = (donation_match.group(2) or "").lower()
    required_unit = (requirement_match.group(2) or "").lower()

    if donation_unit.endswith("s"):
        donation_unit = donation_unit[:-1]

    if required_unit.endswith("s"):
        required_unit = required_unit[:-1]

    if donation_unit and required_unit:
        if donation_unit != required_unit:
            return 0

    if required_amount <= 0:
        return 0

    return min(donation_amount / required_amount, 1)


def calculate_donation_match(donation, requirements):

    best_score = 0
    best_reasons = []

    for requirement in requirements:

        food_score = get_text_match_score(
            str(donation.get("food_name") or "") + " " +
            str(donation.get("food_type") or ""),
            requirement.get("food_type")
        )

        location_score = get_text_match_score(
            donation.get("location"),
            requirement.get("location")
        )

        quantity_score = get_quantity_match_score(
            donation.get("quantity"),
            requirement.get("quantity_needed")
        )

        score = round(
            food_score * 50
            + location_score * 30
            + quantity_score * 20
        )

        reasons = []

        if food_score > 0:
            reasons.append(
                "Food type matches: " + str(requirement["food_type"])
            )

        if location_score > 0:
            reasons.append(
                "Location matches: " + str(requirement["location"])
            )

        if quantity_score > 0:
            reasons.append(
                "Quantity compatibility: "
                + str(round(quantity_score * 100)) + "%"
            )

        if score > best_score:
            best_score = score
            best_reasons = reasons

    return best_score, best_reasons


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
            """, (
                name, email, password,
                phone, address, role
            ))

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
# LOGIN WITH ROLE SELECTOR
# ==================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        selected_role = request.form.get("role", "").strip().lower()

        valid_roles = ["donor", "ngo", "volunteer", "admin"]

        if selected_role not in valid_roles:
            flash("Please select a valid account type.")
            return redirect(url_for("login"))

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

        if (
            user
            and check_password_hash(user["password"], password)
            and user["role"] == selected_role
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]

            return redirect(url_for("dashboard"))

        flash("Invalid email, password, or selected account type.")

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
                """, (
                    name, phone, address,
                    session["user_id"]
                ))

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

        cursor.execute("""
            SELECT
                r.id AS request_id,
                r.requested_at,
                d.food_name,
                d.quantity,
                d.location,
                ngo.name AS ngo_name
            FROM donation_requests r
            JOIN donations d ON d.id = r.donation_id
            JOIN users ngo ON ngo.id = r.ngo_id
            WHERE d.donor_id = %s
              AND r.request_status = 'Pending'
            ORDER BY r.id DESC
        """, (session["user_id"],))

        pending_requests = cursor.fetchall()

        cursor.execute("""
            SELECT reward_points
            FROM users
            WHERE id = %s
        """, (session["user_id"],))

        donor_rewards = cursor.fetchone() or {"reward_points": 0}
        donor_points = donor_rewards.get("reward_points") or 0

        donor_badge = (
            "Food Champion" if donor_points >= 200 else
            "Community Supporter" if donor_points >= 100 else
            "Food Saver" if donor_points >= 30 else "New Donor"
        )

        return render_template(
            "donor_dashboard.html",
            donations=donations,
            pending_requests=pending_requests,
            donor_points=donor_points,
            donor_badge=donor_badge
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# EXPORT IMPACT REPORT
# ==================================================

@app.route("/export_impact_report")
@login_required()
def export_impact_report():

    if session.get("role") not in ("donor", "admin"):
        flash("Only donors and administrators can export impact reports.")
        return redirect(url_for("dashboard"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        ensure_donation_extension_columns(cursor)

        query = """
            SELECT d.id, d.food_name, d.food_type, d.donation_type,
                   d.quantity, d.location, d.storage_condition, d.shelf_life,
                   d.status, d.expiry_time, u.name AS donor_name,
                   de.status AS delivery_status, de.delivery_verified,
                   de.delivered_at, volunteer.name AS volunteer_name
            FROM donations d
            LEFT JOIN users u ON u.id = d.donor_id
            LEFT JOIN deliveries de ON de.donation_id = d.id
            LEFT JOIN users volunteer ON volunteer.id = de.volunteer_id
        """

        params = ()

        if session.get("role") == "donor":
            query += " WHERE d.donor_id = %s"
            params = (session["user_id"],)

        query += " ORDER BY d.id DESC"

        cursor.execute(query, params)
        rows = cursor.fetchall()

        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([
            "Donation ID", "Donor", "Food Name", "Food Category",
            "Donation Type", "Quantity", "Location", "Storage Condition",
            "Shelf Life", "Donation Status", "Collection / Expiry Deadline",
            "Delivery Status", "Delivery Verified", "Volunteer", "Delivered At"
        ])

        for row in rows:
            writer.writerow([
                row.get("id"), row.get("donor_name"), row.get("food_name"),
                row.get("food_type"), row.get("donation_type"), row.get("quantity"),
                row.get("location"), row.get("storage_condition"),
                row.get("shelf_life"), row.get("status"), row.get("expiry_time"),
                row.get("delivery_status"), row.get("delivery_verified"),
                row.get("volunteer_name"), row.get("delivered_at")
            ])

        filename = "foodconnect_impact_report.csv"

        return Response(
            "\ufeff" + output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# ADD DONATION WITH FOOD PHOTO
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
        donation_type = request.form.get(
            "donation_type", "cooked"
        ).strip().lower()

        storage_condition = request.form.get(
            "storage_condition", ""
        ).strip()

        shelf_life = request.form.get("shelf_life", "").strip()

        preferred_pickup_text = request.form.get(
            "preferred_pickup_at", ""
        ).strip()

        preferred_pickup_at = None

        if preferred_pickup_text:
            try:
                preferred_pickup_at = datetime.strptime(
                    preferred_pickup_text, "%Y-%m-%dT%H:%M"
                )

                if preferred_pickup_at <= datetime.now():
                    flash("Preferred pickup time must be in the future.")
                    return redirect(url_for("add_donation"))

            except ValueError:
                flash("Please enter a valid preferred pickup date and time.")
                return redirect(url_for("add_donation"))

        if donation_type not in ("cooked", "ingredients"):
            donation_type = "cooked"

        image = request.files.get("food_image")
        image_path = None

        if not all([food_name, quantity, location, expiry_time]):
            flash("Please complete all required donation fields.")
            return redirect(url_for("add_donation"))

        try:
            expiry = datetime.strptime(
                expiry_time, "%Y-%m-%dT%H:%M"
            )

            if expiry <= datetime.now():
                flash("Collection deadline must be in the future.")
                return redirect(url_for("add_donation"))

        except ValueError:
            flash("Please enter a valid collection deadline.")
            return redirect(url_for("add_donation"))

        if image and image.filename:

            if not allowed_image(image.filename):
                flash("Upload only JPG, JPEG, PNG or WEBP images.")
                return redirect(url_for("add_donation"))

            extension = secure_filename(
                image.filename
            ).rsplit(".", 1)[1].lower()

            filename = secrets.token_hex(16) + "." + extension

            image.save(
                os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    filename
                )
            )

            image_path = "uploads/" + filename

        db = get_db_connection()
        cursor = db.cursor()

        try:
            ensure_donation_extension_columns(cursor)
            ensure_pickup_scheduling_columns(cursor)

            cursor.execute("""
                INSERT INTO donations
                (
                    donor_id, food_name, food_type, donation_type,
                    quantity, location, description, storage_condition,
                    shelf_life, expiry_time, preferred_pickup_at, status, food_image
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    'Available', %s
                )
            """, (
                session["user_id"], food_name, food_type, donation_type,
                quantity, location, description, storage_condition,
                shelf_life, expiry, preferred_pickup_at, image_path
            ))

            db.commit()
            flash("Food donation published successfully.")

        except Exception as error:
            db.rollback()

            if image_path:
                saved_file = os.path.join(
                    app.root_path,
                    "static",
                    image_path
                )

                if os.path.exists(saved_file):
                    os.remove(saved_file)

            flash("Unable to publish donation: " + str(error))

        finally:
            cursor.close()
            db.close()

        return redirect(url_for("donor_dashboard"))

    return render_template("add_donation.html")


# ==================================================
# NGO DASHBOARD WITH SMART MATCHING
# ==================================================

@app.route("/ngo_dashboard")
@login_required("ngo")
def ngo_dashboard():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_donation_extension_columns(cursor)
        ensure_pickup_scheduling_columns(cursor)

        ngo_id = session["user_id"]

        cursor.execute("""
            SELECT
                d.*,
                u.name AS donor_name
            FROM donations d
            JOIN users u ON d.donor_id = u.id
            WHERE d.status = 'Available'
            AND d.expiry_time > NOW()
        """)

        donations = cursor.fetchall()

        cursor.execute("""
            SELECT *
            FROM ngo_requirements
            WHERE ngo_id = %s
            ORDER BY id DESC
        """, (ngo_id,))

        requirements = cursor.fetchall()

        for donation in donations:

            score, reasons = calculate_donation_match(
                donation,
                requirements
            )

            donation["match_score"] = score
            donation["match_reasons"] = reasons

            donation.update(
                get_food_urgency(donation.get("expiry_time"))
            )

        donations.sort(
            key=lambda item: (
                -item["match_score"],
                item["expiry_time"] or datetime.max
            )
        )

        cursor.execute("""
            SELECT
                r.id AS request_id,
                r.request_status,
                r.requested_at,
                d.food_name,
                d.food_type,
                d.quantity,
                d.location,
                d.preferred_pickup_at
            FROM donation_requests r
            JOIN donations d ON r.donation_id = d.id
            WHERE r.ngo_id = %s
            ORDER BY r.id DESC
        """, (ngo_id,))

        requests = cursor.fetchall()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS volunteer_ratings (
                id INT AUTO_INCREMENT PRIMARY KEY,
                delivery_id INT NOT NULL UNIQUE,
                donation_id INT NOT NULL,
                ngo_id INT NOT NULL,
                volunteer_id INT NOT NULL,
                rating TINYINT NOT NULL,
                comments TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_volunteer_rating_volunteer (volunteer_id),
                INDEX idx_volunteer_rating_ngo (ngo_id)
            )
        """)

        cursor.execute("""
            SELECT
                de.id AS delivery_id,
                de.donation_id,
                de.status,
                de.pickup_verified,
                de.delivery_verified,
                de.delivery_otp,
                de.scheduled_pickup_at,
                de.pickup_schedule_status,
                d.preferred_pickup_at,
                d.food_name,
                d.quantity,
                d.location,
                v.id AS volunteer_id,
                v.name AS volunteer_name,
                qf.id AS feedback_id,
                vr.id AS rating_id,
                vr.rating AS volunteer_rating,
                vr.comments AS volunteer_rating_comments
            FROM deliveries de
            JOIN donations d ON de.donation_id = d.id
            JOIN donation_requests r
                ON r.donation_id = de.donation_id
                AND r.ngo_id = %s
                AND r.request_status = 'Approved'
            LEFT JOIN users v ON de.volunteer_id = v.id
            LEFT JOIN food_quality_feedback qf
                ON qf.delivery_id = de.id
            LEFT JOIN volunteer_ratings vr
                ON vr.delivery_id = de.id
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
            SELECT COUNT(*) AS critical_count
            FROM donations
            WHERE status = 'Available'
            AND expiry_time > NOW()
            AND expiry_time <= DATE_ADD(NOW(), INTERVAL 3 HOUR)
        """)

        critical_count = cursor.fetchone()["critical_count"]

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
            ORDER BY
                YEAR(r.requested_at),
                MONTH(r.requested_at)
        """, (ngo_id,))

        monthly_data = cursor.fetchall()

        page_view = request.args.get("view", "dashboard")

        if page_view not in ("dashboard", "available"):
            page_view = "dashboard"

        return render_template(
            "ngo_dashboard.html",
            page_view=page_view,
            donations=donations,
            requests=requests,
            requirements=requirements,
            deliveries=deliveries,
            total_available=total_available,
            total_requests=total_requests,
            pending_requests=pending_requests,
            delivered_count=delivered_count,
            urgent_count=urgent_count,
            critical_count=critical_count,
            monthly_data=monthly_data
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# NGO FOOD QUALITY FEEDBACK
# ==================================================

@app.route("/submit_food_quality_feedback/<int:delivery_id>", methods=["POST"])
@login_required("ngo")
def submit_food_quality_feedback(delivery_id):

    quality_fields = [
        "quality_fresh",
        "quality_packed",
        "quality_clean",
        "quality_stored",
        "quality_safe"
    ]

    quality_values = {
        field: 1 if request.form.get(field) == "1" else 0
        for field in quality_fields
    }

    comments = request.form.get("comments", "").strip()

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT de.id, de.donation_id
            FROM deliveries de
            JOIN donation_requests r
                ON r.donation_id = de.donation_id
                AND r.ngo_id = %s
                AND r.request_status = 'Approved'
            WHERE de.id = %s
              AND de.status = 'Delivered'
              AND de.delivery_verified = 1
            LIMIT 1
        """, (session["user_id"], delivery_id))

        delivery = cursor.fetchone()

        if not delivery:
            flash("Feedback is available only for your completed deliveries.")
            return redirect(url_for("ngo_dashboard"))

        cursor.execute("""
            SELECT id
            FROM food_quality_feedback
            WHERE delivery_id = %s
        """, (delivery_id,))

        if cursor.fetchone():
            flash(
                "Food quality feedback has already been submitted "
                "for this delivery."
            )
            return redirect(url_for("ngo_dashboard"))

        cursor.execute("""
            INSERT INTO food_quality_feedback
            (
                delivery_id,
                donation_id,
                ngo_id,
                quality_fresh,
                quality_packed,
                quality_clean,
                quality_stored,
                quality_safe,
                comments
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            delivery_id,
            delivery["donation_id"],
            session["user_id"],
            quality_values["quality_fresh"],
            quality_values["quality_packed"],
            quality_values["quality_clean"],
            quality_values["quality_stored"],
            quality_values["quality_safe"],
            comments or None
        ))

        db.commit()
        flash("Food quality feedback submitted successfully.")

    except mysql.connector.IntegrityError:
        db.rollback()
        flash("Feedback has already been submitted for this delivery.")

    except Exception as error:
        db.rollback()
        flash("Unable to submit food quality feedback: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("ngo_dashboard"))


# ==================================================
# NGO VOLUNTEER RATING
# ==================================================

@app.route("/submit_volunteer_rating/<int:delivery_id>", methods=["POST"])
@login_required("ngo")
def submit_volunteer_rating(delivery_id):

    rating_text = request.form.get("rating", "").strip()
    comments = request.form.get("rating_comments", "").strip()

    if not rating_text.isdigit() or int(rating_text) not in range(1, 6):
        flash("Please select a rating from 1 to 5 stars.")
        return redirect(url_for("ngo_dashboard"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS volunteer_ratings (
                id INT AUTO_INCREMENT PRIMARY KEY,
                delivery_id INT NOT NULL UNIQUE,
                donation_id INT NOT NULL,
                ngo_id INT NOT NULL,
                volunteer_id INT NOT NULL,
                rating TINYINT NOT NULL,
                comments TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_volunteer_rating_volunteer (volunteer_id),
                INDEX idx_volunteer_rating_ngo (ngo_id)
            )
        """)

        cursor.execute("""
            SELECT de.id, de.donation_id, de.volunteer_id
            FROM deliveries de
            JOIN donation_requests r ON r.donation_id = de.donation_id
                AND r.ngo_id = %s AND r.request_status = 'Approved'
            WHERE de.id = %s AND de.status = 'Delivered'
                AND de.delivery_verified = 1
            LIMIT 1
        """, (session["user_id"], delivery_id))

        delivery = cursor.fetchone()

        if not delivery or not delivery["volunteer_id"]:
            flash("Rating is available only for your completed deliveries.")
            return redirect(url_for("ngo_dashboard"))

        cursor.execute("""
            INSERT INTO volunteer_ratings
                (delivery_id, donation_id, ngo_id, volunteer_id, rating, comments)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            delivery_id,
            delivery["donation_id"],
            session["user_id"],
            delivery["volunteer_id"],
            int(rating_text),
            comments or None
        ))

        db.commit()
        flash("Volunteer rating submitted successfully.")

    except mysql.connector.IntegrityError:
        db.rollback()
        flash("You have already rated the volunteer for this delivery.")

    except Exception as error:
        db.rollback()
        flash("Unable to submit volunteer rating: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("ngo_dashboard"))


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
        """, (
            donation_id,
            session["user_id"]
        ))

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
# DONOR OR ADMIN APPROVES OR REJECTS REQUEST
# ==================================================

@app.route("/manage_request/<int:request_id>/<action>", methods=["POST"])
@login_required()
def manage_request(request_id, action):
    role = session.get("role")
    dashboard = (
        "admin_dashboard" if role == "admin" else "donor_dashboard"
    )

    if action not in ["approve", "reject"]:
        flash("Invalid request action.")
        return redirect(url_for("dashboard"))

    if role not in ("donor", "admin"):
        flash("Only the donor or an administrator can decide requests.")
        return redirect(url_for("dashboard"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                r.id,
                r.donation_id,
                r.request_status,
                r.ngo_id,
                d.status AS donation_status,
                d.donor_id
            FROM donation_requests r
            JOIN donations d ON r.donation_id = d.id
            WHERE r.id = %s
            FOR UPDATE
        """, (request_id,))

        record = cursor.fetchone()

        if not record or record["request_status"] != "Pending":
            db.rollback()
            flash("Request cannot be changed.")
            return redirect(url_for(dashboard))

        if role == "donor" and record["donor_id"] != session["user_id"]:
            db.rollback()
            flash("You cannot decide another donor's request.")
            return redirect(url_for("donor_dashboard"))

        if action == "approve":

            if record["donation_status"] != "Requested":
                db.rollback()
                flash("Donation is no longer available.")
                return redirect(url_for(dashboard))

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
                return redirect(url_for(dashboard))

            delivery_otp = str(secrets.randbelow(9000) + 1000)

            cursor.execute("""
                UPDATE donation_requests
                SET request_status = 'Approved'
                WHERE id = %s
                AND request_status = 'Pending'
            """, (request_id,))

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
                    ngo_id,
                    delivery_otp,
                    pickup_verified,
                    delivery_verified,
                    status
                )
                VALUES (%s, %s, %s, %s, 0, 0, 'Assigned')
            """, (
                record["donation_id"],
                volunteer["id"],
                record["ngo_id"],
                delivery_otp
            ))

            db.commit()

            flash(
                "Request approved and volunteer assigned successfully."
            )

        else:

            cursor.execute("""
                UPDATE donation_requests
                SET request_status = 'Rejected'
                WHERE id = %s
                AND request_status = 'Pending'
            """, (request_id,))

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

    return redirect(url_for(dashboard))


# ==================================================
# NGO SCHEDULE PICKUP
# ==================================================

@app.route("/schedule_pickup/<int:delivery_id>", methods=["POST"])
@login_required("ngo")
def schedule_pickup(delivery_id):

    pickup_text = request.form.get(
        "scheduled_pickup_at", ""
    ).strip()

    if not pickup_text:
        flash("Please select a pickup date and time.")
        return redirect(url_for("ngo_dashboard"))

    try:
        scheduled_pickup = datetime.strptime(
            pickup_text, "%Y-%m-%dT%H:%M"
        )

    except ValueError:
        flash("Please enter a valid pickup date and time.")
        return redirect(url_for("ngo_dashboard"))

    if scheduled_pickup <= datetime.now():
        flash("Pickup must be scheduled for a future date and time.")
        return redirect(url_for("ngo_dashboard"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        ensure_pickup_scheduling_columns(cursor)

        cursor.execute("""
            SELECT de.id, de.status, d.expiry_time
            FROM deliveries de
            JOIN donations d ON d.id = de.donation_id
            JOIN donation_requests r ON r.donation_id = d.id
            WHERE de.id = %s AND r.ngo_id = %s
              AND r.request_status = 'Approved'
            LIMIT 1
        """, (delivery_id, session["user_id"]))

        delivery = cursor.fetchone()

        if not delivery:
            flash("Delivery not found for your NGO account.")

        elif delivery["status"] not in ("Assigned", "Picked Up"):
            flash(
                "Pickup schedule can only be changed "
                "before delivery is completed."
            )

        elif (
            delivery["expiry_time"]
            and scheduled_pickup > delivery["expiry_time"]
        ):
            flash(
                "Pickup must be scheduled before the food "
                "collection/expiry deadline."
            )

        else:
            cursor.execute("""
                UPDATE deliveries
                SET scheduled_pickup_at = %s,
                    pickup_schedule_status = 'Confirmed'
                WHERE id = %s
            """, (scheduled_pickup, delivery_id))

            db.commit()

            flash(
                "Pickup schedule confirmed successfully."
                if delivery["status"] == "Assigned"
                else "Pickup schedule updated successfully."
            )

    except Exception as error:
        db.rollback()
        flash("Unable to update pickup schedule: " + str(error))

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
        """, (
            new_status,
            session["user_id"]
        ))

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
# VOLUNTEER DELIVERY DATA HELPER
# ==================================================

def get_volunteer_deliveries(cursor, volunteer_id):

    cursor.execute("""
        SELECT
            de.id AS delivery_id,
            de.donation_id,
            de.status AS delivery_status,
            de.pickup_verified,
            de.delivery_verified,
            de.delivered_at,
            de.scheduled_pickup_at,
            de.pickup_schedule_status,
            d.preferred_pickup_at,

            d.food_name,
            d.food_type,
            d.quantity,
            d.location,
            d.description,
            d.expiry_time,
            d.status AS donation_status,
            d.food_image,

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

        JOIN donation_requests r
            ON r.donation_id = d.id
            AND r.request_status = 'Approved'
            AND (de.ngo_id IS NULL OR r.ngo_id = de.ngo_id)

        JOIN users ngo
            ON r.ngo_id = ngo.id

        WHERE de.volunteer_id = %s

        ORDER BY de.id DESC
    """, (volunteer_id,))

    return cursor.fetchall()


# ==================================================
# VOLUNTEER MY DASHBOARD
# ==================================================

@app.route("/volunteer_dashboard")
@login_required("volunteer")
def volunteer_dashboard():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        ensure_pickup_scheduling_columns(cursor)

        volunteer_id = session["user_id"]

        cursor.execute("""
            SELECT is_available, reward_points
            FROM users
            WHERE id = %s
        """, (volunteer_id,))

        volunteer_info = cursor.fetchone() or {
            "is_available": 0,
            "reward_points": 0
        }

        deliveries = get_volunteer_deliveries(
            cursor, volunteer_id
        )

        assigned_count = len(deliveries)

        delivered_count = sum(
            1 for item in deliveries
            if item["delivery_verified"] == 1
        )

        active_deliveries = [
            item for item in deliveries
            if item["delivery_status"] in ("Assigned", "Picked Up")
        ]

        active_count = len(active_deliveries)

        completed_deliveries = [
            item for item in deliveries
            if item["delivery_verified"] == 1
        ]

        # Urgent active deliveries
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

        for urgent_delivery in urgent_deliveries:
            urgent_delivery.update(
                get_food_urgency(urgent_delivery.get("expiry_time"))
            )

        # Monthly delivery impact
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

        # Volunteer leaderboard
        cursor.execute("""
            SELECT id, name, reward_points
            FROM users
            WHERE role = 'volunteer'
            ORDER BY reward_points DESC, id ASC
            LIMIT 10
        """)

        leaderboard = cursor.fetchall()

        # Current volunteer rank
        cursor.execute("""
            SELECT COUNT(*) + 1 AS volunteer_rank
            FROM users
            WHERE role = 'volunteer'
            AND reward_points > %s
        """, (volunteer_info["reward_points"] or 0,))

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
# VOLUNTEER MY DELIVERY PAGE
# ==================================================

@app.route("/volunteer_deliveries")
@login_required("volunteer")
def volunteer_deliveries():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        ensure_pickup_scheduling_columns(cursor)

        volunteer_id = session["user_id"]

        all_deliveries = get_volunteer_deliveries(
            cursor, volunteer_id
        )

        active_deliveries = [
            item for item in all_deliveries
            if item["delivery_status"] in ("Assigned", "Picked Up")
        ]

        completed_deliveries = [
            item for item in all_deliveries
            if item["delivery_verified"] == 1
        ]

        cursor.execute("""
            SELECT is_available, reward_points
            FROM users
            WHERE id = %s
        """, (volunteer_id,))

        volunteer_info = cursor.fetchone() or {
            "is_available": 0,
            "reward_points": 0
        }

        return render_template(
            "volunteer_deliveries.html",
            deliveries=active_deliveries,
            active_deliveries=active_deliveries,
            completed_deliveries=completed_deliveries,
            volunteer_info=volunteer_info
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# VOLUNTEER CONFIRMS FOOD PICKUP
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
        """, (
            delivery_id,
            session["user_id"]
        ))

        delivery = cursor.fetchone()

        if not delivery:
            db.rollback()
            flash("Delivery not found.")
            return redirect(url_for("volunteer_deliveries"))

        if delivery["status"] != "Assigned":
            db.rollback()
            flash("This delivery cannot be marked as picked up.")
            return redirect(url_for("volunteer_deliveries"))

        cursor.execute("""
            UPDATE deliveries
            SET pickup_verified = 1,
                status = 'Picked Up'
            WHERE id = %s
            AND volunteer_id = %s
            AND status = 'Assigned'
        """, (
            delivery_id,
            session["user_id"]
        ))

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

    return redirect(url_for("volunteer_deliveries"))


# ==================================================
# FINAL DELIVERY OTP VERIFICATION
# ==================================================

@app.route("/verify_otp/<int:delivery_id>", methods=["POST"])
@login_required("volunteer")
def verify_otp(delivery_id):

    entered_otp = request.form.get("otp", "").strip()

    if not entered_otp.isdigit() or len(entered_otp) != 4:
        flash("Enter a valid 4-digit OTP.")
        return redirect(url_for("volunteer_deliveries"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        ensure_delivery_otp_columns(cursor)

        cursor.execute("""
            SELECT
                de.id,
                de.donation_id,
                de.delivery_otp,
                de.pickup_verified,
                de.delivery_verified,
                de.status,
                de.otp_failed_attempts,
                de.otp_locked_until,
                d.expiry_time,
                d.donor_id

            FROM deliveries de

            JOIN donations d
                ON de.donation_id = d.id

            WHERE de.id = %s
            AND de.volunteer_id = %s

            FOR UPDATE
        """, (
            delivery_id,
            session["user_id"]
        ))

        delivery = cursor.fetchone()

        if not delivery:
            db.rollback()
            flash("Delivery not found.")
            return redirect(url_for("volunteer_deliveries"))

        if delivery["delivery_verified"]:
            db.rollback()
            flash("Delivery is already verified.")
            return redirect(url_for("volunteer_deliveries"))

        if (
            not delivery["pickup_verified"]
            or delivery["status"] != "Picked Up"
        ):
            db.rollback()
            flash(
                "Confirm food pickup before verifying final delivery."
            )
            return redirect(url_for("volunteer_deliveries"))

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        locked_until = delivery["otp_locked_until"]

        if locked_until and locked_until > now:
            db.rollback()
            flash("OTP verification is locked. Please try again later.")
            return redirect(url_for("volunteer_deliveries"))

        if locked_until:
            cursor.execute("""
                UPDATE deliveries
                SET otp_failed_attempts = 0,
                    otp_locked_until = NULL
                WHERE id = %s
            """, (delivery_id,))

        saved_otp = str(delivery["delivery_otp"] or "")

        if not secrets.compare_digest(entered_otp, saved_otp):
            failed_attempts = (
                1 if locked_until
                else (delivery["otp_failed_attempts"] or 0) + 1
            )
            locked_until = (
                now + timedelta(minutes=15)
                if failed_attempts >= 5 else None
            )

            cursor.execute("""
                UPDATE deliveries
                SET otp_failed_attempts = %s,
                    otp_locked_until = %s
                WHERE id = %s
            """, (failed_attempts, locked_until, delivery_id))
            db.commit()

            if locked_until:
                flash(
                    "Too many incorrect OTP attempts. "
                    "Verification is locked for 15 minutes."
                )
            else:
                flash(
                    "Incorrect delivery OTP. "
                    f"{5 - failed_attempts} attempts remaining."
                )
            return redirect(url_for("volunteer_deliveries"))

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
        points_earned = 20 + urgent_bonus

        cursor.execute("""
            UPDATE deliveries
            SET delivery_verified = 1,
                status = 'Delivered',
                otp_failed_attempts = 0,
                otp_locked_until = NULL,
                delivered_at = NOW()
            WHERE id = %s
            AND volunteer_id = %s
            AND status = 'Picked Up'
            AND delivery_verified = 0
        """, (
            delivery_id,
            session["user_id"]
        ))

        if cursor.rowcount != 1:
            raise ValueError("Delivery status could not be updated.")

        cursor.execute("""
            UPDATE donations
            SET status = 'Delivered'
            WHERE id = %s
        """, (delivery["donation_id"],))

        cursor.execute("""
            UPDATE users
            SET reward_points = reward_points + %s
            WHERE id = %s
            AND role = 'volunteer'
        """, (
            points_earned,
            session["user_id"]
        ))

        if cursor.rowcount != 1:
            raise ValueError(
                "Volunteer reward points could not be updated."
            )

        # Reward the donor after successful delivery.
        cursor.execute("""
            UPDATE users
            SET reward_points = COALESCE(reward_points, 0) + 10
            WHERE id = %s AND role = 'donor'
        """, (delivery["donor_id"],))

        db.commit()

        if urgent_bonus:
            flash(
                "Delivery completed! You earned 35 points "
                "(20 delivery + 15 urgent bonus)."
            )
        else:
            flash(
                "Delivery completed successfully! You earned 20 points."
            )

    except Exception as error:
        db.rollback()
        flash("Verification failed: " + str(error))

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("volunteer_deliveries"))


# ==================================================
# ADMIN DASHBOARD
# ==================================================

@app.route("/admin_dashboard")
@login_required("admin")
def admin_dashboard():

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                COUNT(*) AS total_users,
                SUM(role = 'donor') AS total_donors,
                SUM(role = 'ngo') AS total_ngos,
                SUM(role = 'volunteer') AS total_volunteers,
                SUM(role = 'admin') AS total_admins
            FROM users
        """)

        user_stats = cursor.fetchone()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_donations,
                SUM(status = 'Available') AS available_donations,
                SUM(status = 'Requested') AS requested_donations,
                SUM(status = 'Assigned') AS assigned_donations,
                SUM(status = 'Delivered') AS delivered_donations
            FROM donations
        """)

        donation_stats = cursor.fetchone()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_deliveries,
                SUM(status = 'Assigned') AS assigned_deliveries,
                SUM(status = 'Picked Up') AS picked_up_deliveries,
                SUM(status = 'Delivered') AS completed_deliveries
            FROM deliveries
        """)

        delivery_stats = cursor.fetchone()

        cursor.execute("""
            SELECT
                id, name, email, phone, address, role
            FROM users
            ORDER BY id DESC
            LIMIT 10
        """)

        recent_users = cursor.fetchall()

        cursor.execute("""
            SELECT
                d.id,
                d.food_name,
                d.food_type,
                d.quantity,
                d.location,
                d.expiry_time,
                d.status,
                d.food_image,
                u.name AS donor_name
            FROM donations d
            LEFT JOIN users u ON d.donor_id = u.id
            ORDER BY d.id DESC
            LIMIT 10
        """)

        recent_donations = cursor.fetchall()

        cursor.execute("""
            SELECT
                de.id AS delivery_id,
                de.status,
                de.pickup_verified,
                de.delivery_verified,
                de.delivered_at,
                d.food_name,
                d.quantity,
                d.location,
                donor.name AS donor_name,
                volunteer.name AS volunteer_name
            FROM deliveries de
            JOIN donations d ON de.donation_id = d.id
            LEFT JOIN users donor ON d.donor_id = donor.id
            LEFT JOIN users volunteer ON de.volunteer_id = volunteer.id
            ORDER BY de.id DESC
            LIMIT 10
        """)

        recent_deliveries = cursor.fetchall()

        cursor.execute("""
            SELECT
                qf.id,
                qf.delivery_id,
                qf.created_at,
                qf.quality_fresh,
                qf.quality_packed,
                qf.quality_clean,
                qf.quality_stored,
                qf.quality_safe,
                qf.comments,
                ngo.name AS ngo_name,
                d.food_name,
                d.quantity
            FROM food_quality_feedback qf
            JOIN users ngo ON qf.ngo_id = ngo.id
            JOIN donations d ON qf.donation_id = d.id
            ORDER BY qf.id DESC
            LIMIT 20
        """)

        quality_feedback = cursor.fetchall()

        cursor.execute("""
            SELECT
                r.id AS request_id,
                r.requested_at,
                d.food_name,
                d.quantity,
                d.location,
                donor.name AS donor_name,
                ngo.name AS ngo_name
            FROM donation_requests r
            JOIN donations d ON d.id = r.donation_id
            JOIN users donor ON donor.id = d.donor_id
            JOIN users ngo ON ngo.id = r.ngo_id
            WHERE r.request_status = 'Pending'
            ORDER BY r.id DESC
        """)

        pending_requests = cursor.fetchall()

        return render_template(
            "admin_dashboard.html",
            user_stats=user_stats,
            donation_stats=donation_stats,
            delivery_stats=delivery_stats,
            recent_users=recent_users,
            recent_donations=recent_donations,
            recent_deliveries=recent_deliveries,
            quality_feedback=quality_feedback,
            pending_requests=pending_requests
        )

    finally:
        cursor.close()
        db.close()


# ==================================================
# LOGOUT
# ==================================================

@app.route("/logout", methods=["POST"])
def logout():

    session.clear()

    return redirect(url_for("home"))


# ==================================================
# MAXIMUM UPLOAD SIZE ERROR
# ==================================================

@app.errorhandler(413)
def file_too_large(error):

    flash("Food photo is too large. Maximum allowed size is 5 MB.")

    return redirect(url_for("add_donation"))


# ==================================================
# RUN APPLICATION
# ==================================================

if __name__ == "__main__":
    app.run(debug=True)