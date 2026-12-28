from flask import Flask, render_template, request, jsonify
from datetime import datetime, date
import json
import os
import secrets

app = Flask(__name__)

# ---------------- HOTEL SETTINGS ----------------
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "hotel123")

BOOKING_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "bookings.json"
)

ROOMS = {
    "standard": {
        "name": "Standard Room",
        "price": 2500,
        "total": 5,
        "amenities": "Free Wi-Fi, Queen Bed, AC, TV"
    },
    "deluxe": {
        "name": "Deluxe Room",
        "price": 4000,
        "total": 3,
        "amenities": "Free Wi-Fi, King Bed, City View, Breakfast Included"
    },
    "suite": {
        "name": "Executive Suite",
        "price": 6500,
        "total": 2,
        "amenities": "Free Wi-Fi, Living Area, Jacuzzi, Breakfast & Airport Pickup"
    }
}

# ---------------- DATABASE ----------------
def load_bookings():
    if not os.path.exists(BOOKING_FILE):
        return []
    try:
        with open(BOOKING_FILE, "r") as file:
            data = json.load(file)
            return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []

def save_bookings(bookings):
    with open(BOOKING_FILE, "w") as file:
        json.dump(bookings, file, indent=4)

# ---------------- DATE & AVAILABILITY ----------------
def parse_dates(checkin_str, checkout_str):
    try:
        checkin = datetime.strptime(checkin_str, "%Y-%m-%d").date()
        checkout = datetime.strptime(checkout_str, "%Y-%m-%d").date()
    except ValueError:
        return None, None, "Invalid date format. Please use YYYY-MM-DD."

    if checkin < date.today():
        return None, None, "Check-in date cannot be in the past."
    if checkout <= checkin:
        return None, None, "Check-out date must be after check-in date."
    return checkin, checkout, None

def get_available_count(room_key, checkin, checkout):
    bookings = load_bookings()
    booked = 0
    for b in bookings:
        if b.get("status") == "Cancelled" or b.get("room_key") != room_key:
            continue
        b_in = datetime.strptime(b["checkin"], "%Y-%m-%d").date()
        b_out = datetime.strptime(b["checkout"], "%Y-%m-%d").date()
        if checkin < b_out and checkout > b_in:
            booked += 1
    return max(0, ROOMS[room_key]["total"] - booked)

# ---------------- ROUTES ----------------
@app.route("/")
def home():
    return render_template("index.html", rooms=ROOMS)

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    msg = data.get("message", "").strip().lower()

    if any(w in msg for w in ["hi", "hello", "hey"]):
        reply = (
            "Welcome to Grand Horizon Hotel! I can help you with:\n"
            "• Room types & prices (type 'rooms')\n"
            "• Check availability (type 'availability')\n"
            "• Book a room (use the quick form or type 'book')\n"
            "• Check/cancel a booking (type your Booking ID like 'BK-XXXX')"
        )
    elif "room" in msg or "price" in msg or "rate" in msg:
        lines = [
            f"• {r['name']}: ₹{r['price']}/night ({r['amenities']})"
            for r in ROOMS.values()
        ]
        reply = "Here are our available room categories:\n" + "\n".join(lines)
    elif "amenity" in msg or "amenities" in msg or "wifi" in msg or "breakfast" in msg:
        reply = "All rooms include high-speed Wi-Fi, 24/7 room service, and parking. Deluxe & Suite include complimentary breakfast."
    elif "checkin" in msg or "check-in" in msg or "checkout" in msg or "time" in msg:
        reply = "Standard Check-in is at 2:00 PM and Check-out is at 11:00 AM."
    elif "book" in msg or "availability" in msg:
        reply = "Fill in your name, phone number, room type, and dates in the Quick Room Booking panel to confirm instantly!"
    elif "bk-" in msg:
        bookings = load_bookings()
        found = next((b for b in bookings if str(b.get("id", "")).lower() in msg), None)
        if found:
            reply = (
                f"Booking {found['id']} ({found['status']}):\n"
                f"Guest: {found['guest_name']} | Room: {found['room_name']}\n"
                f"Dates: {found['checkin']} to {found['checkout']} | Total: ₹{found['total_price']}"
            )
        else:
            reply = "I couldn't find a booking with that ID. Please double-check your Booking ID."
    else:
        reply = "I can help with room rates, check-in times, booking a stay, or checking a Booking ID (e.g., BK-A1B2). What would you like to do?"

    return jsonify({"reply": reply})

@app.route("/api/book", methods=["POST"])
def book_room():
    data = request.get_json(silent=True) or {}
    guest_name = data.get("guest_name", "").strip()
    phone = data.get("phone", "").strip()
    room_key = data.get("room_key", "").strip()
    checkin_str = data.get("checkin", "").strip()
    checkout_str = data.get("checkout", "").strip()

    if not guest_name or not phone or room_key not in ROOMS:
        return jsonify({"error": "Please provide valid guest details and room type."}), 400

    checkin, checkout, err = parse_dates(checkin_str, checkout_str)
    if err:
        return jsonify({"error": err}), 400

    if get_available_count(room_key, checkin, checkout) <= 0:
        return jsonify({"error": f"Sorry, no {ROOMS[room_key]['name']}s are available for those dates."}), 409

    nights = (checkout - checkin).days
    total_price = nights * ROOMS[room_key]["price"]
    booking_id = "BK-" + secrets.token_hex(2).upper()

    new_booking = {
        "id": booking_id,
        "guest_name": guest_name,
        "phone": phone,
        "room_key": room_key,
        "room_name": ROOMS[room_key]["name"],
        "checkin": checkin_str,
        "checkout": checkout_str,
        "nights": nights,
        "total_price": total_price,
        "status": "Confirmed"
    }

    bookings = load_bookings()
    bookings.append(new_booking)
    save_bookings(bookings)

    return jsonify({
        "message": f"Booking confirmed! Your ID is {booking_id}.",
        "booking": new_booking
    })

@app.route("/api/cancel", methods=["POST"])
def cancel_booking():
    data = request.get_json(silent=True) or {}
    raw_id = data.get("booking_id", "").strip().upper()
    if not raw_id:
        return jsonify({"error": "Please enter a Booking ID."}), 400

    booking_id = raw_id if raw_id.startswith("BK-") else f"BK-{raw_id}"
    bookings = load_bookings()

    for b in bookings:
        if str(b.get("id", "")).upper() == booking_id:
            if b.get("status") == "Cancelled":
                return jsonify({"error": f"Booking {booking_id} is already cancelled."}), 400
            b["status"] = "Cancelled"
            save_bookings(bookings)
            return jsonify({"message": f"Booking {booking_id} has been cancelled."})

    return jsonify({"error": f"Booking ID {booking_id} not found."}), 404

@app.route("/api/admin/dashboard", methods=["POST"])
def admin_dashboard():
    data = request.get_json(silent=True) or {}
    password = (data.get("password") or "").strip()

    if password != ADMIN_PASSWORD:
        return jsonify({"error": "Invalid admin password."}), 401

    bookings = load_bookings()
    revenue = sum(
        b.get("total_price", 0)
        for b in bookings
        if b.get("status") == "Confirmed"
    )
    return jsonify({"bookings": bookings, "total_revenue": revenue})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)