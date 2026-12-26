import os


class Config:
    # Set a long, random value in your environment before running the app.
    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY")

    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DB = os.environ.get("MYSQL_DB", "food_redistribution")

    if not SECRET_KEY:
        raise RuntimeError(
            "FLASK_SECRET_KEY is not set. Set it in your environment before starting the app."
        )
    if not MYSQL_PASSWORD:
        raise RuntimeError(
            "MYSQL_PASSWORD is not set. Set your MySQL password in the environment before starting the app."
        )
