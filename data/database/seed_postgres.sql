INSERT INTO Blood_Types (type_id, type_name) VALUES
    (1, 'A+'),
    (2, 'A-'),
    (3, 'B+'),
    (4, 'B-'),
    (5, 'AB+'),
    (6, 'AB-'),
    (7, 'O+'),
    (8, 'O-')
ON CONFLICT (type_id) DO NOTHING;

SELECT setval(
    pg_get_serial_sequence('blood_types', 'type_id'),
    (SELECT MAX(type_id) FROM Blood_Types),
    true
);
