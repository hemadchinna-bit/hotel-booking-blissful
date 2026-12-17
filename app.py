from datetime import datetime, date, timezone
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from config import Config
from db import (
    init_db,
    fetch_all,
    fetch_one,
    insert_row,
    update_rows,
    is_room_available,
)

app = Flask(__name__)
app.config.from_object(Config)
init_db()


def login_required(role: str | None = None):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("Unauthorized access.", "danger")
                return redirect(url_for("index"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator


@app.route("/")
def index():
    rooms = fetch_all("rooms", order_by="price_per_night")
    return render_template("index.html", rooms=rooms)


@app.route("/rooms")
def rooms():
    category = request.args.get("category")
    filters = {"category": category} if category else None
    all_rooms = fetch_all("rooms", filters=filters, order_by="price_per_night")
    return render_template("rooms.html", rooms=all_rooms)


@app.route("/rooms/<room_id>")
def room_detail(room_id):
    room = fetch_one("rooms", {"id": room_id})
    if not room:
        return render_template("404.html"), 404
    return render_template("room_detail.html", room=room)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if fetch_one("users", {"email": email}):
            flash("Email is already registered.", "danger")
            return redirect(url_for("register"))
        user_id = insert_row("users", {
            "name": name,
            "email": email,
            "password_hash": generate_password_hash(password),
            "role": "guest",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        session["user_id"] = user_id
        session["user_name"] = name
        session["role"] = "guest"
        flash("Account created successfully!", "success")
        return redirect(url_for("dashboard"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = fetch_one("users", {"email": email})
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


@app.route("/book/<room_id>", methods=["GET", "POST"])
@login_required()
def book_room(room_id):
    room = fetch_one("rooms", {"id": room_id})
    if not room:
        return render_template("404.html"), 404
    if request.method == "POST":
        check_in = request.form.get("check_in", "")
        check_out = request.form.get("check_out", "")
        guests = int(request.form.get("guests", 1))
        d_in = date.fromisoformat(check_in)
        d_out = date.fromisoformat(check_out)
        nights = (d_out - d_in).days
        if nights <= 0:
            flash("Check-out must be after check-in.", "danger")
            return redirect(url_for("book_room", room_id=room_id))
        if not is_room_available(room_id, check_in, check_out):
            flash("Room is not available for those dates.", "warning")
            return redirect(url_for("book_room", room_id=room_id))
        total_price = round(nights * float(room["price_per_night"]), 2)
        booking_id = insert_row("bookings", {
            "user_id": session["user_id"],
            "room_id": room_id,
            "check_in": check_in,
            "check_out": check_out,
            "guests": guests,
            "total_price": total_price,
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        return redirect(url_for("payment", booking_id=booking_id))
    return render_template("booking.html", room=room)


@app.route("/payment/<booking_id>", methods=["GET", "POST"])
@login_required()
def payment(booking_id):
    booking = fetch_one("bookings", {"id": booking_id, "user_id": session["user_id"]})
    if not booking:
        return render_template("404.html"), 404
    if request.method == "POST":
        method = request.form.get("method", "card")
        insert_row("payments", {
            "booking_id": booking_id,
            "amount": float(booking["total_price"]),
            "method": method,
            "status": "paid",
            "paid_at": datetime.now(timezone.utc).isoformat(),
        })
        update_rows("bookings", {"id": booking_id}, {"status": "confirmed"})
        return redirect(url_for("confirmation", booking_id=booking_id))
    room = fetch_one("rooms", {"id": booking["room_id"]})
    return render_template("payment.html", booking=booking, room=room)


@app.route("/confirmation/<booking_id>")
@login_required()
def confirmation(booking_id):
    booking = fetch_one("bookings", {"id": booking_id, "user_id": session["user_id"]})
    if not booking:
        return render_template("404.html"), 404
    room = fetch_one("rooms", {"id": booking["room_id"]})
    return render_template("confirmation.html", booking=booking, room=room)


@app.route("/dashboard")
@login_required()
def dashboard():
    bookings = fetch_all("bookings", {"user_id": session["user_id"]}, order_by="created_at")
    return render_template("dashboard.html", bookings=bookings)


@app.route("/admin")
@login_required(role="admin")
def admin_dashboard():
    rooms = fetch_all("rooms")
    bookings = fetch_all("bookings", order_by="created_at")
    return render_template("admin_dashboard.html", rooms=rooms, bookings=bookings)


@app.route("/admin/rooms/add", methods=["POST"])
@login_required(role="admin")
def admin_add_room():
    insert_row("rooms", {
        "name": request.form.get("name", "").strip(),
        "category": request.form.get("category", "Standard").strip(),
        "price_per_night": float(request.form.get("price_per_night", 100)),
        "capacity": int(request.form.get("capacity", 2)),
        "description": request.form.get("description", "").strip(),
        "amenities": request.form.get("amenities", "Wi-Fi, AC").strip(),
        "status": "available",
    })
    flash("Room added.", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
