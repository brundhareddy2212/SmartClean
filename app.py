from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
import os
from dotenv import load_dotenv

load_dotenv()

app.secret_key = os.getenv("FLASK_SECRET_KEY")

# -----------------------------
# DATABASE
# -----------------------------
def create_database():

    connection = sqlite3.connect("cleancare.db")
    cursor = connection.cursor()

    # Create bookings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            mobile TEXT NOT NULL,
            email TEXT,
            service TEXT NOT NULL,
            address TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            area TEXT,
            requirements TEXT,
            status TEXT DEFAULT 'Pending'
        )
    """)

    # Create owner table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS owner (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    # Create default owner account only if none exists
    cursor.execute("SELECT id FROM owner LIMIT 1")
    owner = cursor.fetchone()

    if owner is None:
        password_hash = generate_password_hash("CleanCare@123")

        cursor.execute("""
            INSERT INTO owner (username, password)
            VALUES (?, ?)
        """, ("owner", password_hash))

    connection.commit()
    connection.close()


# -----------------------------
# HOME PAGE
# -----------------------------
@app.route("/")
def home():
    return render_template("index.html")


# -----------------------------
# CUSTOMER BOOKING
# -----------------------------
@app.route("/booking", methods=["GET", "POST"])
def booking():

    if request.method == "GET":
        return render_template(
            "booking.html",
            booking_id=None,
            booking_submitted=False
        )

    name = request.form["name"].strip()
    mobile = request.form["mobile"].strip()
    email = request.form.get("email", "").strip()
    service = request.form["service"]
    address = request.form["address"].strip()
    date = request.form["date"]
    time = request.form["time"]
    area = request.form.get("area", "").strip()
    requirements = request.form.get("requirements", "").strip()

    connection = sqlite3.connect("cleancare.db")
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO bookings (
            name, mobile, email, service, address,
            date, time, area, requirements
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        name, mobile, email, service, address,
        date, time, area, requirements
    ))

    booking_id = cursor.lastrowid

    connection.commit()
    connection.close()

    return render_template(
        "booking.html",
        booking_id=booking_id,
        booking_submitted=True
    )


# -----------------------------
# OWNER LOGIN
# -----------------------------
@app.route("/owner-login", methods=["GET", "POST"])
def owner_login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = sqlite3.connect("cleancare.db")
        cursor = connection.cursor()

        cursor.execute("""
            SELECT username, password
            FROM owner
            WHERE username = ?
        """, (username,))

        owner = cursor.fetchone()
        connection.close()

        if owner and check_password_hash(owner[1], password):

            session.clear()
            session["owner_logged_in"] = True
            session["owner_username"] = owner[0]

            return redirect(url_for("admin"))

        return render_template(
            "owner_login.html",
            error="Invalid username or password"
        )

    return render_template("owner_login.html")


# -----------------------------
# OWNER DASHBOARD
# -----------------------------
@app.route("/admin")
def admin():

    if not session.get("owner_logged_in"):
        return redirect(url_for("owner_login"))

    connection = sqlite3.connect("cleancare.db")
    connection.row_factory = sqlite3.Row
    cursor = connection.cursor()

    cursor.execute("""
        SELECT * FROM bookings
        ORDER BY id DESC
    """)

    bookings = cursor.fetchall()
    connection.close()

    return render_template("admin.html", bookings=bookings)


# -----------------------------
# ACCEPT BOOKING
# Only Pending bookings can be accepted
# -----------------------------
@app.route("/admin/accept/<int:booking_id>")
def accept_booking(booking_id):

    if not session.get("owner_logged_in"):
        return redirect(url_for("owner_login"))

    connection = sqlite3.connect("cleancare.db")
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE bookings
        SET status = 'Accepted'
        WHERE id = ? AND status = 'Pending'
    """, (booking_id,))

    connection.commit()
    connection.close()

    return redirect(url_for("admin"))


# -----------------------------
# REJECT BOOKING
# Only Pending bookings can be rejected
# -----------------------------
@app.route("/admin/reject/<int:booking_id>")
def reject_booking(booking_id):

    if not session.get("owner_logged_in"):
        return redirect(url_for("owner_login"))

    connection = sqlite3.connect("cleancare.db")
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE bookings
        SET status = 'Rejected'
        WHERE id = ? AND status = 'Pending'
    """, (booking_id,))

    connection.commit()
    connection.close()

    return redirect(url_for("admin"))


# -----------------------------
# DELETE BOOKING
# Owner only
# -----------------------------
@app.route("/admin/delete/<int:booking_id>", methods=["POST"])
def delete_booking(booking_id):

    if not session.get("owner_logged_in"):
        return redirect(url_for("owner_login"))

    connection = sqlite3.connect("cleancare.db")
    cursor = connection.cursor()

    cursor.execute("""
        DELETE FROM bookings
        WHERE id = ?
    """, (booking_id,))

    connection.commit()
    connection.close()

    return redirect(url_for("admin"))


# -----------------------------
# CUSTOMER BOOKING STATUS
# Customers can check by booking ID
# Only Pending bookings can be cancelled
# -----------------------------
@app.route("/booking-status", methods=["GET", "POST"])
def booking_status():

    error = None
    booking = None
    message = None

    if request.method == "POST":

        booking_id = request.form.get("booking_id", "").strip()
        action = request.form.get("action", "check").strip()

        if not booking_id.isdigit():

            error = "Please enter a valid booking reference number."

        else:

            connection = sqlite3.connect("cleancare.db")
            cursor = connection.cursor()

            # Cancel only if the booking is still Pending
            if action == "cancel":

                cursor.execute("""
                    UPDATE bookings
                    SET status = 'Cancelled'
                    WHERE id = ? AND status = 'Pending'
                """, (int(booking_id),))

                if cursor.rowcount == 1:
                    connection.commit()
                    message = "Your booking has been cancelled successfully."
                else:
                    connection.rollback()
                    message = (
                        "Cancellation is not allowed. The booking may "
                        "already be accepted, rejected, or cancelled."
                    )

            cursor.execute("""
                SELECT id, status
                FROM bookings
                WHERE id = ?
            """, (int(booking_id),))

            booking = cursor.fetchone()
            connection.close()

            if booking is None:
                error = "Booking not found. Please check your reference number."
                message = None

    return render_template(
        "booking_status.html",
        booking=booking,
        error=error,
        message=message
    )


# -----------------------------
# RUN APPLICATION
# -----------------------------
if __name__ == "__main__":
    create_database()
    app.run(debug=True)
