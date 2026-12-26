"""
models.py
----------
This file is responsible for ONE thing only: talking to the database.

It does two jobs:
1. Creates the SQLite database file and tables (if they don't already exist).
2. Provides a single helper function get_db() that the rest of the app
   uses to get a database connection.

Why SQLite? Because the project requires it, and because SQLite needs
no separate server -- it is just a single file (trekking.db) sitting in
our project folder.

We use Python's built-in `sqlite3` module -- no extra ORM library --
to keep the code simple enough to explain line by line.
"""

import sqlite3
from werkzeug.security import generate_password_hash
from flask import g

DB_NAME = "trekking.db"


def get_db():
    """
    Returns the database connection for the current request.

    We store the connection on Flask's `g` object, which is a special
    "scratchpad" that lives only for the duration of one request. The
    first time get_db() is called during a request, it opens a new
    connection and stores it on `g`. Every later call in that SAME
    request reuses that same connection instead of opening a new one.

    Pairing this with close_db() (registered in app.py via
    @app.teardown_appcontext) means every request closes its own
    connection exactly once, automatically -- we no longer have to
    remember to call conn.close() in every single route.
    """
    if "db" not in g:
        g.db = sqlite3.connect(DB_NAME)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    """Closes the request's database connection, if one was opened."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """
    Creates all the tables the app needs, only if they don't exist yet.
    This is what the requirement doc calls "creating the database
    programmatically" -- we never create tables by hand in a DB tool.

    NOTE: this runs once at startup, BEFORE any web request exists, so
    it cannot use get_db() (which relies on Flask's request-scoped `g`
    object). Instead it opens and closes its own plain connection.
    """
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # ---------- USERS TABLE ----------
    # Stores every person who can log in: admin, staff, and trekkers.
    # The `role` column tells us which type of account it is.
    # The `status` column is used for staff approval / blacklisting.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'staff', 'trekker')),
            status TEXT NOT NULL DEFAULT 'active'
                CHECK(status IN ('pending', 'active', 'blacklisted')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ---------- TREKS TABLE ----------
    # Each row is one trek event created by the Admin.
    # assigned_staff_id links to a row in the users table (role='staff').
    cur.execute("""
        CREATE TABLE IF NOT EXISTS treks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            location TEXT NOT NULL,
            difficulty TEXT NOT NULL CHECK(difficulty IN ('Easy', 'Moderate', 'Hard')),
            duration_days INTEGER NOT NULL,
            available_slots INTEGER NOT NULL,
            assigned_staff_id INTEGER,
            status TEXT NOT NULL DEFAULT 'Pending'
                CHECK(status IN ('Pending', 'Open', 'Ongoing', 'Closed', 'Completed')),
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            description TEXT,
            FOREIGN KEY (assigned_staff_id) REFERENCES users(id)
        )
    """)

    # ---------- BOOKINGS TABLE ----------
    # Each row is one user's booking for one trek.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            trek_id INTEGER NOT NULL,
            booking_date TEXT DEFAULT CURRENT_TIMESTAMP,
            status TEXT NOT NULL DEFAULT 'Booked'
                CHECK(status IN ('Booked', 'Cancelled', 'Completed')),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (trek_id) REFERENCES treks(id)
        )
    """)

    conn.commit()

    # ---------- SEED THE ADMIN ACCOUNT ----------
    # The requirement doc says Admin is "pre-existing" -- there is no
    # admin signup page. So we create one admin account automatically,
    # but only the first time (if it doesn't already exist).
    cur.execute("SELECT * FROM users WHERE role = 'admin'")
    admin = cur.fetchone()
    if admin is None:
        cur.execute("""
            INSERT INTO users (name, email, phone, password, role, status)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "Admin",
            "admin@trekking.com",
            "0000000000",
            generate_password_hash("admin123"),
            "admin",
            "active"
        ))
        conn.commit()
        print("Default admin created -> email: admin@trekking.com | password: admin123")

    conn.close()
