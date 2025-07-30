from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
import matplotlib.pyplot as plt

import os
from io import BytesIO
import base64

from flask import current_app as app
from .models import *
@app.route("/")
def home():
    return render_template("welcome.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        uname  = request.form.get("username")
        pwd    = request.form.get("password")

        usr = User_Info.query.filter_by(email=uname, password=pwd).first()
        if not usr:
            return render_template("login.html", msg="Invalid credentials")

        # 🔑  SAVE LOGIN STATE
        session["user_id"] = usr.id
        session["role"]    = usr.role          # 0 = admin, 1 = user

        # Redirect by role
        if usr.role == 0:
            return redirect(url_for("admin_dashboard"))
        else:
            return redirect(url_for("user_dashboard"))

    # GET  → show form
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            uname = request.form.get("username")
            pwd = request.form.get("password")
            fullname = request.form.get("fullname")
            address = request.form.get("address")
            pincode = request.form.get("pincode")
            usr=User_Info.query.filter_by(email=uname).first()
            if usr:
                return render_template("register.html", msg="Sorry username already exists")

            new_usr = User_Info(email=uname, password=pwd, fullname=fullname, address=address, pincode=pincode)
            db.session.add(new_usr)
            db.session.commit()
        except Exception as e:
            db.session.rollback()  # Rollback if an error occurs
            print(f"Error: {e}")
        finally:
            db.session.close()  # Close session to avoid locking
        return render_template("login.html", msg="Registration Successful")

        
    return render_template("register.html", msg="")

@app.route("/admin_dashboard", methods=["GET"])
def admin_dashboard():
    if "user_id" not in session or session.get("role") != 0:
        return redirect("/login")
    admin = User_Info.query.get(session["user_id"]) 

    lots = ParkingLot.query.all()

    query = request.args.get("user_query", "").strip()
    if query:
        users = User_Info.query.filter(User_Info.role == 1, User_Info.fullname.ilike(f"%{query}%")).all()
    else:
        users = User_Info.query.filter_by(role=1).all()

    return render_template("admin_dashboard.html", lots=lots, users=users, user_query=query, username=admin.fullname)


@app.route("/add_lot", methods=["GET", "POST"])
def add_lot():
    if request.method == "POST":
        try:
            # Get form inputs
            location_name = request.form.get("location_name")
            address = request.form.get("address")
            pincode = request.form.get("pincode")
            price = request.form.get("price")
            capacity = request.form.get("capacity")

            # Basic validation
            if not location_name or not address or not pincode or not price or not capacity:
                return render_template("add_lot.html", msg="Please fill all fields.")

            # Convert types safely
            price = float(price)
            capacity = int(capacity)

            # Create new ParkingLot instance
            new_lot = ParkingLot(
                location_name=location_name,
                address=address,
                pincode=pincode,
                price=price,
                capacity=capacity
            )
            db.session.add(new_lot)
            db.session.commit()

            # Auto-create ParkingSpots (status = 'A' for Available)
            for _ in range(capacity):
                spot = ParkingSpot(lot_id=new_lot.id, status='A')
                db.session.add(spot)

            db.session.commit()
            return redirect("/admin_dashboard")

        except Exception as e:
            db.session.rollback()
            import traceback
            traceback.print_exc()
            print("Error while adding lot:", e)
            return render_template("add_lot.html", msg="Error occurred while adding lot. Please try again.")
        finally:
            db.session.close()

    return render_template("add_lot.html", msg="")

@app.route("/delete_lot/<int:lot_id>", methods=["GET", "POST"])
def delete_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)

    if request.method == "POST":
        try:
            # Check if any spots are occupied
            occupied = any(spot.status == 'O' for spot in lot.spots)
            if occupied:
                return render_template("delete_lot.html", lot=lot, msg="Cannot delete. Some spots are occupied.")

            # Safe to delete
            db.session.delete(lot)
            db.session.commit()
            return redirect("/admin_dashboard")

        except Exception as e:
            db.session.rollback()
            print("Error deleting lot:", e)
            return render_template("delete_lot.html", lot=lot, msg="An error occurred while deleting the lot.")
        finally:
            db.session.close()

    return render_template("delete_lot.html", lot=lot, msg="")

@app.route("/edit_lot/<int:lot_id>", methods=["GET", "POST"])
def edit_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)
    if request.method == "POST":
        try:
            lot.location_name = request.form["location_name"]
            lot.address = request.form["address"]
            lot.pincode = request.form["pincode"]
            lot.price = float(request.form["price"])
            new_capacity = int(request.form["capacity"])

            # If capacity increased, add new spots
            if new_capacity > lot.capacity:
                for _ in range(new_capacity - lot.capacity):
                    db.session.add(ParkingSpot(lot_id=lot.id, status='A'))
            # If decreased, only allow if reduced spots are free
            elif new_capacity < lot.capacity:
                spots = ParkingSpot.query.filter_by(lot_id=lot.id, status='A').all()
                remove_count = lot.capacity - new_capacity
                if len(spots) < remove_count:
                    return render_template("edit_lot.html", lot=lot, msg="Cannot reduce capacity: not enough free spots.")
                for spot in spots[:remove_count]:
                    db.session.delete(spot)

            lot.capacity = new_capacity
            db.session.commit()
            return redirect("/admin_dashboard")

        except Exception as e:
            db.session.rollback()
            print("Error editing lot:", e)
            return render_template("edit_lot.html", lot=lot, msg="Error during update.")
    return render_template("edit_lot.html", lot=lot, msg="")

@app.route("/spot/<int:spot_id>", methods=["GET", "POST"])
def spot_detail(spot_id):
    spot = ParkingSpot.query.get_or_404(spot_id)
    if spot.status == 'A':
        # Deletion
        if request.method == "POST":
            db.session.delete(spot)
            db.session.commit()
            return redirect("/admin_dashboard")
        return render_template("spot_available.html", spot=spot)
    else:
        # Occupied: fetch reservation
        res = Reservation.query.filter_by(spot_id=spot.id, leaving_time=None).first()
        return render_template("spot_occupied.html", spot=spot, reservation=res)

@app.route("/users", methods=["GET"])
def view_users():
    if "user_id" not in session or session.get("role") != 0:
        return redirect("/login")

    query = request.args.get("q", "").strip()

    if query:
        users = User_Info.query.filter(
            User_Info.role == 1,
            User_Info.fullname.ilike(f"%{query}%")
        ).all()
    else:
        users = User_Info.query.filter_by(role=1).all()

    return render_template("users.html", users=users, query=query)


@app.route("/user_dashboard", methods=["GET"])
def user_dashboard():
    if "user_id" not in session or session.get("role") != 1:
        return redirect("/login")

    user = User_Info.query.get(session["user_id"])
    q = request.args.get("q", "").strip()

    # 🔍 Show all lots by default or filtered if search query exists
    if q:
        lots = ParkingLot.query.filter(
            (ParkingLot.location_name.ilike(f"%{q}%")) |
            (ParkingLot.pincode.ilike(f"%{q}%"))
        ).all()
    else:
        lots = ParkingLot.query.all()

    # 🧾 Get user’s own reservation history
    reservations = Reservation.query.filter_by(
        user_id=session["user_id"]
    ).order_by(Reservation.parking_time.desc()).all()

    # 📊 Prepare lot data with availability counts
    lot_data = []
    for lot in lots:
        total_spots = len(lot.spots)
        occupied_spots = sum(1 for spot in lot.spots if spot.status == 'O')
        available_spots = total_spots - occupied_spots

        lot_data.append({
            'id': lot.id,
            'location_name' : lot.location_name,
            'address': lot.address,
            'availability': available_spots
        })

    return render_template(
        "user_dashboard.html",
        reservations=reservations,
        lots=lot_data,  # 👈 sending as 'lots'
        q=q,
        username=user.fullname
    )



    
@app.route("/book_spot/<int:lot_id>", methods=["GET", "POST"])
def book_spot(lot_id):
    if 'user_id' not in session or session.get('role') != 1:
        return redirect("/login")

    lot = ParkingLot.query.get_or_404(lot_id)

    # first available spot:
    spot = ParkingSpot.query.filter_by(lot_id=lot.id, status='A').first()
    if not spot:
        flash("No free spots in this lot.")
        return redirect("/user_dashboard")

    return render_template("book_spot.html", lot=lot, spot=spot)

@app.route("/reserve_spot", methods=["POST"])
def reserve_spot():
    if 'user_id' not in session or session.get('role') != 1:
        return redirect("/login")

    spot_id = int(request.form["spot_id"])
    vehicle_number = request.form["vehicle_number"].strip().upper()

    spot = ParkingSpot.query.get_or_404(spot_id)
    if spot.status == 'O':
        flash("Spot already occupied.")
        return redirect("/user_dashboard")

    # mark spot occupied
    spot.status = 'O'

    res = Reservation(user_id=session['user_id'],
                      spot_id=spot.id,
                      vehicle_number=vehicle_number,
                      parking_time=datetime.utcnow(),
                      cost_per_hour=spot.lot.price)
    db.session.add(res)
    db.session.commit()

    flash("Spot reserved successfully!")
    return redirect("/user_dashboard")


@app.route("/release/<int:reservation_id>", methods=["GET", "POST"])
def release(reservation_id):
    if 'user_id' not in session or session.get('role') != 1:
        return redirect("/login")

    res = Reservation.query.get_or_404(reservation_id)
    if res.user_id != session["user_id"]:
        abort(403)

    # Already released?
    if res.leaving_time:
        flash("Reservation already closed.")
        return redirect("/user_dashboard")

    if request.method == "POST":
        res.leaving_time = datetime.utcnow()
        hours = (res.leaving_time - res.parking_time).total_seconds() / 3600
        hours = max(hours, 0.25)         # 15‑min minimum
        res.total_cost = round(hours * res.cost_per_hour, 2)
        res.spot.status = 'A'
        db.session.commit()
        flash(f"Spot released! Total ₹{res.total_cost}")
        return redirect("/user_dashboard")

    # GET → show confirmation page
    est_hours = 1
    est_cost = res.cost_per_hour * est_hours
    return render_template("release_spot.html",
                           res=res,
                           est_cost=est_cost)


 
@app.route("/admin_summary")
def admin_summary():
    if "user_id" not in session or session.get("role") != 0:
        return redirect("/login")

    lots = ParkingLot.query.all()

    lot_names = []
    available_counts = []
    occupied_counts = []
    revenues = []

    for lot in lots:
        available = sum(1 for s in lot.spots if s.status == "A")
        occupied = sum(1 for s in lot.spots if s.status == "O")
        revenue = 0
        for spot in lot.spots:
            for res in spot.reservations:
                if res.total_cost:
                    revenue += res.total_cost

        lot_names.append(lot.location_name)
        available_counts.append(available)
        occupied_counts.append(occupied)
        revenues.append(revenue)

    # 🟢 Chart 1: Stacked bar – Occupied vs Available
    fig1, ax1 = plt.subplots(figsize=(8, 5))
    x = range(len(lot_names))
    ax1.bar(x, available_counts, label="Available", color="green")
    ax1.bar(x, occupied_counts, bottom=available_counts, label="Occupied", color="red")
    ax1.set_xticks(x)
    ax1.set_xticklabels(lot_names, rotation=30, ha="right")
    ax1.set_ylabel("Number of Spots")
    ax1.set_title("Parking Spots: Available vs Occupied")
    ax1.legend()
    fig1.tight_layout()

    img1 = BytesIO()
    plt.savefig(img1, format="png")
    img1.seek(0)
    chart1 = base64.b64encode(img1.read()).decode()
    plt.close()

    # 🟢 Chart 2: Revenue per lot
    fig2, ax2 = plt.subplots(figsize=(8, 5))
    ax2.bar(lot_names, revenues, color="skyblue")
    ax2.set_xticklabels(lot_names, rotation=30, ha="right")
    ax2.set_ylabel("Revenue (₹)")
    ax2.set_title("Revenue by Lot")
    fig2.tight_layout()

    img2 = BytesIO()
    plt.savefig(img2, format="png")
    img2.seek(0)
    chart2 = base64.b64encode(img2.read()).decode()
    plt.close()

    return render_template("summary.html", chart1=chart1, chart2=chart2)


@app.route("/user_summary")
def user_summary():
    if "user_id" not in session or session.get("role") != 0:
        return redirect("/login")

    users = User_Info.query.filter(User_Info.role == 1).all()
    user_names = []
    reservation_counts = []
    total_costs = []

    for user in users:
        res_list = [r for r in user.reservations if r.total_cost]
        total_cost = sum(r.total_cost for r in res_list)
        count = len(res_list)

        user_names.append(user.email)
        reservation_counts.append(count)
        total_costs.append(total_cost)

    if not any(reservation_counts):
        return render_template("user_summary.html", no_data=True)

    # 🟢 Chart: 2 plots side by side — count and total cost
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    ax1.bar(user_names, reservation_counts, color="orange")
    ax1.set_title("Reservations Used per User")
    ax1.set_ylabel("Reservations")
    ax1.set_xticklabels(user_names, rotation=30, ha="right")

    ax2.bar(user_names, total_costs, color="purple")
    ax2.set_title("Total Spent per User")
    ax2.set_ylabel("₹ Spent")
    ax2.set_xticklabels(user_names, rotation=30, ha="right")

    fig.tight_layout()

    img = BytesIO()
    plt.savefig(img, format="png")
    img.seek(0)
    chart_url = base64.b64encode(img.read()).decode()
    plt.close()

    return render_template("user_summary.html", chart_url=chart_url, no_data=False)


@app.route("/my_summary")
def my_summary():
    if "user_id" not in session or session.get("role") != 1:
        return redirect("/login")

    user = User_Info.query.get(session["user_id"])
    reservations = [r for r in user.reservations if r.total_cost]

    if not reservations:
        return render_template("my_summary.html", no_data=True)

    costs = [r.total_cost for r in reservations]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.hist(costs, bins=5, color="skyblue")
    ax.set_title(f"Cost Distribution for {user.email}")
    ax.set_xlabel("Cost per Reservation (₹)")
    ax.set_ylabel("Frequency")

    img = BytesIO()
    plt.savefig(img, format="png")
    img.seek(0)
    chart_url = base64.b64encode(img.read()).decode()
    plt.close()

    return render_template("my_summary.html", chart_url=chart_url, no_data=False)


import os


def current_ist():
    return datetime.now(ZoneInfo("Asia/Kolkata"))

