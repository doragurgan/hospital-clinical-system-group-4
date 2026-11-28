-- HOSPITAL CLINICAL INFORMATION SYSTEM
-- GROUP 4 - SQL QUERIES
-- PostgreSQL 17


-- QUERY 1: PATIENT EXAMINATION HISTORY
-- JOIN: Display attended appointments with diagnoses.

SELECT
    a.appointment_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    CONCAT(d.first_name, ' ', d.last_name) AS doctor_name,
    a.department_name_snapshot AS department,
    TO_CHAR(
        a.appointment_date AT TIME ZONE 'Europe/Istanbul',
        'DD.MM.YYYY HH24:MI'
    ) AS examination_date,
    mr.diagnosis
FROM appointments a
INNER JOIN patients p
    ON a.patient_id = p.patient_id
INNER JOIN doctors d
    ON a.doctor_id = d.doctor_id
INNER JOIN medical_records mr
    ON a.appointment_id = mr.appointment_id
WHERE a.attendance_status = 'attended'
ORDER BY a.appointment_date ASC;


-- QUERY 2: LABORATORY RESULT PUBLICATION ANALYSIS
-- GROUP BY + ORDER BY: Analyze results by department.

SELECT
    a.department_name_snapshot AS department,
    COUNT(lt.lab_test_id) AS total_lab_tests,
    COUNT(tr.result_id) FILTER (
        WHERE tr.is_published = TRUE
    ) AS published_results,
    COUNT(tr.result_id) FILTER (
        WHERE tr.is_published = FALSE
    ) AS unpublished_results
FROM appointments a
INNER JOIN medical_records mr
    ON a.appointment_id = mr.appointment_id
INNER JOIN lab_tests lt
    ON mr.record_id = lt.record_id
LEFT JOIN test_results tr
    ON lt.lab_test_id = tr.lab_test_id
GROUP BY a.department_name_snapshot
ORDER BY total_lab_tests DESC, department ASC;


-- QUERY 3: PATIENTS WITH UNPUBLISHED LAB RESULTS
-- SUBQUERY: Identify patients with unpublished results.

SELECT DISTINCT
    p.patient_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    a.department_name_snapshot AS department,
    TO_CHAR(
        a.appointment_date AT TIME ZONE 'Europe/Istanbul',
        'DD.MM.YYYY HH24:MI'
    ) AS appointment_date
FROM patients p
INNER JOIN appointments a
    ON p.patient_id = a.patient_id
INNER JOIN medical_records mr
    ON a.appointment_id = mr.appointment_id
WHERE EXISTS (
    SELECT 1
    FROM lab_tests lt
    INNER JOIN test_results tr
        ON lt.lab_test_id = tr.lab_test_id
    WHERE lt.record_id = mr.record_id
      AND tr.is_published = FALSE
)
ORDER BY p.patient_id;