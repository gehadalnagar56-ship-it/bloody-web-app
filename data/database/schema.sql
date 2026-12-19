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
    FOREIGN KEY (bank_id) REFERENCES Banks(bank_id),
    FOREIGN KEY (hospital_id) REFERENCES Hospitals(hospital_id),
    CHECK (role IN ('Bank_Staff', 'Hospital_Staff', 'System_Admin')),
    CHECK (
        (role = 'Bank_Staff' AND bank_id IS NOT NULL AND hospital_id IS NULL)
        OR
        (role = 'Hospital_Staff' AND bank_id IS NULL AND hospital_id IS NOT NULL)
        OR
        (role = 'System_Admin' AND bank_id IS NULL AND hospital_id IS NULL)
    ),
    CHECK (account_status IN ('Pending', 'Approved', 'Rejected')),
    CHECK (role != 'System_Admin' OR account_status = 'Approved')
);

CREATE TABLE Bank_Stock (
    bank_id INTEGER NOT NULL,
    type_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (bank_id, type_id),
    FOREIGN KEY (bank_id) REFERENCES Banks(bank_id),
    FOREIGN KEY (type_id) REFERENCES Blood_Types(type_id),
    CHECK (quantity >= 0)
);

CREATE TABLE Hospital_Stock (
    hospital_id INTEGER NOT NULL,
    type_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (hospital_id, type_id),
    FOREIGN KEY (hospital_id) REFERENCES Hospitals(hospital_id),
    FOREIGN KEY (type_id) REFERENCES Blood_Types(type_id),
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
    FOREIGN KEY (hospital_id) REFERENCES Hospitals(hospital_id),
    FOREIGN KEY (type_id) REFERENCES Blood_Types(type_id),
    FOREIGN KEY (created_by) REFERENCES Users(user_id),
    FOREIGN KEY (accepted_by) REFERENCES Banks(bank_id),
    CHECK (quantity > 0),
    CHECK (urgency IN ('routine', 'urgent', 'critical')),
    CHECK (status IN ('Pending', 'Approved', 'Fulfilled', 'Cancelled')),
    CHECK (
        (status = 'Pending' AND accepted_by IS NULL)
        OR
        (status IN ('Approved', 'Fulfilled') AND accepted_by IS NOT NULL)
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
    FOREIGN KEY (request_id) REFERENCES Requests(request_id),
    FOREIGN KEY (from_bank) REFERENCES Banks(bank_id),
    FOREIGN KEY (to_hospital) REFERENCES Hospitals(hospital_id),
    FOREIGN KEY (type_id) REFERENCES Blood_Types(type_id),
    FOREIGN KEY (created_by) REFERENCES Users(user_id),
    CHECK (quantity > 0),
    CHECK (status IN ('Pending', 'Approved', 'Completed', 'Cancelled', 'Rejected'))
);

CREATE TABLE Audit_Log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    role TEXT,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id TEXT,
    details TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_log_entity
    ON Audit_Log (entity, log_id);

CREATE INDEX idx_audit_log_user
    ON Audit_Log (user_id, log_id);

CREATE TABLE Login_Attempts (
    attempt_key TEXT PRIMARY KEY,
    failures INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE Donor_Appointments (
    appointment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    donor_id INTEGER NOT NULL,
    bank_id INTEGER NOT NULL,
    scheduled_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Booked',
    notes TEXT,
    created_by INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (donor_id) REFERENCES Donors(donor_id),
    FOREIGN KEY (bank_id) REFERENCES Banks(bank_id),
    FOREIGN KEY (created_by) REFERENCES Users(user_id),
    CHECK (status IN ('Booked', 'Confirmed', 'Cancelled', 'Completed'))
);

CREATE INDEX idx_appointments_bank_time
    ON Donor_Appointments (bank_id, scheduled_at);
