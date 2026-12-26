# Trek King — Trekking Management Application

A simple web app (like AllTrails / Meetup, but for treks) where:
- **Admin** creates treks, approves/blacklists staff, assigns staff to treks, and oversees everything.
- **Trek Staff** manage the treks assigned to them (update slots, see who booked).
- **Trekkers (Users)** browse open treks, filter them, book a spot, and track their bookings.

Built with: **Flask + Jinja2 + Bootstrap + SQLite** (no JavaScript for core logic, as required).

---

## 0. What Changed in This Version

1. **Login page redesign** &mdash; added a trekking quote panel (Sir Edmund Hillary)
   next to the login form, and gave the "Trek King" brand name its own distinct
   serif display font (Playfair Display) instead of the default body font.
2. **Admin dashboard improvements** &mdash; added a 6th stat card (Open Treks /
   Pending Approvals), plus a single search box that looks across treks,
   staff, and trekkers by name/ID/email at once.
3. **Change Password page** &mdash; any logged-in user (Admin, Staff, or Trekker)
   can now change their own password from their Profile page. Requires the
   current password as proof of identity.
4. **Trek guide shown to trekkers** &mdash; the trek detail page now shows the
   assigned staff member's name and contact info as the "Trek Guide" for
   that trek (if one has been assigned).
5. **View Details + Cancel after booking** &mdash; once a trekker books a trek,
   visiting that trek's detail page again now shows "You have booked this
   trek" plus a Cancel Booking button, instead of just disappearing into
   My Bookings. My Bookings also got a "View Details" link back to this page.
6. **Destructive actions now use POST, not GET** &mdash; deleting a trek,
   approving staff, blacklisting a user, booking, cancelling a booking, and
   marking a trek Started/Completed are now all POST-only routes (HTML
   `<form>` + button instead of a plain `<a>` link). A browser pre-fetch,
   a crawler, or someone pasting the URL can no longer accidentally trigger
   these actions -- only an actual form submission can.
7. **Empty-field validation** &mdash; registration, login, the trek form, and
   profile/password forms now check for blank required fields and show a
   clear flash message instead of crashing or silently saving bad data.
8. **Date and slot-count validation** &mdash; the trek form now rejects
   non-numeric or negative slot counts, durations under 1 day, invalid
   dates, and an end date earlier than the start date.
9. **Consistent database connection handling** &mdash; switched to Flask's
   recommended pattern (`flask.g` + `@app.teardown_appcontext`). One
   connection is opened per request and automatically closed when the
   request finishes, no matter which code path the route takes. We no
   longer write `conn.close()` by hand in every single route, which means
   it's no longer possible to forget one on an early-return branch.
10. **`debug=False`** &mdash; the development debugger (which can leak source
    code and stack traces, and lets visitors run arbitrary Python) is now
    off. `app.run(debug=False)` is what should always be used outside of
    your own local development machine.

---

## 0.1 Previous Round of Fixes

1. **Navbar spacing fixed** — menu links (`Browse Treks`, `My Bookings`, `Profile`,
   `Logout`, etc.) were rendering with zero gap between them because they were
   plain `<a>` tags outside Bootstrap's `.navbar-nav` wrapper. They're now
   wrapped in a proper `<ul class="navbar-nav">` list with extra padding, so
   each link is clearly separated.
2. **Footer now sticks to the bottom of the screen** — using the standard
   flexbox sticky-footer pattern (`body` is a flex column, the main content
   area grows to fill space). On short pages the footer now sits at the very
   bottom of the viewport instead of floating right under the content.
3. **Trek creation already existed for Admin** — the "+ Add New Trek" button
   on the Admin → Treks page was always there; it doesn't show for Staff or
   Trekkers because only Admin should create treks. If your earlier screenshot
   showed no such option, that was the Trekker view, which is correct.
4. **Staff can now mark a trek as Started / Completed** (matches the wireframe).
   Admin still fully controls Open/Closed; Staff now separately controls the
   Ongoing/Completed part of a trek's lifecycle once it's been opened.

---

## 1. Project Structure

```
trekking/
├── app.py                  # All routes / page logic (the heart of the app)
├── models.py                # Creates the SQLite database & tables
├── requirements.txt         # Python packages needed
├── run.sh                   # One-click start script (Mac/Linux)
├── run.bat                  # One-click start script (Windows)
├── trekking.db               # SQLite database file (auto-created on first run)
├── static/
│   └── css/
│       └── style.css        # Maroon / White / Black theme
└── templates/
    ├── base.html              # Shared navbar/footer layout
    ├── home.html               # Public landing page
    ├── login.html               # Login form
    ├── register.html            # Registration form (staff or trekker)
    ├── profile.html              # Edit my profile (shared by all roles)
    ├── admin/
    │   ├── dashboard.html         # Admin stats + pending staff approvals
    │   ├── treks.html              # List/search all treks
    │   ├── trek_form.html           # Add / Edit trek form
    │   ├── staff.html                # Manage staff (approve/blacklist)
    │   ├── users.html                 # Manage trekkers (blacklist)
    │   └── bookings.html               # View all bookings
    ├── staff/
    │   ├── dashboard.html         # My assigned treks
    │   └── trek_detail.html        # Update slots + see registered trekkers
    └── trekker/
        ├── dashboard.html          # Browse/filter open treks
        ├── trek_detail.html         # Trek info + Book Now button
        └── my_bookings.html          # My booking history + cancel option
```

**Why this structure?** Each file does ONE clear job. `app.py` has every route grouped
into 5 commented sections (setup, auth, admin, staff, trekker) so you can explain it
top-to-bottom in order.

---

## 2. How to Run It

### Option A — Use the script (easiest)

**Mac/Linux:**
```bash
cd trekking
chmod +x run.sh
./run.sh
```

**Windows:**
Double-click `run.bat`, or run it from Command Prompt:
```cmd
cd trekking
run.bat
```

The script automatically:
1. Creates a virtual environment (`venv` folder)
2. Installs Flask + Werkzeug
3. Starts the app

Then open your browser to: **http://127.0.0.1:5000**

### Option B — Manual steps

```bash
cd trekking
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python3 app.py
```

The database file `trekking.db` is created automatically the first time you run the
app — you never need to create it by hand.

---

## 3. Demo Login

A default **Admin** account is created automatically the first time the app runs:

| Role  | Email               | Password   |
|-------|---------------------|------------|
| Admin | admin@trekking.com  | admin123   |

Staff and Trekker accounts are created by registering through the **Register** page.

---

## 4. How the Roles Work

### Admin (pre-existing, no signup page)
- Logs in with the seeded account above.
- **Treks** page → click the **"+ Add New Trek"** button (top-right of the Treks
  page) to create a trek. This is the ONLY way treks get created — only Admin
  has this button. Staff and Trekkers never see it, by design.
- On the same page → edit/delete treks, assign a staff member, change status
  (Pending / Open / Ongoing / Closed / Completed).
- **Staff** page → approve newly registered staff, blacklist/un-blacklist staff.
- **Users** page → blacklist/un-blacklist trekkers.
- **Bookings** page → see every booking in the system.
- Search boxes on Treks/Staff/Users let you search by name or by ID number.

### Trek Staff
- Registers via the **Register** page (role = "Trek Staff").
- Account status starts as `pending` — **cannot log in** until Admin approves it.
- Once approved, logging in shows **My Treks**: only the treks Admin assigned to them.
- Clicking a trek lets staff:
  - Update **Available Slots**
  - View the list of trekkers who booked that trek
  - **Mark as Started** — once Admin has set the trek to `Open`, staff can flip
    it to `Ongoing` when the group actually departs.
  - **Mark as Completed** — once `Ongoing`, staff can flip it to `Completed`
    when the group returns. This also marks every booking on that trek as
    `Completed`, so it shows correctly in the trekker's booking history.
- Staff cannot set `Open` or `Closed` directly — those two remain Admin-only,
  so Admin always controls whether a trek is open for new bookings.

### Trekker (User)
- Registers via the **Register** page (role = "Trekker").
- Account is active immediately (no approval needed).
- **Browse Treks** shows only treks with status = "Open", with filters for
  Difficulty and Location.
- Clicking a trek shows full details, including the assigned **Trek Guide's**
  name and contact info, and a **Book Now** button.
  - Booking is blocked if the trek isn't Open, is full, or they already booked it.
  - Booking reduces `available_slots` by 1.
  - After booking, this same page shows "You have booked this trek" with a
    **Cancel Booking** button -- you don't have to go elsewhere to manage it.
- **My Bookings** shows booking history, with **View Details** (back to the
  trek's page) and **Cancel** (only while status is still "Booked").
- **Profile → Change Password** lets any user update their password (must
  enter their current password first).

---

## 5. Validation Rules

To keep bad data from ever reaching the database, both the registration form
and the trek form check their inputs in Python before saving anything:

- **Empty fields**: name, email, phone, password (register); name, location,
  difficulty, dates (trek form) -- all must be filled in, or the form
  re-displays with a clear error message and nothing is saved.
- **Password length**: at least 6 characters, both at registration and when
  changing password later.
- **Slot counts and duration**: must be whole numbers; duration must be at
  least 1 day; available slots must be 0 or more (negative or non-numeric
  values are rejected).
- **Dates**: both start and end date must be valid calendar dates, and the
  end date can never be earlier than the start date.

If anything fails validation, the admin/trekker is shown exactly what went
wrong and whatever they had already typed is NOT lost -- the form re-displays
with their other answers still filled in.

---

## 6. Database Design (3 tables, kept intentionally simple)

**users** — holds Admin, Staff, and Trekker accounts in one table.
The `role` column tells them apart, and the `status` column handles both
staff-approval (`pending` → `active`) and blacklisting (`active` ↔ `blacklisted`).
Using one table instead of three avoids repeating the same login code three times.

**treks** — one row per trek event. `assigned_staff_id` links to a row in `users`.
`status` follows: `Pending` (just created) → `Open` (Admin makes it bookable) →
`Ongoing` (Staff marks it started) → `Completed` (Staff marks it completed).
`Closed` is an Admin-only override for closing a trek early.

**bookings** — one row per booking. Links a `user_id` to a `trek_id`, with its
own `status` (`Booked` / `Cancelled` / `Completed`).

All three tables are created automatically by `models.py` the first time you run
the app — this satisfies the requirement that the database must be created
programmatically, never by hand in a database tool.

---

## 7. Design Choices Worth Explaining (and why they're simple on purpose)

- **One shared login/register page** for Staff and Trekkers (role picked from a
  dropdown), instead of separate pages — same form, less code to repeat.
- **Plain SQL with Python's built-in `sqlite3` module** — no ORM (like SQLAlchemy).
  You can see exactly what SQL runs for every action.
- **Passwords are hashed** using `werkzeug.security` (`generate_password_hash` /
  `check_password_hash`) — one line each, but real-world safe practice.
- **No JavaScript** anywhere in the app — every action (search, filter, booking,
  status update) is a normal form submission or link, handled entirely by Flask.
  This matches the requirement doc directly and makes the whole flow easy to trace:
  click link/submit form → Flask route runs → template re-renders.
- **One `login_required()` decorator** reused for all three roles, instead of
  writing separate access-check code in every route.
- **One database connection per request**, opened lazily via `get_db()` and
  closed automatically by Flask's `teardown_appcontext` hook (see `models.py`
  and the `app.teardown_appcontext(close_db)` line near the top of `app.py`).
  This means no route ever has to remember to call `conn.close()` itself.
- **Every action that changes data uses POST**, never a plain GET link. Booking,
  cancelling, deleting, approving, blacklisting, and marking a trek's progress
  are all `<form method="POST">` + a button — never just an `<a href="...">`
  pointing straight at a route that deletes or changes something.

---

## 8. Color Theme

Defined once in `static/css/style.css` as CSS variables:
- Deep Maroon `#5c0a14` — navbar, headers, primary buttons
- Light Maroon `#9e2a3a` — hover states, accents
- White `#ffffff` — page background
- Black `#1a1a1a` — text, footer

Changing the theme later only means editing these 4 lines at the top of the CSS file.
