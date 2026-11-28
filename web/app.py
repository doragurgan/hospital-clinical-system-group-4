# ============================================================
# HOSPITAL CLINICAL INFORMATION SYSTEM
# CMPE 341 - GROUP 4
# Flask Application - Complete Backend
# ============================================================

import os
import sys
import time
import secrets
import bcrypt
import psycopg

from contextlib import contextmanager
from datetime import datetime, date, timedelta
from functools import wraps
from zoneinfo import ZoneInfo

from psycopg.rows import dict_row
from psycopg.errors import IntegrityError, UniqueViolation

from flask import (
    Flask,
    request,
    redirect,
    url_for,
    render_template,
    flash,
    jsonify,
    session,
    abort,
    has_request_context
)

from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    logout_user,
    login_required,
    current_user
)


# ============================================================
# 1. APPLICATION CONFIGURATION
# ============================================================

app = Flask(__name__)

app.config.update(
    SECRET_KEY=os.environ["FLASK_SECRET_KEY"],
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.environ.get("SESSION_COOKIE_SECURE", "false").lower()
        == "true"
    ),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=1024 * 1024
)

TURKEY_TZ = ZoneInfo("Europe/Istanbul")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


# ============================================================
# 2. DATABASE CONNECTION AND TRANSACTIONS
# ============================================================

def get_db_connection():
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        row_factory=dict_row,
        options="-c timezone=Europe/Istanbul",
        connect_timeout=5
    )


@contextmanager
def db(write=False):

    with get_db_connection() as conn:

        if write:

            # Serialize application write transactions.
            # Protect business rules against concurrent changes.
            conn.execute(
                "SELECT pg_advisory_xact_lock(34104)"
            )

            if (
                has_request_context()
                and current_user.is_authenticated
            ):
                user = get_active_user(
                    conn, int(current_user.id)
                )

                if (
                    user is None
                    or user["role"] != current_user.role
                ):
                    abort(403)

        yield conn


def one(conn, query, params=()):
    return conn.execute(query, params).fetchone()


def rows(conn, query, params=()):
    return conn.execute(query, params).fetchall()


def now_tr():
    return datetime.now(TURKEY_TZ)


# ============================================================
# 3. VALIDATION AND SECURITY HELPERS
# ============================================================

class FormError(Exception):
    pass


def form_text(name, required=False, max_length=10000):

    value = request.form.get(name, "").strip()

    if required and not value:
        raise FormError(
            f"{name.replace('_', ' ').capitalize()} is required."
        )

    if len(value) > max_length or "\x00" in value:
        raise FormError("Invalid or excessively long input.")

    return value or None


def positive_id(value):

    try:
        result = int(value)

        if result < 1 or result > 2147483647:
            raise ValueError

        return result

    except (ValueError, TypeError):
        raise FormError("Invalid record ID.")


def optional_id(value):

    if not value:
        return None

    return positive_id(value)


def form_date(name):

    try:
        return date.fromisoformat(
            request.form.get(name, "")
        )

    except ValueError:
        raise FormError("Invalid date.")


def appointment_datetime():

    try:
        value = datetime.strptime(
            request.form.get("appointment_date", "")
            + " "
            + request.form.get("appointment_time", ""),
            "%Y-%m-%d %H:%M"
        ).replace(tzinfo=TURKEY_TZ)

    except ValueError:
        raise FormError("Invalid appointment date or time.")

    if value <= now_tr():
        raise FormError("Please select a future date and time.")

    if value.minute not in (0, 30):
        raise FormError(
            "Appointments must start at :00 or :30."
        )

    return value


def hash_password(password):

    encoded = password.encode("utf-8")

    if len(password) < 12 or len(encoded) > 72:
        raise FormError(
            "Password must have at least 12 characters "
            "and must not exceed 72 UTF-8 bytes."
        )

    return bcrypt.hashpw(
        encoded,
        bcrypt.gensalt(rounds=12)
    ).decode("utf-8")


def verify_password(password, password_hash):

    try:
        encoded = password.encode("utf-8")

        if len(encoded) > 72:
            return False

        return bcrypt.checkpw(
            encoded,
            password_hash.encode("utf-8")
        )

    except (ValueError, TypeError):
        return False


def get_csrf_token():

    token = session.get("csrf_token")

    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token

    return token


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": get_csrf_token()}


@app.before_request
def csrf_protection():

    if request.method == "POST":

        expected = session.get("csrf_token", "")
        submitted = request.form.get("csrf_token", "")

        if (
            not expected
            or not secrets.compare_digest(
                expected.encode("utf-8"),
                submitted.encode("utf-8")
            )
        ):
            abort(400, description="Invalid form security token.")


@app.after_request
def security_headers(response):

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"

    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"

    return response


def roles_required(*allowed_roles):

    def decorator(function):

        @wraps(function)
        @login_required
        def wrapped(*args, **kwargs):

            if current_user.role not in allowed_roles:
                abort(403)

            return function(*args, **kwargs)

        return wrapped

    return decorator


def form_error_destination():

    destinations = {
        "patient_cancel_appointment": "patient_appointments",
        "patient_deactivate_account": "dashboard",
        "doctor_cancel_appointment": "doctor_appointments",
        "doctor_mark_attended": "doctor_appointments",
        "admin_cancel_appointment": "admin_appointments",
        "admin_mark_attended": "admin_appointments",
        "logout": "login"
    }

    destination = destinations.get(request.endpoint)

    if destination:
        return url_for(destination)

    return request.path


@app.errorhandler(FormError)
def handle_form_error(error):

    flash(str(error))
    return redirect(form_error_destination())


@app.errorhandler(IntegrityError)
def handle_integrity_error(error):

    constraint = getattr(
        error.diag, "constraint_name", None
    )

    if constraint in (
        "uq_doctor_appointment",
        "uq_patient_appointment"
    ):
        message = (
            "This time slot is unavailable for you "
            "or the selected doctor."
        )

    elif isinstance(error, UniqueViolation):
        message = "A record with these unique details already exists."

    else:
        message = (
            "The operation violates a database constraint."
        )

    if request.method == "POST":
        flash(message)
        return redirect(form_error_destination())

    return message, 409
    # ============================================================
# 4. USER AUTHENTICATION
# ============================================================

class HospitalUser(UserMixin):

    def __init__(self, record):

        self.id = str(record["user_id"])
        self.username = record["username"]
        self.role = record["role"]
        self.patient_id = record["patient_id"]
        self.doctor_id = record["doctor_id"]
        self.active = record["is_active"]

    @property
    def is_active(self):
        return self.active


def get_active_user(conn, user_id):

    return one(conn, """
        SELECT u.*
        FROM users u
        LEFT JOIN doctors d
            ON u.doctor_id = d.doctor_id
        WHERE u.user_id = %s
          AND u.is_active = TRUE
          AND (
              u.role <> 'doctor'
              OR d.is_active = TRUE
          )
    """, (user_id,))


@login_manager.user_loader
def load_user(user_id):

    try:
        user_id = int(user_id)

    except (ValueError, TypeError):
        return None

    with db() as conn:
        record = get_active_user(conn, user_id)

    if record is None:
        return None

    return HospitalUser(record)


@app.route("/")
def home():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = form_text("username", True, 50)
        password = request.form.get("password", "")

        with db() as conn:

            record = one(conn, """
                SELECT u.*
                FROM users u
                LEFT JOIN doctors d
                    ON u.doctor_id = d.doctor_id
                WHERE u.username = %s
                  AND u.is_active = TRUE
                  AND (
                      u.role <> 'doctor'
                      OR d.is_active = TRUE
                  )
            """, (username,))

        if not record or not verify_password(
            password, record["password_hash"]
        ):
            flash("Invalid username or password.")
            return render_template("login.html"), 401

        session.clear()
        login_user(HospitalUser(record))
        session.permanent = True
        get_csrf_token()

        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()
    session.clear()

    return redirect(url_for("login"))


@app.route("/dashboard")
@roles_required("admin", "doctor", "patient")
def dashboard():

    return render_template("dashboard.html")


@app.route("/health")
def health():

    try:
        with db() as conn:
            one(conn, "SELECT 1")

        return jsonify(
            status="ok",
            database="connected"
        )

    except (psycopg.Error, KeyError, ValueError):

        app.logger.exception("Database connection failed")

        return jsonify(status="error"), 503


# ============================================================
# 5. PATIENT REGISTRATION AND ACCOUNT MANAGEMENT
# ============================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        first_name = form_text("first_name", True, 50)
        last_name = form_text("last_name", True, 50)
        birth_date = form_date("date_of_birth")

        gender = form_text("gender", False, 20)
        phone = form_text("phone", False, 20)
        email = form_text("email", False, 100)
        address = form_text("address")

        username = form_text("username", True, 50)
        password = request.form.get("password", "")
        confirmation = request.form.get(
            "confirm_password", ""
        )

        if birth_date > now_tr().date():
            raise FormError("Invalid date of birth.")

        if gender not in (
            None, "male", "female", "other"
        ):
            raise FormError("Invalid gender selection.")

        if password != confirmation:
            raise FormError("Passwords do not match.")

        password_hash = hash_password(password)

        with db(write=True) as conn:

            existing_patient = one(conn, """
                SELECT patient_id
                FROM patients
                WHERE (
                    LOWER(first_name) = LOWER(%s)
                    AND LOWER(last_name) = LOWER(%s)
                    AND date_of_birth = %s
                )
                OR (
                    email IS NOT NULL
                    AND LOWER(email) = LOWER(%s)
                )
                OR (
                    phone IS NOT NULL
                    AND phone = %s
                )
                LIMIT 1
            """, (
                first_name,
                last_name,
                birth_date,
                email,
                phone
            ))

            if existing_patient:
                raise FormError(
                    "A possible existing patient record was found. "
                    "Please contact the administrator."
                )

            patient = one(conn, """
                INSERT INTO patients (
                    first_name,
                    last_name,
                    date_of_birth,
                    gender,
                    phone,
                    email,
                    address
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING patient_id
            """, (
                first_name,
                last_name,
                birth_date,
                gender,
                phone,
                email,
                address
            ))

            conn.execute("""
                INSERT INTO users (
                    username,
                    password_hash,
                    role,
                    patient_id
                )
                VALUES (%s, %s, 'patient', %s)
            """, (
                username,
                password_hash,
                patient["patient_id"]
            ))

        flash("Patient account created successfully!")

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/patient/deactivate-account", methods=["POST"])
@roles_required("patient")
def patient_deactivate_account():

    password = request.form.get("password", "")

    with db(write=True) as conn:

        user = one(conn, """
            SELECT password_hash
            FROM users
            WHERE user_id = %s
        """, (int(current_user.id),))

        if not user or not verify_password(
            password, user["password_hash"]
        ):
            raise FormError("Incorrect password.")

        conn.execute("""
            UPDATE users
            SET is_active = FALSE
            WHERE user_id = %s
              AND role = 'patient'
        """, (int(current_user.id),))

    logout_user()
    session.clear()

    flash("Your login account has been deactivated.")

    return redirect(url_for("login"))


# ============================================================
# 6. SHARED APPOINTMENT FUNCTIONS
# ============================================================

def get_appointment_groups(role):

    if role == "patient":
        condition = "a.patient_id = %s"
        params = (current_user.patient_id,)
        cancellation_hours = 24

    elif role == "doctor":
        condition = "a.doctor_id = %s"
        params = (current_user.doctor_id,)
        cancellation_hours = 12

    else:
        condition = "TRUE"
        params = ()
        cancellation_hours = 12

    query = f"""
        SELECT
            a.appointment_id,
            a.patient_id,
            a.doctor_id,

            CONCAT(p.first_name, ' ', p.last_name)
                AS patient_name,

            CONCAT(d.first_name, ' ', d.last_name)
                AS doctor_name,

            a.department_name_snapshot AS department,

            TO_CHAR(
                a.appointment_date
                AT TIME ZONE 'Europe/Istanbul',
                'DD.MM.YYYY HH24:MI'
            ) AS date,

            a.reason,
            a.status,
            a.attendance_status,
            a.reschedule_count,
            a.cancellation_reason,
            a.cancelled_at,
            a.cancelled_by_user_id,

            mr.record_id,

            (
                a.status = 'scheduled'
                AND a.appointment_date >=
                    CURRENT_TIMESTAMP
                    + INTERVAL '{cancellation_hours} hours'
            ) AS can_cancel,

            (
                a.status = 'scheduled'
                AND a.reschedule_count < 2
                AND a.appointment_date >=
                    CURRENT_TIMESTAMP + INTERVAL '12 hours'
                AND p.is_active = TRUE
                AND d.is_active = TRUE
            ) AS can_reschedule,

            (
                a.status = 'scheduled'
                AND a.attendance_status <> 'attended'
                AND a.appointment_date::date <= CURRENT_DATE
            ) AS can_mark_attended,

            (
                a.status = 'scheduled'
                AND a.appointment_date::date <= CURRENT_DATE
            ) AS can_correct_attendance,

            CASE
                WHEN a.status = 'cancelled'
                    THEN 'cancelled'
                WHEN a.appointment_date >= CURRENT_TIMESTAMP
                    THEN 'upcoming'
                ELSE 'past'
            END AS appointment_group

        FROM appointments a

        JOIN patients p
            ON a.patient_id = p.patient_id

        JOIN doctors d
            ON a.doctor_id = d.doctor_id

        LEFT JOIN medical_records mr
            ON a.appointment_id = mr.appointment_id

        WHERE {condition}

        ORDER BY a.appointment_date ASC
    """

    with db() as conn:
        appointments = rows(conn, query, params)

    groups = {
        "upcoming": [],
        "past": [],
        "cancelled": []
    }

    for appointment in appointments:

        groups[
            appointment["appointment_group"]
        ].append(appointment)

    return groups


def get_owned_appointment(conn, appointment_id, role):

    if role == "patient":
        condition = "a.patient_id = %s"
        owner_id = current_user.patient_id

    elif role == "doctor":
        condition = "a.doctor_id = %s"
        owner_id = current_user.doctor_id

    else:
        abort(403)

    appointment = one(conn, f"""
        SELECT
            a.*,

            CONCAT(p.first_name, ' ', p.last_name)
                AS patient_name,

            CONCAT(d.first_name, ' ', d.last_name)
                AS doctor_name,

            a.department_name_snapshot AS department,

            p.is_active AS patient_active,
            d.is_active AS doctor_active,

            TO_CHAR(
                a.appointment_date
                AT TIME ZONE 'Europe/Istanbul',
                'DD.MM.YYYY HH24:MI'
            ) AS date

        FROM appointments a

        JOIN patients p
            ON a.patient_id = p.patient_id

        JOIN doctors d
            ON a.doctor_id = d.doctor_id

        WHERE a.appointment_id = %s
          AND {condition}
    """, (appointment_id, owner_id))

    if appointment is None:
        abort(404)

    return appointment


def cancel_appointment(appointment_id, role):

    reason = form_text(
        "cancellation_reason",
        required=(role != "patient"),
        max_length=500
    )

    if role == "patient":

        condition = "patient_id = %s"
        params = (current_user.patient_id,)
        hours = 24

    elif role == "doctor":

        condition = "doctor_id = %s"
        params = (current_user.doctor_id,)
        hours = 12

    elif role == "admin":

        condition = "TRUE"
        params = ()
        hours = 12

    else:
        abort(403)

    with db(write=True) as conn:

        cancelled = one(conn, f"""
            UPDATE appointments
            SET
                status = 'cancelled',
                cancellation_reason = %s,
                cancelled_at = CURRENT_TIMESTAMP,
                cancelled_by_user_id = %s

            WHERE appointment_id = %s
              AND status = 'scheduled'
              AND appointment_date >=
                  clock_timestamp()
                  + INTERVAL '{hours} hours'
              AND {condition}

            RETURNING appointment_id
        """, (
            reason,
            int(current_user.id),
            appointment_id,
            *params
        ))

        if not cancelled:
            raise FormError(
                f"Cancellation unavailable. "
                f"Appointments must be cancelled "
                f"at least {hours} hours in advance."
            )

    flash("Appointment cancelled successfully.")

    return redirect(url_for(f"{role}_appointments"))


def reschedule_appointment(appointment_id, role):

    endpoint = f"{role}_appointments"

    with db(write=request.method == "POST") as conn:

        appointment = get_owned_appointment(
            conn, appointment_id, role
        )

        if (
            appointment["status"] != "scheduled"
            or appointment["reschedule_count"] >= 2
            or appointment["appointment_date"]
                < now_tr() + timedelta(hours=12)
            or not appointment["patient_active"]
            or not appointment["doctor_active"]
        ):
            flash("This appointment cannot be rescheduled.")
            return redirect(url_for(endpoint))

        if request.method == "POST":

            new_date = appointment_datetime()

            if new_date == appointment["appointment_date"]:
                raise FormError(
                    "Please choose a different date or time."
                )

            updated = one(conn, """
                UPDATE appointments
                SET
                    appointment_date = %s,
                    reschedule_count = reschedule_count + 1

                WHERE appointment_id = %s
                  AND status = 'scheduled'
                  AND reschedule_count < 2
                  AND appointment_date >=
                      clock_timestamp() + INTERVAL '12 hours'

                RETURNING appointment_id
            """, (new_date, appointment_id))

            if not updated:
                raise FormError(
                    "This appointment cannot be rescheduled."
                )

    if request.method == "POST":

        flash("Appointment rescheduled successfully!")

        return redirect(url_for(endpoint))

    return render_template(
        "reschedule_appointment.html",
        appointment=appointment
    )


def update_attendance(appointment_id, role):

    attendance = request.form.get(
        "attendance_status", "attended"
    )

    if attendance not in ("attended", "no_show"):
        raise FormError("Invalid attendance status.")

    if role == "doctor":

        condition = "doctor_id = %s"
        params = (current_user.doctor_id,)

    elif role == "admin":

        condition = "TRUE"
        params = ()

    else:
        abort(403)

    with db(write=True) as conn:

        updated = one(conn, f"""
            UPDATE appointments
            SET attendance_status = %s

            WHERE appointment_id = %s
              AND status = 'scheduled'
              AND appointment_date::date <= CURRENT_DATE
              AND {condition}

            RETURNING appointment_id
        """, (
            attendance,
            appointment_id,
            *params
        ))

        if not updated:
            raise FormError(
                "Attendance cannot be updated."
            )

    flash("Attendance updated successfully.")

    return redirect(url_for(f"{role}_appointments"))
    # ============================================================
# 7. PATIENT APPOINTMENT MANAGEMENT
# ============================================================

@app.route("/patient/appointments")
@roles_required("patient")
def patient_appointments():

    groups = get_appointment_groups("patient")

    return render_template(
        "patient_appointments.html",
        **groups
    )


@app.route("/patient/book", methods=["GET", "POST"])
@roles_required("patient")
def book_appointment():

    if request.method == "POST":

        doctor_id = positive_id(
            request.form.get("doctor_id")
        )

        reason = form_text("reason")

        with db(write=True) as conn:

            appointment_date = appointment_datetime()

            patient = one(conn, """
                SELECT patient_id
                FROM patients
                WHERE patient_id = %s
                  AND is_active = TRUE
            """, (current_user.patient_id,))

            if not patient:
                raise FormError(
                    "Patient record is inactive."
                )

            doctor = one(conn, """
                SELECT dep.department_name
                FROM doctors d

                JOIN departments dep
                    ON d.department_id = dep.department_id

                WHERE d.doctor_id = %s
                  AND d.is_active = TRUE
            """, (doctor_id,))

            if not doctor:
                raise FormError(
                    "Selected doctor is unavailable."
                )

            conn.execute("""
                INSERT INTO appointments (
                    patient_id,
                    doctor_id,
                    appointment_date,
                    department_name_snapshot,
                    reason
                )
                VALUES (%s, %s, %s, %s, %s)
            """, (
                current_user.patient_id,
                doctor_id,
                appointment_date,
                doctor["department_name"],
                reason
            ))

        flash("Appointment booked successfully!")

        return redirect(url_for("patient_appointments"))

    with db() as conn:

        doctors = rows(conn, """
            SELECT
                d.doctor_id,
                d.first_name,
                d.last_name,
                dep.department_name

            FROM doctors d

            JOIN departments dep
                ON d.department_id = dep.department_id

            WHERE d.is_active = TRUE

            ORDER BY dep.department_name, d.last_name
        """)

    return render_template(
        "book_appointment.html",
        doctors=doctors
    )


@app.route(
    "/patient/appointments/<int:appointment_id>/cancel",
    methods=["POST"]
)
@roles_required("patient")
def patient_cancel_appointment(appointment_id):

    return cancel_appointment(
        appointment_id, "patient"
    )


@app.route(
    "/patient/appointments/<int:appointment_id>/reschedule",
    methods=["GET", "POST"]
)
@roles_required("patient")
def patient_reschedule_appointment(appointment_id):

    return reschedule_appointment(
        appointment_id, "patient"
    )


# ============================================================
# 8. MEDICAL HISTORY HELPERS
# ============================================================

def get_prescriptions(conn, record_id):

    return rows(conn, """
        SELECT *
        FROM prescriptions
        WHERE record_id = %s
        ORDER BY prescribed_at DESC, prescription_id DESC
    """, (record_id,))


def get_lab_tests(conn, record_id):

    tests = rows(conn, """
        SELECT *
        FROM lab_tests
        WHERE record_id = %s
        ORDER BY ordered_at DESC, lab_test_id DESC
    """, (record_id,))

    for test in tests:

        test["result"] = one(conn, """
            SELECT *
            FROM test_results
            WHERE lab_test_id = %s
        """, (test["lab_test_id"],))

    return tests


def get_medical_history(conn, patient_id, include_tests=False):

    records = rows(conn, """
        SELECT
            mr.*,

            a.doctor_id,
            a.appointment_id,

            CONCAT(d.first_name, ' ', d.last_name)
                AS doctor_name,

            a.department_name_snapshot AS department,

            TO_CHAR(
                a.appointment_date
                AT TIME ZONE 'Europe/Istanbul',
                'DD.MM.YYYY HH24:MI'
            ) AS appointment_date

        FROM medical_records mr

        JOIN appointments a
            ON mr.appointment_id = a.appointment_id

        JOIN doctors d
            ON a.doctor_id = d.doctor_id

        WHERE a.patient_id = %s

        ORDER BY a.appointment_date DESC
    """, (patient_id,))

    for record in records:

        record["prescriptions"] = get_prescriptions(
            conn, record["record_id"]
        )

        if include_tests:

            record["lab_tests"] = get_lab_tests(
                conn, record["record_id"]
            )

    return records


# ============================================================
# 9. PATIENT MEDICAL HISTORY AND LAB RESULTS
# ============================================================

@app.route("/patient/medical-history")
@roles_required("patient")
def patient_medical_history():

    with db() as conn:

        records = get_medical_history(
            conn,
            current_user.patient_id
        )

    return render_template(
        "patient_medical_history.html",
        records=records
    )


@app.route("/patient/lab-results")
@roles_required("patient")
def patient_lab_results():

    with db() as conn:

        results = rows(conn, """
            SELECT
                lt.test_name,

                CONCAT(d.first_name, ' ', d.last_name)
                    AS doctor_name,

                a.department_name_snapshot AS department,

                TO_CHAR(
                    lt.ordered_at
                    AT TIME ZONE 'Europe/Istanbul',
                    'DD.MM.YYYY HH24:MI'
                ) AS ordered_at,

                TO_CHAR(
                    tr.result_date,
                    'DD.MM.YYYY'
                ) AS result_date,

                tr.result_value,
                tr.unit,
                tr.reference_range,
                tr.notes

            FROM test_results tr

            JOIN lab_tests lt
                ON tr.lab_test_id = lt.lab_test_id

            JOIN medical_records mr
                ON lt.record_id = mr.record_id

            JOIN appointments a
                ON mr.appointment_id = a.appointment_id

            JOIN doctors d
                ON a.doctor_id = d.doctor_id

            WHERE a.patient_id = %s
              AND tr.is_published = TRUE

            ORDER BY tr.result_date DESC,
                     tr.result_id DESC
        """, (current_user.patient_id,))

    return render_template(
        "patient_lab_results.html",
        results=results
    )


# ============================================================
# 10. DOCTOR APPOINTMENT MANAGEMENT
# ============================================================

@app.route("/doctor/appointments")
@roles_required("doctor")
def doctor_appointments():

    groups = get_appointment_groups("doctor")

    return render_template(
        "doctor_appointments.html",
        **groups
    )


@app.route(
    "/doctor/appointments/<int:appointment_id>/attended",
    methods=["POST"]
)
@roles_required("doctor")
def doctor_mark_attended(appointment_id):

    return update_attendance(
        appointment_id, "doctor"
    )


@app.route(
    "/doctor/appointments/<int:appointment_id>/cancel",
    methods=["POST"]
)
@roles_required("doctor")
def doctor_cancel_appointment(appointment_id):

    return cancel_appointment(
        appointment_id, "doctor"
    )


@app.route(
    "/doctor/appointments/<int:appointment_id>/reschedule",
    methods=["GET", "POST"]
)
@roles_required("doctor")
def doctor_reschedule_appointment(appointment_id):

    return reschedule_appointment(
        appointment_id, "doctor"
    )


# ============================================================
# 11. DOCTOR MEDICAL RECORD MANAGEMENT
# ============================================================

@app.route(
    "/doctor/appointments/<int:appointment_id>/medical-record",
    methods=["GET", "POST"]
)
@roles_required("doctor")
def doctor_medical_record(appointment_id):

    with db(write=request.method == "POST") as conn:

        appointment = get_owned_appointment(
            conn, appointment_id, "doctor"
        )

        record = one(conn, """
            SELECT *
            FROM medical_records
            WHERE appointment_id = %s
        """, (appointment_id,))

        if request.method == "POST":

            symptoms = form_text("symptoms")
            diagnosis = form_text("diagnosis", True)
            treatment_notes = form_text("treatment_notes")

            if record:

                conn.execute("""
                    UPDATE medical_records
                    SET
                        symptoms = %s,
                        diagnosis = %s,
                        treatment_notes = %s
                    WHERE record_id = %s
                """, (
                    symptoms,
                    diagnosis,
                    treatment_notes,
                    record["record_id"]
                ))

            else:

                if appointment["status"] == "cancelled":
                    raise FormError(
                        "Cannot create a medical record "
                        "for a cancelled appointment."
                    )

                conn.execute("""
                    INSERT INTO medical_records (
                        appointment_id,
                        symptoms,
                        diagnosis,
                        treatment_notes
                    )
                    VALUES (%s, %s, %s, %s)
                """, (
                    appointment_id,
                    symptoms,
                    diagnosis,
                    treatment_notes
                ))

        elif record:

            record["prescriptions"] = get_prescriptions(
                conn, record["record_id"]
            )

            record["lab_tests"] = get_lab_tests(
                conn, record["record_id"]
            )

    if request.method == "POST":

        flash("Medical record saved successfully!")

        return redirect(url_for(
            "doctor_medical_record",
            appointment_id=appointment_id
        ))

    return render_template(
        "medical_record_form.html",
        appointment=appointment,
        record=record
    )


def get_doctor_record(conn, record_id):

    record = one(conn, """
        SELECT
            mr.*,

            a.status AS appointment_status,
            a.department_name_snapshot AS department,

            CONCAT(p.first_name, ' ', p.last_name)
                AS patient_name

        FROM medical_records mr

        JOIN appointments a
            ON mr.appointment_id = a.appointment_id

        JOIN patients p
            ON a.patient_id = p.patient_id

        WHERE mr.record_id = %s
          AND a.doctor_id = %s
    """, (
        record_id,
        current_user.doctor_id
    ))

    if not record:
        abort(404)

    return record
    # ============================================================
# 12. DOCTOR PRESCRIPTION MANAGEMENT
# ============================================================

@app.route(
    "/doctor/records/<int:record_id>/prescription",
    methods=["GET", "POST"]
)
@roles_required("doctor")
def doctor_prescription(record_id):

    with db(write=request.method == "POST") as conn:

        record = get_doctor_record(conn, record_id)

        if request.method == "POST":
            raw_id = request.form.get("prescription_id")
        else:
            raw_id = request.args.get("prescription_id")

        prescription_id = optional_id(raw_id)

        prescription = None

        if prescription_id:

            prescription = one(conn, """
                SELECT *
                FROM prescriptions
                WHERE prescription_id = %s
                  AND record_id = %s
            """, (prescription_id, record_id))

            if not prescription:
                abort(404)

        if request.method == "POST":

            medication_name = form_text(
                "medication_name", True, 150
            )

            dosage = form_text("dosage", True, 100)
            frequency = form_text("frequency", False, 100)

            duration = optional_id(
                request.form.get("duration_days")
            )

            instructions = form_text("instructions")

            if prescription:

                conn.execute("""
                    UPDATE prescriptions
                    SET
                        medication_name = %s,
                        dosage = %s,
                        frequency = %s,
                        duration_days = %s,
                        instructions = %s

                    WHERE prescription_id = %s
                      AND record_id = %s
                """, (
                    medication_name,
                    dosage,
                    frequency,
                    duration,
                    instructions,
                    prescription_id,
                    record_id
                ))

            else:

                if record["appointment_status"] == "cancelled":
                    raise FormError(
                        "Cannot create prescriptions "
                        "for cancelled appointments."
                    )

                conn.execute("""
                    INSERT INTO prescriptions (
                        record_id,
                        medication_name,
                        dosage,
                        frequency,
                        duration_days,
                        instructions
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    record_id,
                    medication_name,
                    dosage,
                    frequency,
                    duration,
                    instructions
                ))

    if request.method == "POST":

        flash("Prescription saved successfully!")

        return redirect(url_for(
            "doctor_medical_record",
            appointment_id=record["appointment_id"]
        ))

    return render_template(
        "prescription_form.html",
        record=record,
        prescription=prescription
    )


# ============================================================
# 13. DOCTOR LABORATORY TEST MANAGEMENT
# ============================================================

@app.route(
    "/doctor/records/<int:record_id>/lab-test",
    methods=["GET", "POST"]
)
@roles_required("doctor")
def doctor_lab_test(record_id):

    with db(write=request.method == "POST") as conn:

        record = get_doctor_record(conn, record_id)

        if request.method == "POST":
            raw_id = request.form.get("lab_test_id")
        else:
            raw_id = request.args.get("lab_test_id")

        lab_test_id = optional_id(raw_id)

        lab_test = None

        if lab_test_id:

            lab_test = one(conn, """
                SELECT *
                FROM lab_tests
                WHERE lab_test_id = %s
                  AND record_id = %s
            """, (lab_test_id, record_id))

            if not lab_test:
                abort(404)

        if request.method == "POST":

            test_name = form_text(
                "test_name", True, 150
            )

            if lab_test:

                status = request.form.get("status", "")

                if status not in (
                    "requested",
                    "in_progress",
                    "completed"
                ):
                    raise FormError("Invalid test status.")

                existing_result = one(conn, """
                    SELECT result_id
                    FROM test_results
                    WHERE lab_test_id = %s
                """, (lab_test_id,))

                if existing_result and status != "completed":
                    raise FormError(
                        "A test with a recorded result "
                        "must remain completed."
                    )

                conn.execute("""
                    UPDATE lab_tests
                    SET
                        test_name = %s,
                        status = %s
                    WHERE lab_test_id = %s
                      AND record_id = %s
                """, (
                    test_name,
                    status,
                    lab_test_id,
                    record_id
                ))

            else:

                if record["appointment_status"] == "cancelled":
                    raise FormError(
                        "Cannot order laboratory tests "
                        "for cancelled appointments."
                    )

                conn.execute("""
                    INSERT INTO lab_tests (
                        record_id,
                        test_name,
                        status
                    )
                    VALUES (%s, %s, 'requested')
                """, (record_id, test_name))

    if request.method == "POST":

        flash("Laboratory test saved successfully!")

        return redirect(url_for(
            "doctor_medical_record",
            appointment_id=record["appointment_id"]
        ))

    return render_template(
        "lab_test_form.html",
        record=record,
        lab_test=lab_test
    )


# ============================================================
# 14. DOCTOR TEST RESULT MANAGEMENT
# ============================================================

@app.route(
    "/doctor/lab-tests/<int:lab_test_id>/result",
    methods=["GET", "POST"]
)
@roles_required("doctor")
def doctor_test_result(lab_test_id):

    with db(write=request.method == "POST") as conn:

        lab_test = one(conn, """
            SELECT
                lt.*,
                a.appointment_id,
                a.department_name_snapshot AS department,

                CONCAT(p.first_name, ' ', p.last_name)
                    AS patient_name

            FROM lab_tests lt

            JOIN medical_records mr
                ON lt.record_id = mr.record_id

            JOIN appointments a
                ON mr.appointment_id = a.appointment_id

            JOIN patients p
                ON a.patient_id = p.patient_id

            WHERE lt.lab_test_id = %s
              AND a.doctor_id = %s
        """, (
            lab_test_id,
            current_user.doctor_id
        ))

        if not lab_test:
            abort(404)

        result = one(conn, """
            SELECT *
            FROM test_results
            WHERE lab_test_id = %s
        """, (lab_test_id,))

        if request.method == "POST":

            result_value = form_text(
                "result_value", True, 100
            )

            unit = form_text("unit", False, 50)

            reference_range = form_text(
                "reference_range", False, 100
            )

            result_date = form_date("result_date")
            notes = form_text("notes")

            is_published = (
                request.form.get("is_published")
                in ("true", "on", "1")
            )

            if result_date > now_tr().date():
                raise FormError(
                    "Result date cannot be in the future."
                )

            if result_date < lab_test["ordered_at"].date():
                raise FormError(
                    "Result date cannot precede the test order."
                )

            conn.execute("""
                INSERT INTO test_results (
                    lab_test_id,
                    result_value,
                    unit,
                    reference_range,
                    result_date,
                    is_published,
                    notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)

                ON CONFLICT (lab_test_id)
                DO UPDATE SET
                    result_value = EXCLUDED.result_value,
                    unit = EXCLUDED.unit,
                    reference_range = EXCLUDED.reference_range,
                    result_date = EXCLUDED.result_date,
                    is_published = EXCLUDED.is_published,
                    notes = EXCLUDED.notes
            """, (
                lab_test_id,
                result_value,
                unit,
                reference_range,
                result_date,
                is_published,
                notes
            ))

            conn.execute("""
                UPDATE lab_tests
                SET status = 'completed'
                WHERE lab_test_id = %s
            """, (lab_test_id,))

    if request.method == "POST":

        flash("Laboratory result saved successfully!")

        return redirect(url_for(
            "doctor_medical_record",
            appointment_id=lab_test["appointment_id"]
        ))

    return render_template(
        "test_result_form.html",
        lab_test=lab_test,
        result=result
    )
    # ============================================================
# 15. DOCTOR ACCESS TO PATIENT HISTORY
# ============================================================

@app.route("/doctor/patients/<int:patient_id>/history")
@roles_required("doctor")
def doctor_patient_history(patient_id):

    with db() as conn:

        patient = one(conn, """
            SELECT p.*
            FROM patients p
            WHERE p.patient_id = %s

              AND EXISTS (
                  SELECT 1
                  FROM appointments a
                  WHERE a.patient_id = p.patient_id
                    AND a.doctor_id = %s
              )
        """, (
            patient_id,
            current_user.doctor_id
        ))

        if not patient:
            abort(404)

        records = get_medical_history(
            conn,
            patient_id,
            include_tests=True
        )

    return render_template(
        "patient_history.html",
        patient=patient,
        records=records
    )


# ============================================================
# 16. ADMIN PATIENT MANAGEMENT
# ============================================================

def has_future_appointments(conn, entity, entity_id):

    if entity not in ("patient", "doctor"):
        raise ValueError("Invalid entity")

    return one(conn, f"""
        SELECT appointment_id
        FROM appointments
        WHERE {entity}_id = %s
          AND status = 'scheduled'
          AND appointment_date >= clock_timestamp()
        LIMIT 1
    """, (entity_id,)) is not None


@app.route("/admin/patients", methods=["GET", "POST"])
@roles_required("admin")
def admin_patients():

    if request.method == "POST":

        action = request.form.get("action", "")

        patient_id = positive_id(
            request.form.get("patient_id")
        )

        with db(write=True) as conn:

            patient = one(conn, """
                SELECT *
                FROM patients
                WHERE patient_id = %s
            """, (patient_id,))

            if not patient:
                abort(404)

            if action == "update":

                first_name = form_text(
                    "first_name", True, 50
                )

                last_name = form_text(
                    "last_name", True, 50
                )

                phone = form_text("phone", False, 20)
                email = form_text("email", False, 100)
                address = form_text("address")

                birth_date = patient["date_of_birth"]
                gender = patient["gender"]

                if "date_of_birth" in request.form:
                    birth_date = form_date("date_of_birth")

                if birth_date > now_tr().date():
                    raise FormError("Invalid date of birth.")

                if "gender" in request.form:
                    gender = form_text("gender", False, 20)

                    if gender not in (
                        None, "male", "female", "other"
                    ):
                        raise FormError("Invalid gender.")

                conn.execute("""
                    UPDATE patients
                    SET
                        first_name = %s,
                        last_name = %s,
                        phone = %s,
                        email = %s,
                        address = %s,
                        date_of_birth = %s,
                        gender = %s
                    WHERE patient_id = %s
                """, (
                    first_name,
                    last_name,
                    phone,
                    email,
                    address,
                    birth_date,
                    gender,
                    patient_id
                ))

            elif action == "toggle_status":

                if (
                    patient["is_active"]
                    and has_future_appointments(
                        conn, "patient", patient_id
                    )
                ):
                    raise FormError(
                        "Patient has future appointments "
                        "and cannot be deactivated."
                    )

                conn.execute("""
                    UPDATE patients
                    SET is_active = %s
                    WHERE patient_id = %s
                """, (
                    not patient["is_active"],
                    patient_id
                ))

            elif action == "link_account":

                if request.form.get(
                    "identity_verified"
                ) not in ("yes", "true", "on", "1"):

                    raise FormError(
                        "Patient identity must be verified first."
                    )

                existing = one(conn, """
                    SELECT user_id
                    FROM users
                    WHERE patient_id = %s
                """, (patient_id,))

                if existing:
                    raise FormError(
                        "This patient already has an account."
                    )

                username = form_text(
                    "username", True, 50
                )

                password_hash = hash_password(
                    request.form.get("password", "")
                )

                conn.execute("""
                    INSERT INTO users (
                        username,
                        password_hash,
                        role,
                        patient_id
                    )
                    VALUES (%s, %s, 'patient', %s)
                """, (
                    username,
                    password_hash,
                    patient_id
                ))

            else:
                abort(400)

        flash("Patient operation completed successfully.")

        return redirect(url_for("admin_patients"))

    with db() as conn:

        patients = rows(conn, """
            SELECT
                p.*,
                u.user_id,
                u.username,
                u.is_active AS account_active
            FROM patients p
            LEFT JOIN users u
                ON p.patient_id = u.patient_id
            ORDER BY p.patient_id
        """)

        edit_id = optional_id(
            request.args.get("edit")
        )

        edit_patient = None

        if edit_id:

            edit_patient = one(conn, """
                SELECT
                    p.*,
                    u.user_id,
                    u.username,
                    u.is_active AS account_active
                FROM patients p
                LEFT JOIN users u
                    ON p.patient_id = u.patient_id
                WHERE p.patient_id = %s
            """, (edit_id,))

            if not edit_patient:
                abort(404)

    return render_template(
        "admin_patients.html",
        patients=patients,
        edit_patient=edit_patient
    )


# ============================================================
# 17. ADMIN DOCTOR AND ACCOUNT MANAGEMENT
# ============================================================

@app.route("/admin/doctors", methods=["GET", "POST"])
@roles_required("admin")
def admin_doctors():

    if request.method == "POST":

        action = request.form.get("action", "")

        with db(write=True) as conn:

            if action in ("create", "update"):

                first_name = form_text(
                    "first_name", True, 50
                )

                last_name = form_text(
                    "last_name", True, 50
                )

                specialization = form_text(
                    "specialization", True, 100
                )

                email = form_text("email", True, 100)
                phone = form_text("phone", False, 20)

                department_id = positive_id(
                    request.form.get("department_id")
                )

                department = one(conn, """
                    SELECT department_id
                    FROM departments
                    WHERE department_id = %s
                """, (department_id,))

                if not department:
                    raise FormError("Department not found.")

                values = (
                    department_id,
                    first_name,
                    last_name,
                    specialization,
                    email,
                    phone
                )

                if action == "create":

                    username = form_text(
                        "username", True, 50
                    )

                    password_hash = hash_password(
                        request.form.get("password", "")
                    )

                    doctor = one(conn, """
                        INSERT INTO doctors (
                            department_id,
                            first_name,
                            last_name,
                            specialization,
                            email,
                            phone
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        RETURNING doctor_id
                    """, values)

                    conn.execute("""
                        INSERT INTO users (
                            username,
                            password_hash,
                            role,
                            doctor_id
                        )
                        VALUES (%s, %s, 'doctor', %s)
                    """, (
                        username,
                        password_hash,
                        doctor["doctor_id"]
                    ))

                else:

                    doctor_id = positive_id(
                        request.form.get("doctor_id")
                    )

                    updated = one(conn, """
                        UPDATE doctors
                        SET
                            department_id = %s,
                            first_name = %s,
                            last_name = %s,
                            specialization = %s,
                            email = %s,
                            phone = %s
                        WHERE doctor_id = %s
                        RETURNING doctor_id
                    """, (*values, doctor_id))

                    if not updated:
                        abort(404)

            else:

                doctor_id = positive_id(
                    request.form.get("doctor_id")
                )

                doctor = one(conn, """
                    SELECT *
                    FROM doctors
                    WHERE doctor_id = %s
                """, (doctor_id,))

                if not doctor:
                    abort(404)

                if action == "toggle_status":

                    new_status = not doctor["is_active"]

                    if (
                        not new_status
                        and has_future_appointments(
                            conn, "doctor", doctor_id
                        )
                    ):
                        raise FormError(
                            "Doctor has future appointments "
                            "and cannot be deactivated."
                        )

                    conn.execute("""
                        UPDATE doctors
                        SET is_active = %s
                        WHERE doctor_id = %s
                    """, (new_status, doctor_id))

                    conn.execute("""
                        UPDATE users
                        SET is_active = %s
                        WHERE doctor_id = %s
                          AND role = 'doctor'
                    """, (new_status, doctor_id))

                elif action == "reset_password":

                    password_hash = hash_password(
                        request.form.get("password", "")
                    )

                    updated = one(conn, """
                        UPDATE users
                        SET password_hash = %s
                        WHERE doctor_id = %s
                          AND role = 'doctor'
                        RETURNING user_id
                    """, (password_hash, doctor_id))

                    if not updated:
                        raise FormError(
                            "Doctor account not found."
                        )

                elif action == "toggle_account":

                    account = one(conn, """
                        SELECT user_id, is_active
                        FROM users
                        WHERE doctor_id = %s
                          AND role = 'doctor'
                    """, (doctor_id,))

                    if not account:
                        raise FormError(
                            "Doctor account not found."
                        )

                    new_status = not account["is_active"]

                    if new_status and not doctor["is_active"]:
                        raise FormError(
                            "An inactive doctor cannot "
                            "have an active login account."
                        )

                    conn.execute("""
                        UPDATE users
                        SET is_active = %s
                        WHERE user_id = %s
                    """, (
                        new_status,
                        account["user_id"]
                    ))

                elif action == "create_account":

                    existing = one(conn, """
                        SELECT user_id
                        FROM users
                        WHERE doctor_id = %s
                    """, (doctor_id,))

                    if existing:
                        raise FormError(
                            "Doctor already has an account."
                        )

                    username = form_text(
                        "username", True, 50
                    )

                    password_hash = hash_password(
                        request.form.get("password", "")
                    )

                    conn.execute("""
                        INSERT INTO users (
                            username,
                            password_hash,
                            role,
                            doctor_id,
                            is_active
                        )
                        VALUES (%s, %s, 'doctor', %s, %s)
                    """, (
                        username,
                        password_hash,
                        doctor_id,
                        doctor["is_active"]
                    ))

                else:
                    abort(400)

        flash("Doctor operation completed successfully.")

        return redirect(url_for("admin_doctors"))

    with db() as conn:

        departments = rows(conn, """
            SELECT *
            FROM departments
            ORDER BY department_name
        """)

        doctors = rows(conn, """
            SELECT
                d.*,
                dep.department_name,
                u.user_id,
                u.username,
                u.is_active AS account_active

            FROM doctors d

            JOIN departments dep
                ON d.department_id = dep.department_id

            LEFT JOIN users u
                ON d.doctor_id = u.doctor_id

            ORDER BY d.doctor_id
        """)

        edit_id = optional_id(
            request.args.get("edit")
        )

        edit_doctor = None

        if edit_id:

            edit_doctor = one(conn, """
                SELECT
                    d.*,
                    u.user_id,
                    u.username,
                    u.is_active AS account_active
                FROM doctors d
                LEFT JOIN users u
                    ON d.doctor_id = u.doctor_id
                WHERE d.doctor_id = %s
            """, (edit_id,))

            if not edit_doctor:
                abort(404)

    return render_template(
        "admin_doctors.html",
        doctors=doctors,
        departments=departments,
        edit_doctor=edit_doctor
    )
    # ============================================================
# 18. ADMIN DEPARTMENT MANAGEMENT
# ============================================================

@app.route(
    "/admin/departments",
    methods=["GET", "POST"]
)
@roles_required("admin")
def admin_departments():

    if request.method == "POST":

        action = request.form.get("action", "")

        with db(write=True) as conn:

            if action in ("create", "update"):

                department_name = form_text(
                    "department_name", True, 100
                )

                location = form_text(
                    "location", False, 100
                )

                phone = form_text("phone", False, 20)

                if action == "create":

                    conn.execute("""
                        INSERT INTO departments (
                            department_name,
                            location,
                            phone
                        )
                        VALUES (%s, %s, %s)
                    """, (
                        department_name,
                        location,
                        phone
                    ))

                else:

                    department_id = positive_id(
                        request.form.get("department_id")
                    )

                    updated = one(conn, """
                        UPDATE departments
                        SET
                            department_name = %s,
                            location = %s,
                            phone = %s
                        WHERE department_id = %s
                        RETURNING department_id
                    """, (
                        department_name,
                        location,
                        phone,
                        department_id
                    ))

                    if not updated:
                        abort(404)

            elif action == "delete":

                department_id = positive_id(
                    request.form.get("department_id")
                )

                assigned_doctor = one(conn, """
                    SELECT doctor_id
                    FROM doctors
                    WHERE department_id = %s
                    LIMIT 1
                """, (department_id,))

                if assigned_doctor:
                    raise FormError(
                        "Department cannot be deleted "
                        "while doctors are assigned to it."
                    )

                deleted = one(conn, """
                    DELETE FROM departments
                    WHERE department_id = %s
                    RETURNING department_id
                """, (department_id,))

                if not deleted:
                    abort(404)

            else:
                abort(400)

        flash("Department operation completed successfully.")

        return redirect(url_for("admin_departments"))

    with db() as conn:

        departments = rows(conn, """
            SELECT
                dep.*,
                COUNT(d.doctor_id) AS doctor_count

            FROM departments dep

            LEFT JOIN doctors d
                ON dep.department_id = d.department_id

            GROUP BY dep.department_id

            ORDER BY dep.department_name
        """)

        edit_id = optional_id(
            request.args.get("edit")
        )

        edit_department = None

        if edit_id:

            edit_department = one(conn, """
                SELECT *
                FROM departments
                WHERE department_id = %s
            """, (edit_id,))

            if not edit_department:
                abort(404)

    return render_template(
        "admin_departments.html",
        departments=departments,
        edit_department=edit_department
    )


# ============================================================
# 19. ADMIN APPOINTMENT MANAGEMENT
# ============================================================

@app.route("/admin/appointments")
@roles_required("admin")
def admin_appointments():

    groups = get_appointment_groups("admin")

    return render_template(
        "admin_appointments.html",
        **groups
    )


@app.route(
    "/admin/appointments/<int:appointment_id>/attended",
    methods=["POST"]
)
@roles_required("admin")
def admin_mark_attended(appointment_id):

    return update_attendance(
        appointment_id, "admin"
    )


@app.route(
    "/admin/appointments/<int:appointment_id>/cancel",
    methods=["POST"]
)
@roles_required("admin")
def admin_cancel_appointment(appointment_id):

    return cancel_appointment(
        appointment_id, "admin"
    )


# ============================================================
# 20. AUTOMATIC NO-SHOW SYSTEM
# ============================================================

def mark_overdue_appointments():

    with db(write=True) as conn:

        cursor = conn.execute("""
            UPDATE appointments

            SET attendance_status = 'no_show'

            WHERE status = 'scheduled'
              AND attendance_status = 'pending'

              AND (
                  appointment_date
                  AT TIME ZONE 'Europe/Istanbul'
              )::date <= (

                  (
                      clock_timestamp()
                      AT TIME ZONE 'Europe/Istanbul'
                  ) - INTERVAL '20 hours'

              )::date
        """)

        return cursor.rowcount


def attendance_worker():

    print(
        "Automatic attendance worker started.",
        flush=True
    )

    while True:

        try:

            updated = mark_overdue_appointments()

            if updated:

                print(
                    f"Automatically marked {updated} "
                    f"appointments as no_show.",
                    flush=True
                )

        except Exception:

            app.logger.exception(
                "Automatic attendance update failed."
            )

        time.sleep(10)


# ============================================================
# 21. APPLICATION ENTRY POINT
# ============================================================

if __name__ == "__main__":

    if sys.argv[1:] == ["attendance-worker"]:

        attendance_worker()

    else:

        app.run(
            host="0.0.0.0",
            port=5000,
            debug=False
        )
        