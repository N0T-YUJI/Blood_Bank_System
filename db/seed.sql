PRAGMA foreign_keys = ON;

BEGIN;

INSERT INTO donors (name, age, weight, blood_type, phone, last_donation_date) VALUES
 ('Ahmed Hassan', 28, 82.0, 'O+', '01000000001', date('now','localtime','-10 days')),
 ('Sara Ali', 24, 60.5, 'A+', '01000000002', date('now','localtime','-5 days')),
 ('Omar Khaled', 35, 90.0, 'O-', '01000000003', date('now','localtime','-8 days')),
 ('Mona Ibrahim', 31, 65.0, 'B+', '01000000004', date('now','localtime','-14 days')),
 ('Youssef Nabil', 42, 78.0, 'AB+', '01000000005', date('now','localtime','-12 days')),
 ('Laila Mostafa', 29, 58.0, 'A-', '01000000006', date('now','localtime','-3 days')),
 ('Khaled Samir', 33, 85.0, 'O+', '01000000007', date('now','localtime','-20 days')),
 ('Nour Adel', 27, 62.0, 'O+', '01000000008', date('now','localtime','-30 days')),
 ('Hana Fathy', 26, 59.0, 'A+', '01000000009', date('now','localtime','-33 days')),
 ('Tamer Wael', 38, 88.0, 'A+', '01000000010', date('now','localtime','-15 days')),
 ('Dina Magdy', 30, 61.0, 'A+', '01000000011', date('now','localtime','-40 days')),
 ('Ali Reda', 45, 92.0, 'O+', '01000000012', date('now','localtime','-36 days')),
 ('Rana Essam', 25, 57.0, 'O+', '01000000013', date('now','localtime','-35 days')),
 ('Karim Hosny', 40, 80.0, 'O+', '01000000014', date('now','localtime','-120 days')),
 ('Mariam Salah', 22, 55.0, 'A+', '01000000015', NULL);

INSERT INTO blood_requests (hospital_name, blood_type, units_needed, units_fulfilled, request_date, status) VALUES
 ('Cairo University Hospital', 'O+', 2, 0, date('now','localtime'), 'PENDING'),
 ('Ain Shams Hospital', 'A+', 3, 1, date('now','localtime','-2 days'), 'PARTIAL'),
 ('Dar El Fouad Hospital', 'B+', 1, 1, date('now','localtime','-5 days'), 'FULFILLED');

INSERT INTO blood_units (donor_id, blood_type, collection_date, expiry_date, status, request_id) VALUES
 (1, 'O+', date('now','localtime','-10 days'), date('now','localtime','+25 days'), 'AVAILABLE', NULL),
 (2, 'A+', date('now','localtime','-5 days'), date('now','localtime','+30 days'), 'AVAILABLE', NULL),
 (3, 'O-', date('now','localtime','-8 days'), date('now','localtime','+27 days'), 'AVAILABLE', NULL),
 (5, 'AB+', date('now','localtime','-12 days'), date('now','localtime','+23 days'), 'AVAILABLE', NULL),
 (6, 'A-', date('now','localtime','-3 days'), date('now','localtime','+32 days'), 'AVAILABLE', NULL),
 (7, 'O+', date('now','localtime','-20 days'), date('now','localtime','+15 days'), 'AVAILABLE', NULL),
 (8, 'O+', date('now','localtime','-30 days'), date('now','localtime','+5 days'), 'AVAILABLE', NULL),
 (9, 'A+', date('now','localtime','-33 days'), date('now','localtime','+2 days'), 'AVAILABLE', NULL),
 (4, 'B+', date('now','localtime','-14 days'), date('now','localtime','+21 days'), 'ISSUED', 3),
 (10, 'A+', date('now','localtime','-15 days'), date('now','localtime','+20 days'), 'ISSUED', 2),
 (11, 'A+', date('now','localtime','-40 days'), date('now','localtime','-5 days'), 'EXPIRED', NULL),
 (12, 'O+', date('now','localtime','-36 days'), date('now','localtime','-1 days'), 'EXPIRED', NULL),
 (13, 'O+', date('now','localtime','-35 days'), date('now','localtime'), 'EXPIRED', NULL),
 (14, 'O+', date('now','localtime','-120 days'), date('now','localtime','-85 days'), 'EXPIRED', NULL);

COMMIT;
