PRAGMA foreign_keys = ON;

CREATE TABLE Banks (
    bank_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_name TEXT NOT NULL,
    city TEXT NOT NULL,
    address TEXT,
    phone TEXT,
    latitude REAL,
    longitude REAL
);

CREATE TABLE Hospitals (
    hospital_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_name TEXT NOT NULL,
    city TEXT NOT NULL,
    address TEXT,
    phone TEXT,
    latitude REAL,
    longitude REAL
);

CREATE TABLE Blood_Types (
    type_id INTEGER PRIMARY KEY AUTOINCREMENT,
    type_name TEXT NOT NULL UNIQUE
);

CREATE TABLE Donors (
    donor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    donor_name TEXT NOT NULL,
    phone TEXT,
    type_id INTEGER,
    last_donation_date TEXT,
    FOREIGN KEY (type_id) REFERENCES Blood_Types(type_id)
);

CREATE TABLE Users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,

    bank_id INTEGER,
    hospital_id INTEGER,

    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,

    role TEXT NOT NULL,

    account_status TEXT NOT NULL DEFAULT 'Pending',

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (bank_id)
        REFERENCES Banks(bank_id),

    FOREIGN KEY (hospital_id)
        REFERENCES Hospitals(hospital_id),

    CHECK (
        role IN (
            'Bank_Staff',
            'Hospital_Staff',
            'System_Admin'
        )
    ),

    CHECK (
        (role = 'Bank_Staff'
         AND bank_id IS NOT NULL
         AND hospital_id IS NULL)

        OR

        (role = 'Hospital_Staff'
         AND bank_id IS NULL
         AND hospital_id IS NOT NULL)

        OR

        (role = 'System_Admin'
         AND bank_id IS NULL
         AND hospital_id IS NULL)
    ),

    CHECK (
        account_status IN (
            'Pending',
            'Approved',
            'Rejected'
        )
    ),

    CHECK (
        role != 'System_Admin'
        OR account_status = 'Approved'
    )
);

CREATE TABLE Bank_Stock (
    bank_id INTEGER NOT NULL,
    type_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,

    PRIMARY KEY (bank_id, type_id),

    FOREIGN KEY (bank_id)
        REFERENCES Banks(bank_id),

    FOREIGN KEY (type_id)
        REFERENCES Blood_Types(type_id),

    CHECK (quantity >= 0)
);

CREATE TABLE Hospital_Stock (
    hospital_id INTEGER NOT NULL,
    type_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,

    PRIMARY KEY (hospital_id, type_id),

    FOREIGN KEY (hospital_id)
        REFERENCES Hospitals(hospital_id),

    FOREIGN KEY (type_id)
        REFERENCES Blood_Types(type_id),

    CHECK (quantity >= 0)
);

CREATE TABLE Requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT,

    hospital_id INTEGER NOT NULL,
    type_id INTEGER NOT NULL,
    created_by INTEGER NOT NULL,

    accepted_by INTEGER,

    quantity INTEGER NOT NULL,
    urgency TEXT NOT NULL DEFAULT 'routine',
    contact_phone TEXT,
    notes TEXT,

    request_date DATETIME DEFAULT CURRENT_TIMESTAMP,

    status TEXT NOT NULL DEFAULT 'Pending',

    FOREIGN KEY (hospital_id)
        REFERENCES Hospitals(hospital_id),

    FOREIGN KEY (type_id)
        REFERENCES Blood_Types(type_id),

    FOREIGN KEY (created_by)
        REFERENCES Users(user_id),

    FOREIGN KEY (accepted_by)
        REFERENCES Banks(bank_id),

    CHECK (quantity > 0),
    CHECK (
        urgency IN (
            'routine',
            'urgent',
            'critical'
        )
    ),

    CHECK (
        status IN (
            'Pending',
            'Approved',
            'Fulfilled',
            'Cancelled'
        )
    ),

    CHECK (
        (status = 'Pending' AND accepted_by IS NULL)
        OR
        (status IN ('Approved', 'Fulfilled')
         AND accepted_by IS NOT NULL)
        OR
        status = 'Cancelled'
    )
);

CREATE INDEX idx_requests_hospital_date
    ON Requests (hospital_id, request_date);

CREATE INDEX idx_requests_status_date
    ON Requests (status, request_date);

CREATE TABLE Transfers (
    transfer_id INTEGER PRIMARY KEY AUTOINCREMENT,

    request_id INTEGER UNIQUE,

    from_bank INTEGER NOT NULL,
    to_bank INTEGER,
    to_hospital INTEGER,

    type_id INTEGER NOT NULL,
    created_by INTEGER NOT NULL,

    quantity INTEGER NOT NULL,

    status TEXT NOT NULL DEFAULT 'Pending',

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (request_id)
        REFERENCES Requests(request_id),

    FOREIGN KEY (from_bank)
        REFERENCES Banks(bank_id),

    FOREIGN KEY (to_bank)
        REFERENCES Banks(bank_id),

    FOREIGN KEY (to_hospital)
        REFERENCES Hospitals(hospital_id),

    FOREIGN KEY (type_id)
        REFERENCES Blood_Types(type_id),

    FOREIGN KEY (created_by)
        REFERENCES Users(user_id),

    CHECK (quantity > 0),

    CHECK (
        status IN (
            'Pending',
            'Approved',
            'Completed',
            'Cancelled',
            'Rejected'
        )
    )
);


INSERT INTO Banks (bank_name, city, address) VALUES
('National Blood Transfusion Center (NBTC)', 'Giza', '51 Wezaret El Zeraa St., Agouza'),
('Central Blood Bank, Cairo', 'Cairo', '29 El Galaa St., Ramses'),
('Regional Blood Transfusion Center, Dar El Salam', 'Cairo', '987 Corniche El Nil St., Old Cairo'),
('Kasr Al Ainy Hospitals Blood Bank', 'Cairo', NULL),
('Ain Shams University Hospitals Main Blood Bank', 'Cairo', NULL),
('Main Blood Bank, Zagazig', 'Zagazig', NULL),
('Zagazig University Hospital Blood Bank', 'Zagazig', NULL),
('Regional Blood Transfusion Center, Shebin El-Kom', 'Shebin El-Kom', 'Gamal Abdel Nasser St., next to Shebin El-Kom Teaching Hospital'),
('Regional Blood Transfusion Center, Alexandria', 'Alexandria', 'Dr. Abdel Kader Abu Okda Sq., Kom El Dikka'),
('Alexandria University Blood Bank', 'Alexandria', NULL),
('Regional Blood Transfusion Center, Mansoura', 'Mansoura', 'Sheikh Hosnein Sq.'),
('Mansoura University Hospitals Main Blood Bank', 'Mansoura', '60 El Gomhoureya St.'),
('Giza Centers', 'Giza', NULL),
('Dar elslam center', 'Cairo', NULL),
('alex centers', 'Alexandria', NULL),
('Damnhour Blood transfer', 'Damnhour', NULL),
('Mansoura Blood transfer', 'Mansoura', NULL),
('Tanta Blood transfer', 'Tanta', NULL),
('Zagazig Blood transfer', 'Zagazig', NULL),
('Banha Blood transfer', 'Banha', NULL),
('Shbin elkom Blood transfer', 'Shbin El-Kom', NULL),
('Ismalia Blood transfer', 'Ismailia', NULL),
('Minia Blood transfer', 'Minia', NULL),
('Sohag Blood transfer', 'Sohag', NULL),
('Bur saied Blood transfer', 'Port Said', NULL),
('Suez Blood transfer', 'Suez', NULL),
('Domuta Blood transfer', 'Damietta', NULL),
('Fayoum Blood transfer', 'Fayoum', NULL),
('Arreyish Blood transfer', 'Arish', NULL),
('waddy elgdeed Blood transfer', 'New Valley', NULL),
('Matrouh Blood transfer', 'Matrouh', NULL),
('Hurghada Blood transfer', 'Hurghada', NULL),
('Sharm elshiekh Blood transfer', 'Sharm El-Sheikh', NULL),
('Qina Blood transfer', 'Qena', NULL),
('Assuit Blood transfer', 'Assiut', NULL),
('Beni swief Blood transfer', 'Beni Suef', NULL);

INSERT INTO Hospitals (hospital_name, city, address) VALUES
('New Kasr Al Ainy Teaching Hospital', 'Cairo', '27 Nafezet Sheem El Shafaey St., Kasr Al Ainy'),
('Ain Shams University Demerdash Hospital', 'Cairo', '56 Ramsis St., Abbasia'),
('Abu El Reesh Japanese Children''s Hospital', 'Cairo', '1 Ali Ibrahim St., Sayeda Zeinab'),
('Children''s Cancer Hospital Egypt 57357', 'Cairo', '1 Seket Al-Emam St., El-Madbah El-Kadeem Yard, Sayeda Zeinab'),
('Ahmed Maher Teaching Hospital', 'Cairo', '341 Port Said St., Bab El Khalq'),
('Dar Al Fouad Hospital', 'Giza', '26th of July Axis, 6th of October City'),
('Imbaba General Hospital', 'Giza', '1 Ibn Khaldoun Sq., Imbaba'),
('Sheikh Zayed Specialized Hospital', 'Giza', 'Zone 1, Neighborhood 1, next to the Religious Institute, Sheikh Zayed City'),
('Zagazig University Hospitals', 'Zagazig', 'Kolyet El Tib St., Shaibet El Nakareyah'),
('Zagazig University Emergency Hospital', 'Zagazig', NULL),
('Menoufia University Hospital', 'Shebin El-Kom', 'Yassin Abdel Ghaffar St., off Gamal Abdel Nasser St.'),
('Shebin El-Kom Teaching Hospital', 'Shebin El-Kom', 'Gamal Abdel Nasser St.'),
('Alexandria Main University Hospital (Al-Azarita)', 'Alexandria', 'Kolyet El Tib St., off Safeya Zaghloul St., Raml Station'),
('Smouha University Hospital', 'Alexandria', '40 Ismail Serry St., Ezbet Saad, Sidi Gaber'),
('Mansoura University Hospital', 'Mansoura', '60 El Gomhoureya St.'),
('Mansoura International Hospital', 'Mansoura', 'Abdel Salam Aref St.'),
('damnhour general hospital', 'Damnhour', NULL),
('Aswan university hospital', 'Aswan', NULL),
('Magdy yakob hospital', 'Cairo', NULL),
('Bur saied university hospital', 'Port Said', NULL),
('suez university hospital', 'Suez', NULL),
('Azhar domuta university hospital', 'Damietta', NULL),
('Domutta university hospital', 'Damietta', NULL),
('Fayoum university hospital', 'Fayoum', NULL),
('Arreyish hospital', 'Arish', NULL),
('Luxour hospital', 'Luxor', NULL),
('Qina university hospital', 'Qena', NULL),
('Assuit university hospital', 'Assiut', NULL),
('Beni sweif university hospital', 'Beni Suef', NULL),
('Kafr elShiekh hospital', 'Kafr El-Sheikh', NULL),
('7 th Octobar university hospital', 'Cairo', NULL),
('Suiad kaffy university hospital', 'Cairo', NULL),
('Helwan university hospital', 'Cairo', NULL),
('Cairo university hospital', 'Cairo', NULL),
('Ain Shamus university hospital', 'Cairo', NULL),
('Ain Shamus altakhsousy hospital', 'Cairo', NULL),
('Demerdash altakhsousy hospital', 'Cairo', NULL),
('57357', 'Cairo', NULL);

INSERT INTO Blood_Types (type_name) VALUES
('A+'),
('A-'),
('B+'),
('B-'),
('AB+'),
('AB-'),
('O+'),
('O-');

INSERT INTO Users (username, password_hash, role, bank_id, hospital_id, account_status)
SELECT v.username, v.password_hash, v.role, b.bank_id, h.hospital_id,
       CASE WHEN v.role = 'System_Admin' THEN 'Approved' ELSE 'Pending' END
FROM (SELECT column1 AS username, column2 AS password_hash, column3 AS role,
             column4 AS bank_name, column5 AS hospital_name
      FROM (VALUES
('admin', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'System_Admin', NULL, NULL),
('bank_nbtc', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'National Blood Transfusion Center (NBTC)', NULL),
('bank_cairo_central', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Central Blood Bank, Cairo', NULL),
('bank_dar_el_salam', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Regional Blood Transfusion Center, Dar El Salam', NULL),
('bank_kasr_alainy', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Kasr Al Ainy Hospitals Blood Bank', NULL),
('bank_ain_shams', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Ain Shams University Hospitals Main Blood Bank', NULL),
('bank_zagazig_main', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Main Blood Bank, Zagazig', NULL),
('bank_zagazig_univ', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Zagazig University Hospital Blood Bank', NULL),
('bank_shebin', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Regional Blood Transfusion Center, Shebin El-Kom', NULL),
('bank_alex_regional', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Regional Blood Transfusion Center, Alexandria', NULL),
('bank_alex_univ', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Alexandria University Blood Bank', NULL),
('bank_mansoura_regional', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Regional Blood Transfusion Center, Mansoura', NULL),
('bank_mansoura_univ', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Bank_Staff', 'Mansoura University Hospitals Main Blood Bank', NULL),
('hosp_kasr_alainy', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'New Kasr Al Ainy Teaching Hospital'),
('hosp_demerdash', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Ain Shams University Demerdash Hospital'),
('hosp_abu_elreesh', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Abu El Reesh Japanese Children''s Hospital'),
('hosp_57357', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Children''s Cancer Hospital Egypt 57357'),
('hosp_ahmed_maher', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Ahmed Maher Teaching Hospital'),
('hosp_dar_alfouad', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Dar Al Fouad Hospital'),
('hosp_imbaba', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Imbaba General Hospital'),
('hosp_sheikh_zayed', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Sheikh Zayed Specialized Hospital'),
('hosp_zagazig_univ', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Zagazig University Hospitals'),
('hosp_zagazig_emerg', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Zagazig University Emergency Hospital'),
('hosp_menoufia_univ', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Menoufia University Hospital'),
('hosp_shebin_teaching', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Shebin El-Kom Teaching Hospital'),
('hosp_alex_main', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Alexandria Main University Hospital (Al-Azarita)'),
('hosp_smouha', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Smouha University Hospital'),
('hosp_mansoura_univ', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Mansoura University Hospital'),
('hosp_mansoura_intl', '$2b$10$lubMJzKn2fTxEIPRjyPh8O/qW.20ytiwMJ4mj1I2IW0APYsPCmf0G', 'Hospital_Staff', NULL, 'Mansoura International Hospital')
)) v
LEFT JOIN Banks b ON b.bank_name = v.bank_name
LEFT JOIN Hospitals h ON h.hospital_name = v.hospital_name;

INSERT INTO Bank_Stock (bank_id, type_id, quantity)
SELECT b.bank_id, t.type_id, v.qty
FROM (SELECT column1 AS bank_name, column2 AS type_name, column3 AS qty
      FROM (VALUES
('National Blood Transfusion Center (NBTC)', 'A+', 48),
('National Blood Transfusion Center (NBTC)', 'A-', 10),
('National Blood Transfusion Center (NBTC)', 'B+', 57),
('National Blood Transfusion Center (NBTC)', 'B-', 25),
('National Blood Transfusion Center (NBTC)', 'AB+', 11),
('National Blood Transfusion Center (NBTC)', 'AB-', 11),
('National Blood Transfusion Center (NBTC)', 'O+', 12),
('National Blood Transfusion Center (NBTC)', 'O-', 15),
('Central Blood Bank, Cairo', 'A+', 39),
('Central Blood Bank, Cairo', 'A-', 8),
('Central Blood Bank, Cairo', 'B+', 51),
('Central Blood Bank, Cairo', 'B-', 7),
('Central Blood Bank, Cairo', 'AB+', 6),
('Central Blood Bank, Cairo', 'AB-', 21),
('Central Blood Bank, Cairo', 'O+', 6),
('Central Blood Bank, Cairo', 'O-', 6),
('Regional Blood Transfusion Center, Dar El Salam', 'A+', 20),
('Regional Blood Transfusion Center, Dar El Salam', 'A-', 23),
('Regional Blood Transfusion Center, Dar El Salam', 'B+', 13),
('Regional Blood Transfusion Center, Dar El Salam', 'B-', 2),
('Regional Blood Transfusion Center, Dar El Salam', 'AB+', 23),
('Regional Blood Transfusion Center, Dar El Salam', 'AB-', 30),
('Regional Blood Transfusion Center, Dar El Salam', 'O+', 6),
('Regional Blood Transfusion Center, Dar El Salam', 'O-', 0),
('Kasr Al Ainy Hospitals Blood Bank', 'A+', 25),
('Kasr Al Ainy Hospitals Blood Bank', 'A-', 22),
('Kasr Al Ainy Hospitals Blood Bank', 'B+', 58),
('Kasr Al Ainy Hospitals Blood Bank', 'B-', 3),
('Kasr Al Ainy Hospitals Blood Bank', 'AB+', 18),
('Kasr Al Ainy Hospitals Blood Bank', 'AB-', 12),
('Kasr Al Ainy Hospitals Blood Bank', 'O+', 25),
('Kasr Al Ainy Hospitals Blood Bank', 'O-', 0),
('Ain Shams University Hospitals Main Blood Bank', 'A+', 20),
('Ain Shams University Hospitals Main Blood Bank', 'A-', 9),
('Ain Shams University Hospitals Main Blood Bank', 'B+', 60),
('Ain Shams University Hospitals Main Blood Bank', 'B-', 25),
('Ain Shams University Hospitals Main Blood Bank', 'AB+', 13),
('Ain Shams University Hospitals Main Blood Bank', 'AB-', 9),
('Ain Shams University Hospitals Main Blood Bank', 'O+', 60),
('Ain Shams University Hospitals Main Blood Bank', 'O-', 13),
('Main Blood Bank, Zagazig', 'A+', 56),
('Main Blood Bank, Zagazig', 'A-', 27),
('Main Blood Bank, Zagazig', 'B+', 24),
('Main Blood Bank, Zagazig', 'B-', 22),
('Main Blood Bank, Zagazig', 'AB+', 2),
('Main Blood Bank, Zagazig', 'AB-', 28),
('Main Blood Bank, Zagazig', 'O+', 31),
('Main Blood Bank, Zagazig', 'O-', 22),
('Zagazig University Hospital Blood Bank', 'A+', 39),
('Zagazig University Hospital Blood Bank', 'A-', 6),
('Zagazig University Hospital Blood Bank', 'B+', 11),
('Zagazig University Hospital Blood Bank', 'B-', 2),
('Zagazig University Hospital Blood Bank', 'AB+', 24),
('Zagazig University Hospital Blood Bank', 'AB-', 0),
('Zagazig University Hospital Blood Bank', 'O+', 39),
('Zagazig University Hospital Blood Bank', 'O-', 18),
('Regional Blood Transfusion Center, Shebin El-Kom', 'A+', 37),
('Regional Blood Transfusion Center, Shebin El-Kom', 'A-', 6),
('Regional Blood Transfusion Center, Shebin El-Kom', 'B+', 26),
('Regional Blood Transfusion Center, Shebin El-Kom', 'B-', 0),
('Regional Blood Transfusion Center, Shebin El-Kom', 'AB+', 27),
('Regional Blood Transfusion Center, Shebin El-Kom', 'AB-', 30),
('Regional Blood Transfusion Center, Shebin El-Kom', 'O+', 27),
('Regional Blood Transfusion Center, Shebin El-Kom', 'O-', 14),
('Regional Blood Transfusion Center, Alexandria', 'A+', 5),
('Regional Blood Transfusion Center, Alexandria', 'A-', 22),
('Regional Blood Transfusion Center, Alexandria', 'B+', 32),
('Regional Blood Transfusion Center, Alexandria', 'B-', 26),
('Regional Blood Transfusion Center, Alexandria', 'AB+', 19),
('Regional Blood Transfusion Center, Alexandria', 'AB-', 0),
('Regional Blood Transfusion Center, Alexandria', 'O+', 14),
('Regional Blood Transfusion Center, Alexandria', 'O-', 0),
('Alexandria University Blood Bank', 'A+', 50),
('Alexandria University Blood Bank', 'A-', 2),
('Alexandria University Blood Bank', 'B+', 9),
('Alexandria University Blood Bank', 'B-', 8),
('Alexandria University Blood Bank', 'AB+', 9),
('Alexandria University Blood Bank', 'AB-', 12),
('Alexandria University Blood Bank', 'O+', 51),
('Alexandria University Blood Bank', 'O-', 0),
('Regional Blood Transfusion Center, Mansoura', 'A+', 12),
('Regional Blood Transfusion Center, Mansoura', 'A-', 17),
('Regional Blood Transfusion Center, Mansoura', 'B+', 38),
('Regional Blood Transfusion Center, Mansoura', 'B-', 13),
('Regional Blood Transfusion Center, Mansoura', 'AB+', 20),
('Regional Blood Transfusion Center, Mansoura', 'AB-', 4),
('Regional Blood Transfusion Center, Mansoura', 'O+', 0),
('Regional Blood Transfusion Center, Mansoura', 'O-', 11),
('Mansoura University Hospitals Main Blood Bank', 'A+', 15),
('Mansoura University Hospitals Main Blood Bank', 'A-', 18),
('Mansoura University Hospitals Main Blood Bank', 'B+', 25),
('Mansoura University Hospitals Main Blood Bank', 'B-', 25),
('Mansoura University Hospitals Main Blood Bank', 'AB+', 12),
('Mansoura University Hospitals Main Blood Bank', 'AB-', 27),
('Mansoura University Hospitals Main Blood Bank', 'O+', 27),
('Mansoura University Hospitals Main Blood Bank', 'O-', 13)
)) v
JOIN Banks b ON b.bank_name = v.bank_name
JOIN Blood_Types t ON t.type_name = v.type_name;

INSERT INTO Hospital_Stock (hospital_id, type_id, quantity)
SELECT h.hospital_id, t.type_id, v.qty
FROM (SELECT column1 AS hospital_name, column2 AS type_name, column3 AS qty
      FROM (VALUES
('New Kasr Al Ainy Teaching Hospital', 'A+', 29),
('New Kasr Al Ainy Teaching Hospital', 'A-', 16),
('New Kasr Al Ainy Teaching Hospital', 'B+', 47),
('New Kasr Al Ainy Teaching Hospital', 'B-', 15),
('New Kasr Al Ainy Teaching Hospital', 'AB+', 12),
('New Kasr Al Ainy Teaching Hospital', 'AB-', 29),
('New Kasr Al Ainy Teaching Hospital', 'O+', 45),
('New Kasr Al Ainy Teaching Hospital', 'O-', 12),
('Ain Shams University Demerdash Hospital', 'A+', 12),
('Ain Shams University Demerdash Hospital', 'A-', 20),
('Ain Shams University Demerdash Hospital', 'B+', 30),
('Ain Shams University Demerdash Hospital', 'B-', 19),
('Ain Shams University Demerdash Hospital', 'AB+', 12),
('Ain Shams University Demerdash Hospital', 'AB-', 0),
('Ain Shams University Demerdash Hospital', 'O+', 48),
('Ain Shams University Demerdash Hospital', 'O-', 28),
('Abu El Reesh Japanese Children''s Hospital', 'A+', 18),
('Abu El Reesh Japanese Children''s Hospital', 'A-', 22),
('Abu El Reesh Japanese Children''s Hospital', 'B+', 30),
('Abu El Reesh Japanese Children''s Hospital', 'B-', 2),
('Abu El Reesh Japanese Children''s Hospital', 'AB+', 6),
('Abu El Reesh Japanese Children''s Hospital', 'AB-', 22),
('Abu El Reesh Japanese Children''s Hospital', 'O+', 56),
('Abu El Reesh Japanese Children''s Hospital', 'O-', 30),
('Children''s Cancer Hospital Egypt 57357', 'A+', 0),
('Children''s Cancer Hospital Egypt 57357', 'A-', 22),
('Children''s Cancer Hospital Egypt 57357', 'B+', 59),
('Children''s Cancer Hospital Egypt 57357', 'B-', 0),
('Children''s Cancer Hospital Egypt 57357', 'AB+', 16),
('Children''s Cancer Hospital Egypt 57357', 'AB-', 21),
('Children''s Cancer Hospital Egypt 57357', 'O+', 0),
('Children''s Cancer Hospital Egypt 57357', 'O-', 19),
('Ahmed Maher Teaching Hospital', 'A+', 14),
('Ahmed Maher Teaching Hospital', 'A-', 9),
('Ahmed Maher Teaching Hospital', 'B+', 18),
('Ahmed Maher Teaching Hospital', 'B-', 7),
('Ahmed Maher Teaching Hospital', 'AB+', 0),
('Ahmed Maher Teaching Hospital', 'AB-', 18),
('Ahmed Maher Teaching Hospital', 'O+', 11),
('Ahmed Maher Teaching Hospital', 'O-', 0),
('Dar Al Fouad Hospital', 'A+', 0),
('Dar Al Fouad Hospital', 'A-', 18),
('Dar Al Fouad Hospital', 'B+', 35),
('Dar Al Fouad Hospital', 'B-', 12),
('Dar Al Fouad Hospital', 'AB+', 17),
('Dar Al Fouad Hospital', 'AB-', 30),
('Dar Al Fouad Hospital', 'O+', 46),
('Dar Al Fouad Hospital', 'O-', 2),
('Imbaba General Hospital', 'A+', 58),
('Imbaba General Hospital', 'A-', 8),
('Imbaba General Hospital', 'B+', 37),
('Imbaba General Hospital', 'B-', 14),
('Imbaba General Hospital', 'AB+', 28),
('Imbaba General Hospital', 'AB-', 4),
('Imbaba General Hospital', 'O+', 37),
('Imbaba General Hospital', 'O-', 26),
('Sheikh Zayed Specialized Hospital', 'A+', 44),
('Sheikh Zayed Specialized Hospital', 'A-', 0),
('Sheikh Zayed Specialized Hospital', 'B+', 38),
('Sheikh Zayed Specialized Hospital', 'B-', 17),
('Sheikh Zayed Specialized Hospital', 'AB+', 7),
('Sheikh Zayed Specialized Hospital', 'AB-', 0),
('Sheikh Zayed Specialized Hospital', 'O+', 53),
('Sheikh Zayed Specialized Hospital', 'O-', 29),
('Zagazig University Hospitals', 'A+', 45),
('Zagazig University Hospitals', 'A-', 21),
('Zagazig University Hospitals', 'B+', 6),
('Zagazig University Hospitals', 'B-', 8),
('Zagazig University Hospitals', 'AB+', 6),
('Zagazig University Hospitals', 'AB-', 27),
('Zagazig University Hospitals', 'O+', 50),
('Zagazig University Hospitals', 'O-', 19),
('Zagazig University Emergency Hospital', 'A+', 28),
('Zagazig University Emergency Hospital', 'A-', 14),
('Zagazig University Emergency Hospital', 'B+', 51),
('Zagazig University Emergency Hospital', 'B-', 6),
('Zagazig University Emergency Hospital', 'AB+', 6),
('Zagazig University Emergency Hospital', 'AB-', 6),
('Zagazig University Emergency Hospital', 'O+', 41),
('Zagazig University Emergency Hospital', 'O-', 0),
('Menoufia University Hospital', 'A+', 0),
('Menoufia University Hospital', 'A-', 28),
('Menoufia University Hospital', 'B+', 22),
('Menoufia University Hospital', 'B-', 24),
('Menoufia University Hospital', 'AB+', 7),
('Menoufia University Hospital', 'AB-', 26),
('Menoufia University Hospital', 'O+', 46),
('Menoufia University Hospital', 'O-', 19),
('Shebin El-Kom Teaching Hospital', 'A+', 37),
('Shebin El-Kom Teaching Hospital', 'A-', 19),
('Shebin El-Kom Teaching Hospital', 'B+', 0),
('Shebin El-Kom Teaching Hospital', 'B-', 15),
('Shebin El-Kom Teaching Hospital', 'AB+', 24),
('Shebin El-Kom Teaching Hospital', 'AB-', 0),
('Shebin El-Kom Teaching Hospital', 'O+', 0),
('Shebin El-Kom Teaching Hospital', 'O-', 24),
('Alexandria Main University Hospital (Al-Azarita)', 'A+', 26),
('Alexandria Main University Hospital (Al-Azarita)', 'A-', 7),
('Alexandria Main University Hospital (Al-Azarita)', 'B+', 60),
('Alexandria Main University Hospital (Al-Azarita)', 'B-', 15),
('Alexandria Main University Hospital (Al-Azarita)', 'AB+', 28),
('Alexandria Main University Hospital (Al-Azarita)', 'AB-', 9),
('Alexandria Main University Hospital (Al-Azarita)', 'O+', 28),
('Alexandria Main University Hospital (Al-Azarita)', 'O-', 29),
('Smouha University Hospital', 'A+', 59),
('Smouha University Hospital', 'A-', 8),
('Smouha University Hospital', 'B+', 45),
('Smouha University Hospital', 'B-', 19),
('Smouha University Hospital', 'AB+', 0),
('Smouha University Hospital', 'AB-', 25),
('Smouha University Hospital', 'O+', 27),
('Smouha University Hospital', 'O-', 21),
('Mansoura University Hospital', 'A+', 18),
('Mansoura University Hospital', 'A-', 8),
('Mansoura University Hospital', 'B+', 32),
('Mansoura University Hospital', 'B-', 0),
('Mansoura University Hospital', 'AB+', 22),
('Mansoura University Hospital', 'AB-', 11),
('Mansoura University Hospital', 'O+', 35),
('Mansoura University Hospital', 'O-', 30),
('Mansoura International Hospital', 'A+', 13),
('Mansoura International Hospital', 'A-', 6),
('Mansoura International Hospital', 'B+', 27),
('Mansoura International Hospital', 'B-', 21),
('Mansoura International Hospital', 'AB+', 0),
('Mansoura International Hospital', 'AB-', 19),
('Mansoura International Hospital', 'O+', 48),
('Mansoura International Hospital', 'O-', 0)
)) v
JOIN Hospitals h ON h.hospital_name = v.hospital_name
JOIN Blood_Types t ON t.type_name = v.type_name;

INSERT INTO Transfers (request_id, from_bank, to_bank, to_hospital, type_id, created_by, quantity, status, created_at)
SELECT NULL, fb.bank_id, tb.bank_id, th.hospital_id, t.type_id, u.user_id, v.qty, v.status,
       datetime('now', '-' || v.days_ago || ' days')
FROM (SELECT column1 AS creator, column2 AS from_bank, column3 AS to_bank,
             column4 AS to_hospital, column5 AS type_name, column6 AS qty,
             column7 AS status, column8 AS days_ago
      FROM (VALUES
('bank_cairo_central', 'National Blood Transfusion Center (NBTC)', NULL, 'New Kasr Al Ainy Teaching Hospital', 'O-', 12, 'Completed', 34),
('bank_nbtc', 'National Blood Transfusion Center (NBTC)', NULL, 'Dar Al Fouad Hospital', 'A+', 20, 'Completed', 31),
('admin', 'National Blood Transfusion Center (NBTC)', 'Regional Blood Transfusion Center, Alexandria', NULL, 'B+', 30, 'Completed', 27),
('bank_alex_regional', 'Regional Blood Transfusion Center, Alexandria', NULL, 'Smouha University Hospital', 'O+', 15, 'Completed', 24),
('bank_mansoura_regional', 'Regional Blood Transfusion Center, Mansoura', NULL, 'Mansoura International Hospital', 'AB+', 6, 'Approved', 18),
('bank_shebin', 'Regional Blood Transfusion Center, Shebin El-Kom', NULL, 'Shebin El-Kom Teaching Hospital', 'A-', 8, 'Approved', 14),
('bank_zagazig_main', 'Main Blood Bank, Zagazig', 'Zagazig University Hospital Blood Bank', NULL, 'O+', 25, 'Completed', 11),
('admin', 'Regional Blood Transfusion Center, Dar El Salam', 'Ain Shams University Hospitals Main Blood Bank', NULL, 'B-', 5, 'Pending', 8),
('bank_ain_shams', 'Ain Shams University Hospitals Main Blood Bank', NULL, 'Ain Shams University Demerdash Hospital', 'A+', 18, 'Pending', 5),
('bank_kasr_alainy', 'Kasr Al Ainy Hospitals Blood Bank', NULL, 'Children''s Cancer Hospital Egypt 57357', 'O-', 10, 'Rejected', 4),
('bank_mansoura_univ', 'Mansoura University Hospitals Main Blood Bank', 'Regional Blood Transfusion Center, Mansoura', NULL, 'AB-', 3, 'Pending', 2),
('bank_nbtc', 'National Blood Transfusion Center (NBTC)', NULL, 'Imbaba General Hospital', 'B+', 14, 'Pending', 1)
)) v
JOIN Users u ON u.username = v.creator
JOIN Blood_Types t ON t.type_name = v.type_name
JOIN Banks fb ON fb.bank_name = v.from_bank
LEFT JOIN Banks tb ON tb.bank_name = v.to_bank
LEFT JOIN Hospitals th ON th.hospital_name = v.to_hospital;
