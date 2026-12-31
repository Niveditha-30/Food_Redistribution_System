# Food Redistribution System

A Flask and MySQL web application that connects food donors, NGOs/community kitchens, and volunteers to coordinate surplus-food redistribution.

## Main features

- Role-based accounts for donors, NGOs, volunteers, and administrators
- Food donation posting and NGO donation requests
- Donor/admin request approvals, CSRF-protected forms, and rate-limited delivery OTP verification
- Smart donation matching and urgency indicators
- Cooked food and raw-ingredient donation categories with storage/shelf-life details
- Pickup scheduling: donor preferred pickup time, NGO confirmation/rescheduling, and volunteer schedule visibility
- Volunteer delivery workflow with OTP delivery verification
- Food quality feedback and volunteer ratings
- Donor/volunteer rewards and CSV impact export

## Requirements

- Python 3.10 or newer
- MySQL Server
- Git (optional, for version control)

## Setup on Windows

1. Install Python and MySQL Server. Create the database using the supplied `database.sql` file in MySQL Workbench or the MySQL command line.
2. Open this project folder in a terminal.
3. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

4. Install dependencies:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

5. Set environment variables in the same PowerShell terminal (replace the example values):

   ```powershell
   $env:FLASK_SECRET_KEY = "replace-with-a-long-random-secret"
   $env:MYSQL_HOST = "localhost"
   $env:MYSQL_PORT = "3306"
   $env:MYSQL_USER = "root"
   $env:MYSQL_PASSWORD = "your-actual-mysql-password"
   $env:MYSQL_DB = "food_redistribution"
   ```

6. Start the application using the project's Flask entry point:

   ```powershell
   python app.py
   ```

7. Open the local address printed in the terminal (usually `http://127.0.0.1:5000`).

## Configuration and security

- `config.py` reads secrets and database settings from environment variables.
- Never commit `.env`, real passwords, secret keys, database dumps, or personal data.
- `.env.example` contains placeholders only; it is not a working credential file.
- If credentials were previously committed to a public repository, change those credentials. Removing them in a later commit does not remove them from Git history.
- For deployment, configure the same environment variables in the hosting provider's secret/environment settings and use a managed MySQL database.

## Notes

This repository contains the application source. Uploading it to GitHub does not itself host the Flask app or its MySQL database. Test the complete workflow with your own MySQL database before presenting or deploying it.
