"""
app.py
-------
This is the main Flask application file. It contains every "route"
(URL) of Trek King, grouped into five sections:

    1. Setup & helper functions
    2. Auth routes (register / login / logout) - shared by staff & trekkers
    3. Admin routes
    4. Staff routes
    5. Trekker (User) routes

We deliberately keep everything in ONE file. For a small project like
this, splitting into many files (blueprints, controllers, etc.) just
adds extra layers to explain without adding real value.
"""

from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import date, datetime

from models import get_db, init_db, close_db

app = Flask(__name__)
app.secret_key = "trek-king-secret-key"   # needed for session/flash to work

# Create the database & tables (and the default admin) when the app starts.
init_db()

# Tell Flask to call close_db() automatically at the end of every request.
# This is what guarantees every database connection we open gets closed
# exactly once -- we no longer write conn.close() by hand in every route.
app.teardown_appcontext(close_db)


# ======================================================================
# 1. HELPER FUNCTIONS
# ======================================================================

def login_required(role=None):
    """
    A decorator that protects a route so only logged-in users can see it.
    If `role` is given (e.g. role="admin"), it also checks the logged-in
    user has that exact role -- otherwise they get sent back to login.

    Using one decorator for all three roles avoids writing three almost
    identical pieces of code.
    """
    def decorator(view_function):
        @wraps(view_function)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in first.", "warning")
                return redirect(url_for("login"))
            if role is not None and session.get("role") != role:
                flash("You are not allowed to view that page.", "danger")
                return redirect(url_for("login"))
            return view_function(*args, **kwargs)
        return wrapped
    return decorator


def current_user():
    """Fetches the full row of the currently logged-in user, or None."""
    if "user_id" not in session:
        return None
    conn = get_db()
    return conn.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()


def parse_date(value):
    """
    Tries to parse a 'YYYY-MM-DD' string (what an HTML date input sends)
    into a real date object. Returns None if it isn't a valid date, so
    the caller can show a friendly validation error instead of crashing.
    """
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def parse_positive_int(value, allow_zero=True):
    """
    Tries to parse a string as a whole number that is zero/positive.
    Returns None if it isn't a valid number, so the caller can show a
    friendly validation error instead of crashing or saving bad data.
    """
    try:
        number = int(value)
    except (ValueError, TypeError):
        return None
    if number < 0:
        return None
    if not allow_zero and number == 0:
        return None
    return number


def validate_trek_form(form):
    """
    Shared validation for both Add Trek and Edit Trek.
    Returns (cleaned_data, errors) -- cleaned_data is a dict of the
    validated values, errors is a list of human-readable problems.
    If errors is non-empty, the caller should NOT save anything.
    """
    errors = []

    name = form.get("name", "").strip()
    location = form.get("location", "").strip()
    difficulty = form.get("difficulty", "")
    description = form.get("description", "").strip()
    assigned_staff_id = form.get("assigned_staff_id") or None
    if assigned_staff_id is not None:
        try:
            assigned_staff_id = int(assigned_staff_id)
        except ValueError:
            assigned_staff_id = None

    # ---- Empty-field checks ----
    if not name:
        errors.append("Trek name is required.")
    if not location:
        errors.append("Location is required.")
    if difficulty not in ("Easy", "Moderate", "Hard"):
        errors.append("Please choose a valid difficulty.")

    # ---- Number checks ----
    duration_days = parse_positive_int(form.get("duration_days"), allow_zero=False)
    if duration_days is None:
        errors.append("Duration must be a whole number of at least 1 day.")

    available_slots = parse_positive_int(form.get("available_slots"), allow_zero=True)
    if available_slots is None:
        errors.append("Available slots must be a whole number (0 or more).")

    # ---- Date checks ----
    start_date = parse_date(form.get("start_date", ""))
    end_date = parse_date(form.get("end_date", ""))
    if start_date is None:
        errors.append("Start date is required and must be a valid date.")
    if end_date is None:
        errors.append("End date is required and must be a valid date.")
    if start_date and end_date and end_date < start_date:
        errors.append("End date cannot be before the start date.")

    cleaned = {
        "name": name,
        "location": location,
        "difficulty": difficulty,
        "description": description,
        "assigned_staff_id": assigned_staff_id,
        "duration_days": duration_days,
        "available_slots": available_slots,
        "start_date": form.get("start_date", ""),
        "end_date": form.get("end_date", ""),
    }
    return cleaned, errors


# ======================================================================
# 2. AUTH ROUTES (shared landing page, register, login, logout)
# ======================================================================

@app.route("/")
def home():
    """Public landing page. Shows a few open treks to everyone."""
    conn = get_db()
    treks = conn.execute(
        "SELECT * FROM treks WHERE status = 'Open' ORDER BY start_date LIMIT 6"
    ).fetchall()
    return render_template("home.html", treks=treks)


@app.route("/register", methods=["GET", "POST"])
def register():
    """
    One shared registration form for both Trek Staff and Trekkers.
    A dropdown on the form lets the person pick their role.
    Admin can NOT be created here -- only seeded once in models.py.
    """
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")   # "staff" or "trekker"

        # ---- Empty-field validation ----
        errors = []
        if not name:
            errors.append("Full name is required.")
        if not email:
            errors.append("Email is required.")
        if not phone:
            errors.append("Phone number is required.")
        if not password:
            errors.append("Password is required.")
        elif len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if role not in ("staff", "trekker"):
            errors.append("Please select a valid role.")

        if errors:
            for message in errors:
                flash(message, "danger")
            return redirect(url_for("register"))

        conn = get_db()
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            flash("An account with that email already exists.", "danger")
            return redirect(url_for("register"))

        # Staff accounts start as "pending" until admin approves them.
        # Trekker accounts are active immediately.
        initial_status = "pending" if role == "staff" else "active"

        conn.execute("""
            INSERT INTO users (name, email, phone, password, role, status)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (name, email, phone, generate_password_hash(password), role, initial_status))
        conn.commit()

        if role == "staff":
            flash("Registered! Please wait for admin approval before logging in.", "info")
        else:
            flash("Registration successful. You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    """Single login form for all three roles -- the role is read from the DB."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return redirect(url_for("login"))

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

        if user is None or not check_password_hash(user["password"], password):
            flash("Incorrect email or password.", "danger")
            return redirect(url_for("login"))

        if user["status"] == "blacklisted":
            flash("Your account has been blacklisted. Contact admin.", "danger")
            return redirect(url_for("login"))

        if user["role"] == "staff" and user["status"] == "pending":
            flash("Your staff account is awaiting admin approval.", "warning")
            return redirect(url_for("login"))

        # Save key info in the session so we know who is logged in.
        session["user_id"] = user["id"]
        session["name"] = user["name"]
        session["role"] = user["role"]

        if user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        elif user["role"] == "staff":
            return redirect(url_for("staff_dashboard"))
        else:
            return redirect(url_for("trekker_dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))


# ======================================================================
# 3. ADMIN ROUTES
# ======================================================================

@app.route("/admin")
@login_required(role="admin")
def admin_dashboard():
    """
    Admin home page: quick stats (shown as numbers) + a search box that
    can look up any trek, staff member, or trekker by name/ID in one go,
    plus the list of staff awaiting approval.
    """
    conn = get_db()
    total_treks = conn.execute("SELECT COUNT(*) FROM treks").fetchone()[0]
    total_users = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'trekker'").fetchone()[0]
    total_staff = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'staff'").fetchone()[0]
    total_bookings = conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'Booked'").fetchone()[0]
    open_treks = conn.execute("SELECT COUNT(*) FROM treks WHERE status = 'Open'").fetchone()[0]
    pending_staff_count = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'staff' AND status = 'pending'"
    ).fetchone()[0]

    pending_staff = conn.execute(
        "SELECT * FROM users WHERE role = 'staff' AND status = 'pending'"
    ).fetchall()

    # ---- Dashboard-wide search: looks across treks, staff, and trekkers ----
    query = request.args.get("q", "").strip()
    trek_results, staff_results, user_results = [], [], []
    if query:
        like = f"%{query}%"
        trek_results = conn.execute(
            "SELECT * FROM treks WHERE name LIKE ? OR location LIKE ? OR id = ?",
            (like, like, query if query.isdigit() else -1)
        ).fetchall()
        staff_results = conn.execute(
            "SELECT * FROM users WHERE role='staff' AND (name LIKE ? OR email LIKE ? OR id = ?)",
            (like, like, query if query.isdigit() else -1)
        ).fetchall()
        user_results = conn.execute(
            "SELECT * FROM users WHERE role='trekker' AND (name LIKE ? OR email LIKE ? OR id = ?)",
            (like, like, query if query.isdigit() else -1)
        ).fetchall()

    return render_template(
        "admin/dashboard.html",
        total_treks=total_treks, total_users=total_users,
        total_staff=total_staff, total_bookings=total_bookings,
        open_treks=open_treks, pending_staff_count=pending_staff_count,
        pending_staff=pending_staff, query=query,
        trek_results=trek_results, staff_results=staff_results, user_results=user_results
    )


@app.route("/admin/treks")
@login_required(role="admin")
def admin_treks():
    """List every trek, with an optional search box (by name or ID)."""
    query = request.args.get("q", "").strip()
    conn = get_db()
    if query:
        treks = conn.execute("""
            SELECT treks.*, users.name AS staff_name
            FROM treks LEFT JOIN users ON treks.assigned_staff_id = users.id
            WHERE treks.name LIKE ? OR treks.id = ?
            ORDER BY treks.id DESC
        """, (f"%{query}%", query if query.isdigit() else -1)).fetchall()
    else:
        treks = conn.execute("""
            SELECT treks.*, users.name AS staff_name
            FROM treks LEFT JOIN users ON treks.assigned_staff_id = users.id
            ORDER BY treks.id DESC
        """).fetchall()
    return render_template("admin/treks.html", treks=treks, query=query)


@app.route("/admin/treks/add", methods=["GET", "POST"])
@login_required(role="admin")
def admin_add_trek():
    """Admin creates a new trek."""
    conn = get_db()
    staff_list = conn.execute("SELECT * FROM users WHERE role='staff' AND status='active'").fetchall()

    if request.method == "POST":
        cleaned, errors = validate_trek_form(request.form)
        if errors:
            for message in errors:
                flash(message, "danger")
            # Re-show the form with whatever the admin already typed,
            # instead of wiping it and making them start over.
            return render_template("admin/trek_form.html", trek=cleaned, staff_list=staff_list, is_edit=False)

        conn.execute("""
            INSERT INTO treks (name, location, difficulty, duration_days, available_slots,
                                assigned_staff_id, status, start_date, end_date, description)
            VALUES (?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?)
        """, (cleaned["name"], cleaned["location"], cleaned["difficulty"], cleaned["duration_days"],
              cleaned["available_slots"], cleaned["assigned_staff_id"],
              cleaned["start_date"], cleaned["end_date"], cleaned["description"]))
        conn.commit()
        flash("Trek created successfully.", "success")
        return redirect(url_for("admin_treks"))

    return render_template("admin/trek_form.html", trek=None, staff_list=staff_list, is_edit=False)


@app.route("/admin/treks/edit/<int:trek_id>", methods=["GET", "POST"])
@login_required(role="admin")
def admin_edit_trek(trek_id):
    """Admin edits an existing trek -- including assigning staff & changing status."""
    conn = get_db()
    trek = conn.execute("SELECT * FROM treks WHERE id = ?", (trek_id,)).fetchone()
    staff_list = conn.execute("SELECT * FROM users WHERE role='staff' AND status='active'").fetchall()

    if trek is None:
        flash("Trek not found.", "danger")
        return redirect(url_for("admin_treks"))

    if request.method == "POST":
        cleaned, errors = validate_trek_form(request.form)
        status = request.form.get("status", "")
        if status not in ("Pending", "Open", "Ongoing", "Closed", "Completed"):
            errors.append("Please choose a valid status.")

        if errors:
            for message in errors:
                flash(message, "danger")
            # Re-show the form with the admin's edits + the original id/status
            # so nothing is lost and the page still renders correctly.
            cleaned["id"] = trek_id
            cleaned["status"] = status
            return render_template("admin/trek_form.html", trek=cleaned, staff_list=staff_list, is_edit=True)

        conn.execute("""
            UPDATE treks SET name=?, location=?, difficulty=?, duration_days=?,
                              available_slots=?, assigned_staff_id=?, status=?,
                              start_date=?, end_date=?, description=?
            WHERE id=?
        """, (cleaned["name"], cleaned["location"], cleaned["difficulty"], cleaned["duration_days"],
              cleaned["available_slots"], cleaned["assigned_staff_id"], status,
              cleaned["start_date"], cleaned["end_date"], cleaned["description"], trek_id))
        conn.commit()
        flash("Trek updated successfully.", "success")
        return redirect(url_for("admin_treks"))

    return render_template("admin/trek_form.html", trek=trek, staff_list=staff_list, is_edit=True)


@app.route("/admin/treks/delete/<int:trek_id>", methods=["POST"])
@login_required(role="admin")
def admin_delete_trek(trek_id):
    """
    Admin deletes a trek (and its bookings, to keep data consistent).
    Uses POST instead of a plain link/GET, because deleting data is a
    destructive action -- it should never happen from a search-engine
    crawler following a link, a browser pre-fetch, or someone just
    pasting the URL in their address bar.
    """
    conn = get_db()
    conn.execute("DELETE FROM bookings WHERE trek_id = ?", (trek_id,))
    conn.execute("DELETE FROM treks WHERE id = ?", (trek_id,))
    conn.commit()
    flash("Trek deleted.", "info")
    return redirect(url_for("admin_treks"))


@app.route("/admin/staff")
@login_required(role="admin")
def admin_staff():
    """List all staff, with search by name or ID, and approve/blacklist actions."""
    query = request.args.get("q", "").strip()
    conn = get_db()
    if query:
        staff = conn.execute("""
            SELECT * FROM users WHERE role='staff' AND (name LIKE ? OR id = ?)
            ORDER BY id DESC
        """, (f"%{query}%", query if query.isdigit() else -1)).fetchall()
    else:
        staff = conn.execute("SELECT * FROM users WHERE role='staff' ORDER BY id DESC").fetchall()
    return render_template("admin/staff.html", staff=staff, query=query)


@app.route("/admin/staff/approve/<int:user_id>", methods=["POST"])
@login_required(role="admin")
def admin_approve_staff(user_id):
    conn = get_db()
    conn.execute("UPDATE users SET status='active' WHERE id=?", (user_id,))
    conn.commit()
    flash("Staff approved.", "success")
    return redirect(request.referrer or url_for("admin_staff"))


@app.route("/admin/staff/reject/<int:user_id>", methods=["POST"])
@login_required(role="admin")
def admin_reject_staff(user_id):
    """
    Rejects and deletes a pending staff registration.
    We delete the row entirely -- a 'rejected' status has no use
    in the rest of the app, and this keeps the database clean.
    The person can re-register if needed.
    Only pending staff can be rejected this way.
    """
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE id=? AND role='staff' AND status='pending'",
        (user_id,)
    ).fetchone()
    if user is None:
        flash("Staff member not found or not pending.", "danger")
        return redirect(request.referrer or url_for("admin_staff"))
    conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    flash(f"Staff registration for '{user['name']}' has been rejected and removed.", "warning")
    return redirect(request.referrer or url_for("admin_staff"))


@app.route("/admin/users/blacklist/<int:user_id>", methods=["POST"])
@login_required(role="admin")
def admin_blacklist_user(user_id):
    """Works for both staff and trekker accounts -- toggles blacklist on/off."""
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if user is None:
        flash("User not found.", "danger")
        return redirect(request.referrer or url_for("admin_dashboard"))

    new_status = "active" if user["status"] == "blacklisted" else "blacklisted"
    conn.execute("UPDATE users SET status=? WHERE id=?", (new_status, user_id))
    conn.commit()
    flash(f"User status changed to '{new_status}'.", "info")
    return redirect(request.referrer or url_for("admin_dashboard"))


@app.route("/admin/users")
@login_required(role="admin")
def admin_users():
    """List all trekkers, with search by name or ID."""
    query = request.args.get("q", "").strip()
    conn = get_db()
    if query:
        users = conn.execute("""
            SELECT * FROM users WHERE role='trekker' AND (name LIKE ? OR id = ?)
            ORDER BY id DESC
        """, (f"%{query}%", query if query.isdigit() else -1)).fetchall()
    else:
        users = conn.execute("SELECT * FROM users WHERE role='trekker' ORDER BY id DESC").fetchall()
    return render_template("admin/users.html", users=users, query=query)


@app.route("/admin/bookings")
@login_required(role="admin")
def admin_bookings():
    """Admin can view every booking made in the system."""
    conn = get_db()
    bookings = conn.execute("""
        SELECT bookings.*, users.name AS user_name, treks.name AS trek_name
        FROM bookings
        JOIN users ON bookings.user_id = users.id
        JOIN treks ON bookings.trek_id = treks.id
        ORDER BY bookings.id DESC
    """).fetchall()
    return render_template("admin/bookings.html", bookings=bookings)


# ======================================================================
# 4. STAFF ROUTES
# ======================================================================

@app.route("/staff")
@login_required(role="staff")
def staff_dashboard():
    """Shows treks assigned to the logged-in staff member."""
    conn = get_db()
    treks = conn.execute(
        "SELECT * FROM treks WHERE assigned_staff_id = ? ORDER BY start_date",
        (session["user_id"],)
    ).fetchall()
    return render_template("staff/dashboard.html", treks=treks)


@app.route("/staff/treks/<int:trek_id>", methods=["GET", "POST"])
@login_required(role="staff")
def staff_trek_detail(trek_id):
    """
    Staff can view one of their assigned treks in detail:
    - update available slots
    - see the list of users who booked it
    - mark the trek as Started (Open -> Ongoing) or Completed (Ongoing -> Completed)
      (see staff_mark_started / staff_mark_completed below)
    Note: Open/Closed are still admin-controlled; staff only manages the
    "is it actually running" part of the lifecycle.
    """
    conn = get_db()
    trek = conn.execute(
        "SELECT * FROM treks WHERE id = ? AND assigned_staff_id = ?",
        (trek_id, session["user_id"])
    ).fetchone()

    if trek is None:
        flash("You are not assigned to that trek.", "danger")
        return redirect(url_for("staff_dashboard"))

    if request.method == "POST":
        new_slots = parse_positive_int(request.form.get("available_slots"), allow_zero=True)
        if new_slots is None:
            flash("Available slots must be a whole number (0 or more).", "danger")
            return redirect(url_for("staff_trek_detail", trek_id=trek_id))

        conn.execute("UPDATE treks SET available_slots = ? WHERE id = ?", (new_slots, trek_id))
        conn.commit()
        flash("Available slots updated.", "success")
        return redirect(url_for("staff_trek_detail", trek_id=trek_id))

    bookings = conn.execute("""
        SELECT bookings.*, users.name AS user_name, users.email AS user_email
        FROM bookings JOIN users ON bookings.user_id = users.id
        WHERE bookings.trek_id = ? AND bookings.status = 'Booked'
    """, (trek_id,)).fetchall()
    return render_template("staff/trek_detail.html", trek=trek, bookings=bookings)


@app.route("/staff/treks/<int:trek_id>/mark-started", methods=["POST"])
@login_required(role="staff")
def staff_mark_started(trek_id):
    """Staff marks an Open trek as Ongoing once the group actually departs."""
    conn = get_db()
    trek = conn.execute(
        "SELECT * FROM treks WHERE id = ? AND assigned_staff_id = ?",
        (trek_id, session["user_id"])
    ).fetchone()

    if trek is None:
        flash("You are not assigned to that trek.", "danger")
        return redirect(url_for("staff_dashboard"))

    if trek["status"] != "Open":
        flash("Only an Open trek can be marked as Started.", "danger")
        return redirect(url_for("staff_trek_detail", trek_id=trek_id))

    conn.execute("UPDATE treks SET status = 'Ongoing' WHERE id = ?", (trek_id,))
    conn.commit()
    flash("Trek marked as Started (Ongoing).", "success")
    return redirect(url_for("staff_trek_detail", trek_id=trek_id))


@app.route("/staff/treks/<int:trek_id>/mark-completed", methods=["POST"])
@login_required(role="staff")
def staff_mark_completed(trek_id):
    """
    Staff marks an Ongoing trek as Completed once the group returns.
    This also marks every 'Booked' booking for this trek as 'Completed',
    so trekkers see it correctly in their trekking history.
    """
    conn = get_db()
    trek = conn.execute(
        "SELECT * FROM treks WHERE id = ? AND assigned_staff_id = ?",
        (trek_id, session["user_id"])
    ).fetchone()

    if trek is None:
        flash("You are not assigned to that trek.", "danger")
        return redirect(url_for("staff_dashboard"))

    if trek["status"] != "Ongoing":
        flash("Only an Ongoing trek can be marked as Completed.", "danger")
        return redirect(url_for("staff_trek_detail", trek_id=trek_id))

    conn.execute("UPDATE treks SET status = 'Completed' WHERE id = ?", (trek_id,))
    conn.execute(
        "UPDATE bookings SET status = 'Completed' WHERE trek_id = ? AND status = 'Booked'",
        (trek_id,)
    )
    conn.commit()
    flash("Trek marked as Completed.", "success")
    return redirect(url_for("staff_trek_detail", trek_id=trek_id))


# ======================================================================
# 5. TREKKER (USER) ROUTES
# ======================================================================

@app.route("/trekker")
@login_required(role="trekker")
def trekker_dashboard():
    """
    Trekker home page: browse open treks, with simple search/filter by
    difficulty and location (both optional, combined with AND).
    """
    difficulty = request.args.get("difficulty", "")
    location = request.args.get("location", "").strip()

    sql = "SELECT * FROM treks WHERE status = 'Open'"
    params = []
    if difficulty:
        sql += " AND difficulty = ?"
        params.append(difficulty)
    if location:
        sql += " AND location LIKE ?"
        params.append(f"%{location}%")
    sql += " ORDER BY start_date"

    conn = get_db()
    treks = conn.execute(sql, params).fetchall()
    return render_template(
        "trekker/dashboard.html", treks=treks,
        difficulty=difficulty, location=location
    )


@app.route("/trekker/treks/<int:trek_id>")
@login_required(role="trekker")
def trekker_trek_detail(trek_id):
    """
    Shows full details of one trek, including:
    - the assigned trek guide's name and contact info (if one is assigned)
    - a Book Now button (if not yet booked)
    - a View Details + Cancel option instead, if the trekker already booked it
    """
    conn = get_db()
    trek = conn.execute("""
        SELECT treks.*, users.name AS guide_name, users.phone AS guide_phone,
               users.email AS guide_email
        FROM treks LEFT JOIN users ON treks.assigned_staff_id = users.id
        WHERE treks.id = ?
    """, (trek_id,)).fetchone()

    if trek is None:
        flash("Trek not found.", "danger")
        return redirect(url_for("trekker_dashboard"))

    my_booking = conn.execute("""
        SELECT * FROM bookings WHERE user_id = ? AND trek_id = ? AND status = 'Booked'
    """, (session["user_id"], trek_id)).fetchone()

    return render_template("trekker/trek_detail.html", trek=trek, my_booking=my_booking)


@app.route("/trekker/treks/<int:trek_id>/book", methods=["POST"])
@login_required(role="trekker")
def trekker_book_trek(trek_id):
    """
    Books a trek for the logged-in trekker, with two simple safety checks:
    1. The trek must currently be Open.
    2. There must be at least 1 available slot left (no overbooking).
    """
    conn = get_db()
    trek = conn.execute("SELECT * FROM treks WHERE id = ?", (trek_id,)).fetchone()

    if trek is None:
        flash("Trek not found.", "danger")
        return redirect(url_for("trekker_dashboard"))

    if trek["status"] != "Open":
        flash("This trek is not open for booking.", "danger")
        return redirect(url_for("trekker_trek_detail", trek_id=trek_id))

    if trek["available_slots"] <= 0:
        flash("Sorry, this trek is fully booked.", "danger")
        return redirect(url_for("trekker_trek_detail", trek_id=trek_id))

    existing = conn.execute("""
        SELECT * FROM bookings WHERE user_id = ? AND trek_id = ? AND status = 'Booked'
    """, (session["user_id"], trek_id)).fetchone()
    if existing:
        flash("You have already booked this trek.", "warning")
        return redirect(url_for("trekker_trek_detail", trek_id=trek_id))

    conn.execute("""
        INSERT INTO bookings (user_id, trek_id, booking_date, status)
        VALUES (?, ?, ?, 'Booked')
    """, (session["user_id"], trek_id, str(date.today())))
    conn.execute("UPDATE treks SET available_slots = available_slots - 1 WHERE id = ?", (trek_id,))
    conn.commit()
    flash("Trek booked successfully!", "success")
    return redirect(url_for("trekker_trek_detail", trek_id=trek_id))


@app.route("/trekker/bookings/cancel/<int:booking_id>", methods=["POST"])
@login_required(role="trekker")
def trekker_cancel_booking(booking_id):
    """Cancels a booking and gives the slot back to the trek."""
    conn = get_db()
    booking = conn.execute(
        "SELECT * FROM bookings WHERE id = ? AND user_id = ?",
        (booking_id, session["user_id"])
    ).fetchone()

    if booking and booking["status"] == "Booked":
        conn.execute("UPDATE bookings SET status='Cancelled' WHERE id=?", (booking_id,))
        conn.execute(
            "UPDATE treks SET available_slots = available_slots + 1 WHERE id = ?",
            (booking["trek_id"],)
        )
        conn.commit()
        flash("Booking cancelled.", "info")

    # Send the trekker back wherever they clicked Cancel from -- either
    # My Bookings or the trek detail page both call this same route.
    return redirect(request.referrer or url_for("trekker_my_bookings"))


@app.route("/trekker/my-bookings")
@login_required(role="trekker")
def trekker_my_bookings():
    """Shows the trekker's full booking history."""
    conn = get_db()
    bookings = conn.execute("""
        SELECT bookings.*, treks.name AS trek_name, treks.location, treks.start_date, treks.end_date
        FROM bookings JOIN treks ON bookings.trek_id = treks.id
        WHERE bookings.user_id = ?
        ORDER BY bookings.id DESC
    """, (session["user_id"],)).fetchall()
    return render_template("trekker/my_bookings.html", bookings=bookings)


@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    """
    A simple shared profile page for any logged-in role to update
    their own name and phone number.
    """
    conn = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()

        if not name:
            flash("Name cannot be empty.", "danger")
        elif not phone:
            flash("Phone number cannot be empty.", "danger")
        else:
            conn.execute("UPDATE users SET name=?, phone=? WHERE id=?", (name, phone, session["user_id"]))
            conn.commit()
            session["name"] = name
            flash("Profile updated.", "success")

    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return render_template("profile.html", user=user)


@app.route("/profile/change-password", methods=["GET", "POST"])
@login_required()
def change_password():
    """
    Lets any logged-in user (admin, staff, or trekker) change their own
    password. Requires the current password as proof of identity before
    accepting a new one.
    """
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

        if not current_password or not new_password or not confirm_password:
            flash("Please fill in all three password fields.", "danger")
        elif not check_password_hash(user["password"], current_password):
            flash("Your current password is incorrect.", "danger")
        elif len(new_password) < 6:
            flash("New password must be at least 6 characters long.", "danger")
        elif new_password != confirm_password:
            flash("New password and confirmation do not match.", "danger")
        else:
            conn.execute(
                "UPDATE users SET password=? WHERE id=?",
                (generate_password_hash(new_password), session["user_id"])
            )
            conn.commit()
            flash("Password changed successfully.", "success")
            return redirect(url_for("profile"))

    return render_template("change_password.html")


if __name__ == "__main__":
    # debug=True must NEVER be used in a real deployment: it would let
    # any visitor see full Python stack traces (including snippets of
    # our source code) and turns on an interactive debugger console
    # that can execute arbitrary code on the server.
    app.run(debug=False)
