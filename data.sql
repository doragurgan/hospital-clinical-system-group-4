-- HOSPITAL CLINICAL INFORMATION SYSTEM
-- GROUP 4 - SAMPLE DATA
-- PostgreSQL 17
-- All patients and medical records are fictional.

BEGIN;

SET TIME ZONE 'Europe/Istanbul';

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. DEPARTMENTS

INSERT INTO departments
(department_id, department_name, location, phone)
VALUES
(1, 'Cardiology', 'Floor 1', '0312-000-0101'),
(2, 'Neurology', 'Floor 2', '0312-000-0102'),
(3, 'Orthopedics', 'Floor 3', '0312-000-0103'),
(4, 'Internal Medicine', 'Floor 4', '0312-000-0104');


-- 2. PATIENTS

INSERT INTO patients
(patient_id, first_name, last_name, date_of_birth,
 gender, phone, email, address)
VALUES
(1, 'Kerem', 'Sahin', '1998-06-12',
 'male', '0500-000-0001',
 'kerem@example.com', 'Demo Address 1'),

(2, 'Buse', 'Gunes', '2001-04-22',
 'female', '0500-000-0002',
 'buse@example.com', 'Demo Address 2'),

(3, 'Emre', 'Kocak', '1975-09-15',
 'male', '0500-000-0003',
 'emre@example.com', 'Demo Address 3'),

(4, 'Melis', 'Aydin', '1995-01-08',
 'female', '0500-000-0004',
 'melis@example.com', 'Demo Address 4'),

(5, 'Zeynep', 'Arslan', '1988-11-20',
 'female', '0500-000-0005',
 'zeynep@example.com', 'Demo Address 5'),

(6, 'Can', 'Eren', '2000-07-14',
 'male', '0500-000-0006',
 'can@example.com', 'Demo Address 6');


-- 3. DOCTORS

INSERT INTO doctors
(doctor_id, department_id, first_name, last_name,
 specialization, email, phone)
VALUES
(1, 1, 'Selin', 'Acar',
 'Cardiology', 'selin@hospital.example', '0312-000-0201'),

(2, 2, 'Burak', 'Koc',
 'Neurology', 'burak@hospital.example', '0312-000-0202'),

(3, 3, 'Derya', 'Akin',
 'Orthopedics', 'derya@hospital.example', '0312-000-0203'),

(4, 4, 'Ece', 'Kilic',
 'Internal Medicine', 'ece@hospital.example', '0312-000-0204');


-- 4. USERS
-- Test accounts use bcrypt password hashes.
-- Demo password: HospitalDemo2026!

WITH demo_password AS (
    SELECT crypt(
        'HospitalDemo2026!',
        gen_salt('bf', 12)
    ) AS password_hash
)
INSERT INTO users
(user_id, username, password_hash, role,
 patient_id, doctor_id)
SELECT
    u.user_id,
    u.username,
    p.password_hash,
    u.role,
    u.patient_id,
    u.doctor_id
FROM (
    VALUES
    (1, 'admin01',   'admin',   NULL, NULL),
    (2, 'doctor01',  'doctor',  NULL, 1),
    (3, 'doctor02',  'doctor',  NULL, 2),
    (4, 'doctor03',  'doctor',  NULL, 3),
    (5, 'doctor04',  'doctor',  NULL, 4),
    (6, 'patient01', 'patient', 1,    NULL),
    (7, 'patient02', 'patient', 2,    NULL),
    (8, 'patient03', 'patient', 3,    NULL)
) AS u(user_id, username, role, patient_id, doctor_id)
CROSS JOIN demo_password p;


-- 5. APPOINTMENTS
-- Past, future, cancelled and no-show examples.

INSERT INTO appointments
(appointment_id, patient_id, doctor_id,
 appointment_date, department_name_snapshot,
 reason, status, attendance_status, reschedule_count)
VALUES

(1, 1, 1, '2026-11-10 09:00:00+03',
 'Cardiology', 'Routine heart examination',
 'scheduled', 'attended', 0),

(2, 2, 2, '2026-11-11 10:30:00+03',
 'Neurology', 'Headache examination',
 'scheduled', 'attended', 0),

(3, 3, 3, '2026-11-12 14:00:00+03',
 'Orthopedics', 'Knee pain',
 'scheduled', 'attended', 0),

(4, 4, 4, '2026-11-13 11:00:00+03',
 'Internal Medicine', 'General examination',
 'scheduled', 'attended', 0),

(5, 1, 2, '2026-12-02 09:00:00+03',
 'Neurology', 'Follow-up consultation',
 'scheduled', 'pending', 0),

(6, 2, 1, '2026-12-02 10:00:00+03',
 'Cardiology', 'Heart check-up',
 'scheduled', 'pending', 0),

(7, 3, 3, '2026-12-03 14:30:00+03',
 'Orthopedics', 'Follow-up examination',
 'scheduled', 'pending', 0),

(9, 5, 4, '2026-12-07 09:00:00+03',
 'Internal Medicine', 'Routine check-up',
 'scheduled', 'pending', 0),

(10, 2, 3, '2026-11-19 15:30:00+03',
 'Orthopedics', 'Joint pain',
 'scheduled', 'no_show', 0),

(11, 6, 2, '2026-12-08 15:00:00+03',
 'Neurology', 'Neurological consultation',
 'scheduled', 'pending', 0),

(12, 1, 4, '2026-12-09 09:30:00+03',
 'Internal Medicine', 'General follow-up',
 'scheduled', 'pending', 1);


-- Cancelled appointment
-- The time remains reserved.

INSERT INTO appointments
(appointment_id, patient_id, doctor_id,
 appointment_date, department_name_snapshot,
 reason, status, attendance_status,
 cancellation_reason, cancelled_at,
 cancelled_by_user_id)
VALUES
(8, 4, 1, '2026-12-04 13:00:00+03',
 'Cardiology', 'Cardiology consultation',
 'cancelled', 'pending',
 'Doctor schedule change',
 '2026-11-23 09:00:00+03', 1);


-- 6. MEDICAL_RECORDS

INSERT INTO medical_records
(record_id, appointment_id, diagnosis,
 symptoms, treatment_notes, record_date)
VALUES
(1, 1, 'Routine cardiac examination',
 'Occasional fatigue',
 'Routine monitoring recommended', '2026-11-10'),

(2, 2, 'Tension-type headache',
 'Frequent headaches',
 'Follow-up examination recommended', '2026-11-11'),

(3, 3, 'Mild knee strain',
 'Knee discomfort',
 'Rest and follow-up recommended', '2026-11-12'),

(4, 4, 'Routine general examination',
 'General tiredness',
 'Laboratory evaluation requested', '2026-11-13');


-- 7. PRESCRIPTIONS
-- Medication names are fictional sample values.

INSERT INTO prescriptions
(prescription_id, record_id, medication_name,
 dosage, frequency, duration_days,
 instructions, prescribed_at)
VALUES
(1, 1, 'Sample Medication A',
 '1 tablet', 'Once daily', 7,
 'Demo prescription only',
 '2026-11-10 09:30:00+03'),

(2, 2, 'Sample Medication B',
 '1 tablet', 'Twice daily', 5,
 'Demo prescription only',
 '2026-11-11 11:00:00+03'),

(3, 3, 'Sample Medication C',
 '1 tablet', 'Once daily', 5,
 'Demo prescription only',
 '2026-11-12 14:30:00+03'),

(4, 4, 'Sample Medication D',
 '1 tablet', 'Once daily', 7,
 'Demo prescription only',
 '2026-11-13 11:30:00+03');


-- 8. LAB_TESTS

INSERT INTO lab_tests
(lab_test_id, record_id, test_name, ordered_at, status)
VALUES
(1, 1, 'Complete Blood Count',
 '2026-11-10 09:30:00+03', 'completed'),

(2, 2, 'Blood Glucose',
 '2026-11-11 11:00:00+03', 'completed'),

(3, 3, 'Vitamin D',
 '2026-11-12 14:30:00+03', 'completed'),

(4, 4, 'Cholesterol Test',
 '2026-11-13 11:30:00+03', 'completed'),

(5, 4, 'Urinalysis',
 '2026-11-13 11:30:00+03', 'completed');


-- 9. TEST_RESULTS
-- All results are fictional demonstration values.

INSERT INTO test_results
(result_id, lab_test_id, result_value,
 unit, reference_range, result_date,
 is_published, notes)
VALUES
(1, 1, '13.8', 'g/dL',
 '12.0-16.0', '2026-11-10',
 TRUE, 'Demo result'),

(2, 2, '92', 'mg/dL',
 '70-100', '2026-11-11',
 TRUE, 'Demo result'),

(3, 3, '24', 'ng/mL',
 '20-50', '2026-11-12',
 TRUE, 'Demo result'),

(4, 4, '185', 'mg/dL',
 'Below 200', '2026-11-13',
 FALSE, 'Not published yet'),

(5, 5, 'Normal', NULL,
 'Normal', '2026-11-13',
 FALSE, 'Not published yet');


-- RESET ID SEQUENCES

SELECT setval('departments_department_id_seq', 4);
SELECT setval('patients_patient_id_seq', 6);
SELECT setval('doctors_doctor_id_seq', 4);
SELECT setval('users_user_id_seq', 8);
SELECT setval('appointments_appointment_id_seq', 12);
SELECT setval('medical_records_record_id_seq', 4);
SELECT setval('prescriptions_prescription_id_seq', 4);
SELECT setval('lab_tests_lab_test_id_seq', 5);
SELECT setval('test_results_result_id_seq', 5);

COMMIT;