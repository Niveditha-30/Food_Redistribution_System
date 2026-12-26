import mysql.connector
from config import Config


db = mysql.connector.connect(
    host=Config.MYSQL_HOST,
    port=Config.MYSQL_PORT,
    user=Config.MYSQL_USER,
    password=Config.MYSQL_PASSWORD,
    database=Config.MYSQL_DB,
)

if db.is_connected():
    print("MySQL Database Connected Successfully!")

db.close()
