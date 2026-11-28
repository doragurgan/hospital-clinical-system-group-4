-- HOSPITAL CLINICAL INFORMATION SYSTEM
-- GROUP 4 - DATABASE SCHEMA
-- PostgreSQL 17

-- 1. DEPARTMENTS

CREATE TABLE departments (
    department_id SERIAL PRIMARY KEY,
    department_name VARCHAR(100) NOT NULL UNIQUE,
    location VARCHAR(100),
    phone VARCHAR(20)
);

-- 2. PATIENTS

CREATE TABLE patients (
    patient_id SERIAL PRIMARY KEY,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    date_of_birth DATE NOT NULL,
    gender VARCHAR(20),
    phone VARCHAR(20),
    email VARCHAR(100),
    address TEXT,
    registration_date DATE NOT NULL DEFAULT CURRENT_DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- 3. DOCTORS

CREATE TABLE doctors (
    doctor_id SERIAL PRIMARY KEY,
    department_id INT NOT NULL
        REFERENCES departments(department_id)
        ON DELETE RESTRICT,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    specialization VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    phone VARCHAR(20),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- 4. USERS

CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL,
    patient_id INT UNIQUE
        REFERENCES patients(patient_id)
        ON DELETE RESTRICT,
    doctor_id INT UNIQUE
        REFERENCES doctors(doctor_id)
        ON DELETE RESTRICT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_user_role CHECK (
        (role = 'admin'
         AND patient_id IS NULL
         AND doctor_id IS NULL)
        OR
        (role = 'patient'
         AND patient_id IS NOT NULL
         AND doctor_id IS NULL)
        OR
        (role = 'doctor'
         AND doctor_id IS NOT NULL
         AND patient_id IS NULL)
    )
);

-- 5. APPOINTMENTS

CREATE TABLE appointments (
    appointment_id SERIAL PRIMARY KEY,

    patient_id INT NOT NULL
        REFERENCES patients(patient_id)
        ON DELETE RESTRICT,

    doctor_id INT NOT NULL
        REFERENCES doctors(doctor_id)
        ON DELETE RESTRICT,

    appointment_date TIMESTAMPTZ NOT NULL,
    department_name_snapshot VARCHAR(100) NOT NULL,
    reason TEXT,

    status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    attendance_status VARCHAR(20) NOT NULL DEFAULT 'pending',

    reschedule_count SMALLINT NOT NULL DEFAULT 0,

    cancellation_reason TEXT,
    cancelled_at TIMESTAMPTZ,

    cancelled_by_user_id INT
        REFERENCES users(user_id)
        ON DELETE RESTRICT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_doctor_appointment
        UNIQUE (doctor_id, appointment_date),

    CONSTRAINT uq_patient_appointment
        UNIQUE (patient_id, appointment_date),

    CONSTRAINT chk_appointment_status
        CHECK (status IN ('scheduled', 'cancelled')),

    CONSTRAINT chk_attendance_status
        CHECK (attendance_status IN
            ('pending', 'attended', 'no_show')),

    CONSTRAINT chk_reschedule_count
        CHECK (reschedule_count BETWEEN 0 AND 2),

    CONSTRAINT chk_appointment_time
        CHECK (
            EXTRACT(MINUTE FROM
                (appointment_date AT TIME ZONE 'Europe/Istanbul'))
                IN (0, 30)
            AND
            EXTRACT(SECOND FROM
                (appointment_date AT TIME ZONE 'Europe/Istanbul'))
                = 0
        ),

    CONSTRAINT chk_cancellation
        CHECK (
            (
                status = 'scheduled'
                AND cancelled_at IS NULL
                AND cancelled_by_user_id IS NULL
                AND cancellation_reason IS NULL
            )
            OR
            (
                status = 'cancelled'
                AND cancelled_at IS NOT NULL
                AND cancelled_by_user_id IS NOT NULL
            )
        )
);

-- 6. MEDICAL_RECORDS

CREATE TABLE medical_records (
    record_id SERIAL PRIMARY KEY,

    appointment_id INT NOT NULL UNIQUE
        REFERENCES appointments(appointment_id)
        ON DELETE RESTRICT,

    diagnosis TEXT,
    symptoms TEXT,
    treatment_notes TEXT,
    record_date DATE NOT NULL DEFAULT CURRENT_DATE
);

-- 7. PRESCRIPTIONS

CREATE TABLE prescriptions (
    prescription_id SERIAL PRIMARY KEY,

    record_id INT NOT NULL
        REFERENCES medical_records(record_id)
        ON DELETE RESTRICT,

    medication_name VARCHAR(150) NOT NULL,
    dosage VARCHAR(100) NOT NULL,
    frequency VARCHAR(100),
    duration_days INT CHECK (duration_days > 0),
    instructions TEXT,
    prescribed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 8. LAB_TESTS

CREATE TABLE lab_tests (
    lab_test_id SERIAL PRIMARY KEY,

    record_id INT NOT NULL
        REFERENCES medical_records(record_id)
        ON DELETE RESTRICT,

    test_name VARCHAR(150) NOT NULL,
    ordered_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(20) NOT NULL DEFAULT 'requested',

    CONSTRAINT chk_lab_test_status
        CHECK (status IN
            ('requested', 'in_progress', 'completed'))
);

-- 9. TEST_RESULTS

CREATE TABLE test_results (
    result_id SERIAL PRIMARY KEY,

    lab_test_id INT NOT NULL UNIQUE
        REFERENCES lab_tests(lab_test_id)
        ON DELETE RESTRICT,

    result_value VARCHAR(100) NOT NULL,
    unit VARCHAR(50),
    reference_range VARCHAR(100),
    result_date DATE NOT NULL DEFAULT CURRENT_DATE,
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT
);

-- PROTECT APPOINTMENT AND MEDICAL HISTORY
-- Prevent physical deletion of historical records.

CREATE OR REPLACE FUNCTION prevent_history_deletion()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION
        'Physical deletion is not allowed for table %',
        TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER protect_appointments
BEFORE DELETE ON appointments
FOR EACH ROW
EXECUTE FUNCTION prevent_history_deletion();

CREATE TRIGGER protect_medical_records
BEFORE DELETE ON medical_records
FOR EACH ROW
EXECUTE FUNCTION prevent_history_deletion();

CREATE TRIGGER protect_prescriptions
BEFORE DELETE ON prescriptions
FOR EACH ROW
EXECUTE FUNCTION prevent_history_deletion();

CREATE TRIGGER protect_lab_tests
BEFORE DELETE ON lab_tests
FOR EACH ROW
EXECUTE FUNCTION prevent_history_deletion();

CREATE TRIGGER protect_test_results
BEFORE DELETE ON test_results
FOR EACH ROW
EXECUTE FUNCTION prevent_history_deletion();