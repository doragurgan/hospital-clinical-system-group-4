# Hospital Clinical Information System

## CMPE 341 - Database Design and Management
### Group 4

## 1. Project Overview

The Hospital Clinical Information System is a database-driven web application designed to manage hospital operations, patient appointments, medical records, prescriptions, laboratory tests, and test results.

The system provides role-based access for administrators, doctors, and patients while maintaining data integrity, access control, and historical medical records.

This project was developed for academic and demonstration purposes. All sample patient information and medical records are fictional.

## 2. Technologies Used

- PostgreSQL 17
- Python 3.12
- Flask
- Flask-Login
- Psycopg
- HTML and CSS
- Jinja2
- Gunicorn
- bcrypt
- Docker
- Docker Compose
- pgAdmin 4

## 3. System Architecture

The application consists of four Docker services:

| Service | Description |
|---|---|
| PostgreSQL | Relational database management system |
| pgAdmin | Database administration interface |
| Web Application | Flask-based hospital management application |
| Attendance Worker | Automatic appointment attendance processing |

Docker volumes provide persistent database storage.

## 4. Database Structure

The relational database consists of nine tables:

| Table | Description |
|---|---|
| departments | Hospital departments |
| patients | Patient information |
| doctors | Doctor information and specializations |
| users | User accounts and authentication |
| appointments | Appointment scheduling and attendance |
| medical_records | Examination records and diagnoses |
| prescriptions | Prescribed medications |
| lab_tests | Laboratory test requests |
| test_results | Laboratory test results |

The database uses primary keys, foreign keys, unique constraints, check constraints, NOT NULL constraints, and triggers to maintain data integrity.

## 5. User Roles and Features

### Administrator

- Manage patient information.
- Manage doctor information and user accounts.
- Manage hospital departments.
- Manage appointments and attendance statuses.
- Cancel appointments.
- Activate and deactivate eligible accounts.
- Reset doctor account passwords.
- Link patient records with user accounts.

### Doctor

- View assigned appointments.
- Manage appointment attendance.
- Cancel and reschedule eligible appointments.
- Create and update medical records.
- Create and update prescriptions.
- Request laboratory tests.
- Enter and publish laboratory test results.
- View the medical history of assigned patients.
- Access other doctors' historical records in read-only mode where permitted.

### Patient

- Register and log in.
- Book appointments.
- View appointment history.
- Cancel and reschedule eligible appointments.
- View personal medical records.
- View prescriptions.
- View published laboratory test results.
- Deactivate the personal user account.

## 6. Business Rules

The application implements the following business rules:

- Appointments are scheduled in 30-minute time slots.
- A doctor cannot have multiple appointments at the same date and time.
- A patient cannot have multiple appointments at the same date and time.
- Patients must cancel appointments at least 24 hours in advance.
- Doctors and administrators must cancel appointments at least 12 hours in advance.
- Eligible appointments can be rescheduled at least 12 hours in advance.
- An appointment can be rescheduled a maximum of two times.
- Cancelled appointment time slots remain reserved.
- Patients can only view published laboratory test results.
- Historical clinical records are protected against physical deletion.
- Pending attendance statuses are automatically processed by the attendance worker.
- Appointment operations use the Europe/Istanbul time zone.

## 7. Security and Data Integrity

The system implements:

- bcrypt password hashing.
- Role-based access control.
- Session-based authentication.
- CSRF protection for POST requests.
- Parameterized SQL queries.
- Server-side input validation.
- Database integrity constraints.
- Transaction-based database operations.
- Historical record protection triggers.
- Environment-based configuration.
- Localhost-restricted database and pgAdmin ports.

The private `.env` file is excluded from version control through `.gitignore`.

The provided credentials are intended for local academic demonstrations only.

## 8. Installation and Setup

### Prerequisites

Install the following software:

- Docker Desktop or Docker Engine
- Docker Compose
- Git

### Step 1: Clone the Repository

Copy the repository URL using the Code button on GitHub.

```bash
git clone https://github.com/doragurgan/hospital-clinical-system-group-4.git
cd hospital-clinical-system-group-4
```

### Step 2: Configure Environment Variables

Create a local environment configuration file:

```bash
cp .env.example .env
```

The default configuration is suitable for local demonstration purposes.

### Step 3: Start the Application

```bash
docker compose up -d --build
```

During the first initialization, PostgreSQL automatically executes:

1. `schema.sql`
2. `data.sql`

These scripts create the database structure and insert fictional sample data.

### Step 4: Check Container Status

```bash
docker compose ps
```

### Step 5: Open the Application

Open the following address in a web browser:

http://localhost:5001

## 9. Application Access

| Service | Address |
|---|---|
| Web Application | http://localhost:5001 |
| pgAdmin | http://localhost:5050 |
| PostgreSQL | localhost:5432 |
| Application Health Check | http://localhost:5001/health |

These addresses assume the default environment configuration.

## 10. Demo User Accounts

All initial application demo accounts use the following password:

```text
HospitalDemo2026!
```

| Username | Role |
|---|---|
| admin01 | Administrator |
| doctor01 | Doctor |
| doctor02 | Doctor |
| doctor03 | Doctor |
| doctor04 | Doctor |
| patient01 | Patient |
| patient02 | Patient |
| patient03 | Patient |

These accounts are automatically created when the database is initialized for the first time.

Application passwords are stored as bcrypt hashes in the database.

## 11. Database Connection

The default PostgreSQL connection settings are:

| Parameter | Value |
|---|---|
| Host | localhost |
| Port | 5432 |
| Database | hospital_db |
| Username | hospital_user |
| Password | HospitalDemoDB2026! |

When connecting from pgAdmin inside Docker, use `postgres` as the host and `5432` as the port.

### pgAdmin Login

| Parameter | Value |
|---|---|
| Email | admin@hospitaldemo.com |
| Password | HospitalDemoAdmin2026! |

These values are local demonstration credentials and can be configured through the `.env` file.

## 12. SQL Queries

The `queries.sql` file contains three analytical SQL queries.

### Query 1: Patient Examination History

Uses INNER JOIN operations to display attended appointments together with patient information, doctor information, departments, and diagnoses.

### Query 2: Laboratory Result Publication Analysis

Uses aggregate functions, GROUP BY, ORDER BY, and FILTER expressions to analyze published and unpublished laboratory results by department.

### Query 3: Patients with Unpublished Lab Results

Uses a correlated subquery and the EXISTS operator to identify patients with unpublished laboratory test results.

To execute all three queries:

```bash
docker compose exec -T postgres psql -U hospital_user -d hospital_db -P pager=off -v ON_ERROR_STOP=1 < queries.sql
```

## 13. Database Triggers

Database triggers prevent physical deletion from the following historical tables:

- appointments
- medical_records
- prescriptions
- lab_tests
- test_results

This mechanism protects clinical history and maintains database consistency.

## 14. Project Structure

```text
hospital-clinical-system-group-4/
|
|-- .env.example
|-- .gitignore
|-- README.md
|-- docker-compose.yml
|-- schema.sql
|-- data.sql
|-- queries.sql
|
|-- web/
    |-- Dockerfile
    |-- requirements.txt
    |-- app.py
    |-- templates/
```

## 15. Useful Docker Commands

Start the application:

```bash
docker compose up -d
```

Check container status:

```bash
docker compose ps
```

View application logs:

```bash
docker compose logs web
```

View attendance worker logs:

```bash
docker compose logs attendance-worker
```

Access PostgreSQL:

```bash
docker compose exec postgres psql -U hospital_user -d hospital_db
```

Stop the application:

```bash
docker compose down
```

Rebuild and restart the application:

```bash
docker compose up -d --build
```

## 16. Persistent Data and Database Initialization

The database uses a persistent Docker volume.

The schema and sample data scripts are automatically executed only when PostgreSQL initializes an empty database volume.

Stopping or restarting the containers does not normally delete stored database records.

Warning: Running `docker compose down -v` removes the project's persistent Docker volumes and deletes stored database data.

## 17. Testing

The project has been tested for:

- Database connectivity.
- User authentication.
- Role-based access control.
- Patient registration.
- Appointment booking.
- Duplicate appointment prevention.
- Appointment cancellation and rescheduling.
- Medical record management.
- Prescription management.
- Laboratory test management.
- Laboratory result publication.
- Department management.
- Doctor account management.
- Automatic attendance processing.
- Primary key and foreign key integrity.
- Historical record deletion protection.
- CSRF protection for logout requests.
- Analytical SQL query execution.

## 18. Academic Disclaimer

This application was developed as an academic database management project for CMPE 341.

All sample patient records, contact information, diagnoses, prescriptions, and laboratory results are fictional demonstration data.

The application is not intended for real-world clinical use or the storage of actual patient information.

The default demo credentials must not be used in a production environment.

## 19. Project Information

- Course: CMPE 341 - Database Design and Management
- Project: Hospital Clinical Information System
- Group: 4
- Year: 2026

## 20. Cloud Deployment

The application has been successfully deployed on an Amazon
Web Services (AWS) EC2 Linux virtual machine.

### Deployment Configuration

- Cloud Provider: Amazon Web Services (AWS)
- Service: Amazon EC2
- Operating System: Ubuntu 26.04.1 LTS
- Instance Type: t3.small
- CPU: 2 vCPUs
- Memory: 2 GiB
- Storage: 20 GiB
- Reverse Proxy: Nginx
- HTTPS Certificate: Let's Encrypt
- Automatic Certificate Renewal: Certbot

### Deployment Security

- HTTPS encryption with automatic HTTP redirection.
- Restricted SSH access.
- PostgreSQL and pgAdmin are not publicly accessible.
- Secure environment variables.
- Separate passwords for deployed user accounts.
- Role-based authentication and authorization.

### Deployment Verification

- All four Docker containers are running.
- Database health check passed.
- Public HTTPS access was successfully tested.
- Administrator, Doctor and Patient login tests passed.
- Automatic certificate renewal simulation passed.

The public deployment address is provided in the project
report. The demo credentials documented in this README
are intended for local installations only.

This application is an academic prototype and must not
be used to store real patient information.
