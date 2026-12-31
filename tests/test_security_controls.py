import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
import re
from unittest.mock import patch

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("MYSQL_PASSWORD", "test-mysql-password")

import app as app_module


class FakeCursor:
    def __init__(self, delivery=None, request=None, volunteer=None):
        self.delivery = delivery
        self.request = request
        self.volunteer = volunteer
        self.result = None
        self.rowcount = 1
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))
        self.result = None

        if "SHOW COLUMNS FROM deliveries" in query:
            self.result = {"Field": "existing"}
        elif "de.otp_failed_attempts" in query and "FOR UPDATE" in query:
            self.result = self.delivery
        elif "FROM donation_requests r" in query and "FOR UPDATE" in query:
            self.result = self.request
        elif "FROM users u" in query and "role = 'volunteer'" in query:
            self.result = self.volunteer

    def fetchone(self):
        return self.result

    def close(self):
        pass


class FakeDatabase:
    def __init__(self, cursor):
        self.fake_cursor = cursor
        self.committed = False
        self.rolled_back = False

    def cursor(self, dictionary=False):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        pass


class SecurityControlTests(unittest.TestCase):
    def setUp(self):
        self.csrf_enabled = app_module.app.config["WTF_CSRF_ENABLED"]
        app_module.app.config.update(
            TESTING=True,
            WTF_CSRF_ENABLED=False
        )

    def tearDown(self):
        app_module.app.config["WTF_CSRF_ENABLED"] = self.csrf_enabled
        app_module.app.config["TESTING"] = False

    def test_post_without_csrf_token_is_rejected(self):
        app_module.app.config["WTF_CSRF_ENABLED"] = True
        client = app_module.app.test_client()

        response = client.post("/register", data={})

        self.assertEqual(response.status_code, 400)

    def test_every_post_form_has_a_csrf_field(self):
        template_directory = Path(app_module.app.template_folder)

        for template_path in template_directory.glob("*.html"):
            source = template_path.read_text(encoding="utf-8")
            for form in re.finditer(
                r"<form\b[^>]*>", source, flags=re.IGNORECASE | re.DOTALL
            ):
                if not re.search(
                    r"\bmethod\s*=\s*['\"]?post\b",
                    form.group(0),
                    flags=re.IGNORECASE
                ):
                    continue

                form_end = source.find("</form>", form.end())
                self.assertNotEqual(form_end, -1, template_path.name)
                self.assertIn(
                    'name="csrf_token"',
                    source[form.end():form_end],
                    template_path.name
                )

    def test_all_templates_parse(self):
        for template_name in app_module.app.jinja_env.list_templates():
            app_module.app.jinja_env.get_template(template_name)

    def test_fifth_wrong_otp_locks_verification_for_15_minutes(self):
        delivery = {
            "id": 9,
            "donation_id": 3,
            "delivery_otp": "1234",
            "pickup_verified": 1,
            "delivery_verified": 0,
            "status": "Picked Up",
            "otp_failed_attempts": 4,
            "otp_locked_until": None,
            "expiry_time": None,
            "donor_id": 11
        }
        cursor = FakeCursor(delivery=delivery)
        database = FakeDatabase(cursor)

        with patch.object(
            app_module, "get_db_connection", return_value=database
        ):
            client = app_module.app.test_client()
            with client.session_transaction() as browser_session:
                browser_session["user_id"] = 5
                browser_session["role"] = "volunteer"

            response = client.post("/verify_otp/9", data={"otp": "9999"})

        self.assertEqual(response.status_code, 302)
        self.assertTrue(database.committed)
        update = next(
            item for item in cursor.executed
            if "SET otp_failed_attempts = %s" in item[0]
        )
        self.assertEqual(update[1][0], 5)
        self.assertAlmostEqual(
            (update[1][1] - datetime.now(timezone.utc).replace(
                tzinfo=None
            )).total_seconds(),
            15 * 60,
            delta=5
        )

    def test_donor_cannot_decide_another_donors_request(self):
        cursor = FakeCursor(request={
            "id": 7,
            "donation_id": 3,
            "request_status": "Pending",
            "ngo_id": 14,
            "donation_status": "Requested",
            "donor_id": 99
        })
        database = FakeDatabase(cursor)

        with patch.object(
            app_module, "get_db_connection", return_value=database
        ):
            client = app_module.app.test_client()
            with client.session_transaction() as browser_session:
                browser_session["user_id"] = 12
                browser_session["role"] = "donor"

            response = client.post("/manage_request/7/approve")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(database.rolled_back)
        self.assertEqual(len(cursor.executed), 1)

    def test_admin_can_approve_pending_request(self):
        cursor = FakeCursor(
            request={
                "id": 7,
                "donation_id": 3,
                "request_status": "Pending",
                "ngo_id": 14,
                "donation_status": "Requested",
                "donor_id": 99
            },
            volunteer={"id": 22}
        )
        database = FakeDatabase(cursor)

        with patch.object(
            app_module, "get_db_connection", return_value=database
        ):
            client = app_module.app.test_client()
            with client.session_transaction() as browser_session:
                browser_session["user_id"] = 2
                browser_session["role"] = "admin"

            response = client.post("/manage_request/7/approve")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(database.committed)
        delivery_insert = next(
            item for item in cursor.executed
            if "INSERT INTO deliveries" in item[0]
        )
        self.assertEqual(delivery_insert[1][:3], (3, 22, 14))

    def test_donor_can_approve_own_pending_request(self):
        cursor = FakeCursor(
            request={
                "id": 7,
                "donation_id": 3,
                "request_status": "Pending",
                "ngo_id": 14,
                "donation_status": "Requested",
                "donor_id": 12
            },
            volunteer={"id": 22}
        )
        database = FakeDatabase(cursor)

        with patch.object(
            app_module, "get_db_connection", return_value=database
        ):
            client = app_module.app.test_client()
            with client.session_transaction() as browser_session:
                browser_session["user_id"] = 12
                browser_session["role"] = "donor"

            response = client.post("/manage_request/7/approve")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(database.committed)


if __name__ == "__main__":
    unittest.main()
