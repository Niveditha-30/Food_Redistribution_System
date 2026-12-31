import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key")
os.environ.setdefault("MYSQL_PASSWORD", "test-mysql-password")

import seed_demo_accounts
from werkzeug.security import check_password_hash


class FakeCursor:
    def __init__(self):
        self.result = None
        self.executed = []
        self.lastrowid = 1000
        self.rowcount = 1
        self.passwords = {1: None}

    def execute(self, query, params=None):
        self.executed.append((query, params))
        self.result = None

        if "SELECT id, role FROM users" in query:
            donor_number = int(params[0][5:7])
            if donor_number == 1:
                self.result = (1, "donor")
        elif "UPDATE users SET password" in query:
            self.passwords[params[1]] = params[0]
        elif "INSERT INTO users" in query:
            self.lastrowid += 1
            self.passwords[self.lastrowid] = params[2]
        elif "SELECT role, password FROM users" in query:
            self.result = ("donor", self.passwords.get(params[0]))
        elif "SELECT id, food_image" in query:
            if params[0] == 1:
                self.result = [
                    (101, None),
                    (102, "https://example.com/existing.png"),
                    (103, "uploads/missing.png")
                ]
            else:
                self.result = []

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result or []

    def close(self):
        pass


class FakeDatabase:
    def __init__(self, cursor):
        self.fake_cursor = cursor
        self.committed = False

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def close(self):
        pass


class DemoDonorSeedTests(unittest.TestCase):
    def test_donors_are_created_or_reset_and_existing_donations_kept(self):
        cursor = FakeCursor()
        database = FakeDatabase(cursor)
        previous_password = seed_demo_accounts.DEMO_DONOR_PASSWORD
        seed_demo_accounts.DEMO_DONOR_PASSWORD = "test-only-password"

        try:
            with patch.object(
                seed_demo_accounts.mysql.connector,
                "connect",
                return_value=database
            ):
                seed_demo_accounts.main(donor_only=True)
        finally:
            seed_demo_accounts.DEMO_DONOR_PASSWORD = previous_password

        update = next(
            item for item in cursor.executed
            if "UPDATE users SET password" in item[0]
        )
        self.assertTrue(database.committed)
        self.assertTrue(
            check_password_hash(update[1][0], "test-only-password")
        )
        self.assertEqual(
            sum("INSERT INTO users" in query for query, _ in cursor.executed),
            24
        )
        donation_inserts = [
            params for query, params in cursor.executed
            if "INSERT INTO donations" in query
        ]
        self.assertEqual(len(donation_inserts), 24)
        for params in donation_inserts:
            image_path = (
                Path(seed_demo_accounts.__file__).parent
                / "static"
                / params[-1]
            )
            self.assertTrue(image_path.is_file())
        image_updates = [
            params for query, params in cursor.executed
            if "UPDATE donations" in query
        ]
        self.assertEqual(len(image_updates), 2)
        self.assertEqual(
            {params[1] for params in image_updates},
            {101, 103}
        )
        for params in image_updates:
            self.assertTrue(
                (
                    Path(seed_demo_accounts.__file__).parent
                    / "static"
                    / params[0]
                ).is_file()
            )
        self.assertEqual(
            sum(
                "SELECT role, password FROM users" in query
                for query, _ in cursor.executed
            ),
            25
        )


if __name__ == "__main__":
    unittest.main()
