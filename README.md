Aplin Law Website & Client Intake Portal

A website and client intake portal for Aplin Law, a Social Security disability firm in Boise, Idaho, that represents clients nationwide.

Visitors can read about the firm and the Social Security process, send a message, and complete a multi-step intake that produces a PDF summary. Staff sign in to a dashboard where they search, filter, update, export and delete intakes.

Stack: Python 3, Flask, SQLite with SQLAlchemy, Jinja2, Bootstrap 5, ReportLab, Flask-Login, Flask-WTF (CSRF), Pytest, and Gunicorn behind Nginx on AWS EC2 (Ubuntu 22.04).

Features

Public site

Home, About Us, Practice Areas, How Social Security Works, Resources and Contact pages, all sharing one header and footer
Contact form that saves messages to the database
Five-step client intake: Contact, Situation, Condition, Your story, Review
Branches after step 2: visitors under 50, or with a condition that won't last 12 months, are sent to a "not a fit" page with outside resources
The Review step lets the visitor edit any earlier step without losing answers
Works without JavaScript; every step is re-validated on each submit
A PDF summary of each intake, generated with ReportLab, that the client can download

Staff dashboard (sign-in required)

Counts of intakes by status
Search by client name and filter by status, age category and date range; filters live in the URL so a view can be bookmarked
CSV export of exactly the intakes on screen
Intake detail page: change status (each change is logged in a status history), download the PDF, or delete the intake

Security

Passwords stored as hashes; CSRF protection on every form
Security headers (Content Security Policy, X-Frame-Options and others) on every response
No hard-coded secret key; client PDFs are only served through checked routes and have unguessable file names
Quick start

Requirements: Python 3.10+ with venv (on Ubuntu: sudo apt-get install python3-venv) and Git.

bash
git clone https://github.com/BSUPWorsham/CS408-Project.git
cd CS408-Project
./start.sh

Open http://127.0.0.1:8000.

On first run, start.sh creates the virtual environment, installs requirements.txt, creates the SQLite database from the migrations, and starts Gunicorn. Later runs skip the install and just start the app.

Create a staff account

The dashboard needs a staff login. Set these before running start.sh and it creates the account (skipped if it already exists):

bash
export ADMIN_EMAIL="admin@aplinlaw.com"
export ADMIN_PASSWORD="choose-a-password"
./start.sh

Then sign in at http://127.0.0.1:8000/login.

Configuration
Variable	Purpose	Default
SECRET_KEY	Signs session cookies	Generated once and saved in app/instance/secret_key
ADMIN_EMAIL, ADMIN_PASSWORD	First staff account, created by start.sh	None (no account created)
HOST, PORT	Where Gunicorn listens	127.0.0.1, 8000
SESSION_COOKIE_SECURE	Set to 1 once the site has HTTPS	Off
Development server

For auto-reload while editing, use Flask's development server instead:

bash
source venv/bin/activate          # Windows PowerShell: venv\Scripts\activate
FLASK_DEBUG=1 python run.py       # http://127.0.0.1:5000
Run the tests

After ./start.sh has run once (so the virtual environment exists), run the whole suite with one command:

bash
venv/bin/python -m pytest

The suite has 91 tests covering the public pages, staff login, intake validation and branching, PDF generation, the dashboard, search and CSV export, security checks, and a check that the SQL migrations match the models. Each test uses a fresh in-memory database.

Project layout
app/
  __init__.py          create_app(): database, login, CSRF, security headers, blueprints
  models.py            Users, Intakes, IntakeStatusHistory, ContactSubmissions
  public.py            Public pages, contact form, /api/health
  intake.py            Multi-step intake with branching
  pdf.py               ReportLab PDF summaries
  auth.py              Staff /login and /logout
  admin.py             Dashboard: filters, search, CSV export, status changes, delete
  templates/           Jinja templates (base.html is the shared layout)
  static/              CSS, logo, generated PDFs
migrations/            Numbered SQL schema scripts
manage_db.py           Migration runner and staff-account setup
start.sh               One-command install and start
install.sh             System packages for a fresh Ubuntu server
configure.sh           Database setup and staff account (alternative to start.sh)
deploy/                Nginx config, systemd service, EC2 setup and deploy scripts
tests/                 Pytest suite
run.py                 App entry point (Gunicorn and the development server)
Main routes
Route	Page
/	Home
/about, /practice-areas, /how-social-security-works, /resources	Information pages
/contact	Contact form
/intake	Five-step client intake
/login	Staff sign-in
/admin	Staff dashboard (search and filters)
/admin/intakes/<id>	Intake detail: status change, PDF, delete
/admin/export.csv	CSV export
/api/health	Health check (JSON)
Database

The app uses SQLite, stored in app/instance/aplin.db (not committed). The schema is built from numbered SQL files in migrations/, and each one is applied exactly once:

bash
venv/bin/python manage_db.py status     # show applied and pending migrations
venv/bin/python manage_db.py upgrade    # apply pending migrations

start.sh runs upgrade automatically. To change the schema, add migrations/003_description.sql, update app/models.py to match, and run upgrade. tests/test_migrations.py fails if the two drift apart.

Deploy to AWS EC2 (Ubuntu 22.04)
Launch a t2.micro or t3.micro instance. In its security group, allow inbound port 22 (SSH) and port 80 (HTTP).
Connect and clone the repository:
bash
ssh -i your-key.pem ubuntu@<public-ip>
git clone https://github.com/BSUPWorsham/CS408-Project.git aplin-law-portal
cd aplin-law-portal
Install system packages, then set the secrets and create the database and staff account:
bash
chmod +x install.sh configure.sh deploy/*.sh && ./install.sh
export SECRET_KEY="a-long-random-string"
export ADMIN_EMAIL="admin@aplinlaw.com"
export ADMIN_PASSWORD="a-strong-password"
source venv/bin/activate
./configure.sh
Run ./deploy/setup-ec2.sh. It installs Nginx (port 80, proxying to Gunicorn on 127.0.0.1:8000), writes the secrets to /etc/aplin-law.env (readable only by root), and installs and starts the aplin-law systemd service, which restarts the app after a crash or reboot.
Check it: sudo systemctl status aplin-law, then open http://<public-ip>/. Run sudo reboot and confirm the site comes back on its own.

Updating: run ./deploy/deploy.sh on the server. It pulls main, installs requirements, applies migrations, runs the test suite (stopping if any test fails), restarts the service and checks /api/health.

Never commit .pem keys, .env files or the database.

Media

See MEDIA_CREDITS.md for image sources and licenses.
