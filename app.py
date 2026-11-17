from werkzeug.security import generate_password_hash, check_password_hash
from flask import Flask, render_template, request, redirect, url_for, flash, session
import mysql.connector
from decimal import Decimal, InvalidOperation
from functools import wraps

app = Flask(__name__)
app.secret_key = "real-estate-project-secret-key"


def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="@@@naman123",
        database="real_estate_db"
    )


# --------------------------------------------------
# HOME PAGE: SEARCH AND DISPLAY PROPERTIES
# --------------------------------------------------

# --------------------------------------------------
# LOGIN REQUIRED
# --------------------------------------------------
from functools import wraps


def login_required(route_function):

    @wraps(route_function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login to access this page.", "error")
            return redirect(url_for("login"))

        return route_function(*args, **kwargs)

    return wrapper

@app.route("/")
def home():
    city = request.args.get("city", "").strip()
    max_budget = request.args.get("max_budget", "").strip()
    rooms = request.args.get("rooms", "").strip()

    query = """
        SELECT
            p.property_id,
            p.title,
            p.property_type,
            p.listing_type,
            p.area_sqft,
            p.price,
            p.rooms,
            p.status,
            l.city,
            l.locality,
            a.name AS agent_name,
            a.phone AS agent_phone
        FROM Property p
        JOIN Location l ON p.location_id = l.location_id
        JOIN Agent a ON p.agent_id = a.agent_id
        WHERE p.status = 'Available'
    """

    params = []

    if city:
        query += " AND l.city LIKE %s"
        params.append("%" + city + "%")

    if max_budget:
        try:
            budget = Decimal(max_budget)

            if not budget.is_finite() or budget < 0:
                raise ValueError

            query += " AND p.price <= %s"
            params.append(budget)

        except (InvalidOperation, ValueError):
            return "Please enter a valid non-negative budget.", 400

    if rooms:
        try:
            room_count = int(rooms)

            if room_count < 0:
                raise ValueError

            query += " AND p.rooms = %s"
            params.append(room_count)

        except ValueError:
            return "Please enter a valid non-negative room count.", 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(query, params)
        properties = cursor.fetchall()

    except mysql.connector.Error:
        app.logger.exception("Could not load property listings")
        return "Unable to load properties. Please check the database connection.", 500

    finally:
        if cursor is not None:
            cursor.close()

        if connection is not None and connection.is_connected():
            connection.close()

    return render_template(
        "index.html",
        properties=properties,
        city=city,
        max_budget=max_budget,
        rooms=rooms
    )


# --------------------------------------------------
# ADD PROPERTY: DISPLAY FORM AND SAVE NEW LISTING
# --------------------------------------------------

@app.route("/add-property", methods=["GET", "POST"])
@login_required
def add_property():
    connection = None
    cursor = None

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        property_type = request.form.get("property_type", "").strip()
        listing_type = request.form.get("listing_type", "").strip()
        area_input = request.form.get("area_sqft", "").strip()
        price_input = request.form.get("price", "").strip()
        rooms_input = request.form.get("rooms", "").strip()

        city = request.form.get("city", "").strip()
        locality = request.form.get("locality", "").strip()
        address = request.form.get("address", "").strip() or None
        agent_input = request.form.get("agent_id", "").strip()

        allowed_types = {
            "Flat", "House", "Plot", "Room", "PG", "Hostel"
        }
        allowed_listing_types = {"Sale", "Rent"}

        if not title or not city or not locality:
            flash("Title, city and locality are required.", "error")
            return redirect(url_for("add_property"))

        if len(title) > 150 or len(city) > 80 or len(locality) > 100:
            flash("One or more text fields exceed their allowed length.", "error")
            return redirect(url_for("add_property"))

        if address is not None and len(address) > 255:
            flash("The address must be 255 characters or fewer.", "error")
            return redirect(url_for("add_property"))

        if property_type not in allowed_types:
            flash("Please select a valid property type.", "error")
            return redirect(url_for("add_property"))

        if listing_type not in allowed_listing_types:
            flash("Please select Sale or Rent.", "error")
            return redirect(url_for("add_property"))

        try:
            area_sqft = Decimal(area_input)
            price = Decimal(price_input)
            rooms = int(rooms_input)
            agent_id = int(agent_input)

            if (
                not area_sqft.is_finite()
                or not price.is_finite()
                or area_sqft <= 0
                or price < 0
                or rooms < 0
                or agent_id <= 0
            ):
                raise ValueError

            if (
                area_sqft >= Decimal("100000000")
                or price >= Decimal("10000000000")
                or area_sqft.as_tuple().exponent < -2
                or price.as_tuple().exponent < -2
            ):
                raise ValueError

        except (InvalidOperation, ValueError):
            flash(
                "Enter valid area, price, rooms and agent details. "
                "Area must be positive and price cannot be negative.",
                "error"
            )
            return redirect(url_for("add_property"))

        try:
            connection = get_db_connection()
            connection.start_transaction()
            cursor = connection.cursor(dictionary=True)

            # Check that the selected agent exists.
            cursor.execute(
                "SELECT agent_id FROM Agent WHERE agent_id = %s",
                (agent_id,)
            )

            if cursor.fetchone() is None:
                connection.rollback()
                flash("Selected agent was not found.", "error")
                return redirect(url_for("add_property"))

            # Reuse an existing location if the details match.
            cursor.execute(
                """
                SELECT location_id
                FROM Location
                WHERE city = %s
                  AND locality = %s
                  AND address <=> %s
                LIMIT 1
                """,
                (city, locality, address)
            )

            location = cursor.fetchone()

            if location:
                location_id = location["location_id"]

            else:
                cursor.execute(
                    """
                    INSERT INTO Location (city, locality, address)
                    VALUES (%s, %s, %s)
                    """,
                    (city, locality, address)
                )

                location_id = cursor.lastrowid

            # Save the new property.
            cursor.execute(
                """
                INSERT INTO Property (
                    agent_id,
                    location_id,
                    title,
                    property_type,
                    listing_type,
                    area_sqft,
                    price,
                    rooms,
                    status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Available')
                """,
                (
                    agent_id,
                    location_id,
                    title,
                    property_type,
                    listing_type,
                    area_sqft,
                    price,
                    rooms
                )
            )

            connection.commit()

            flash("Property added successfully!", "success")
            return redirect(url_for("home"))

        except mysql.connector.Error:
            if connection is not None and connection.is_connected():
                connection.rollback()

            app.logger.exception("Could not save property")

            flash(
                "The property could not be saved. "
                "Please check the database connection and try again.",
                "error"
            )

            return redirect(url_for("add_property"))

        finally:
            if cursor is not None:
                cursor.close()

            if connection is not None and connection.is_connected():
                connection.close()

    # Load agents for the Add Property form.
    agents = []
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT agent_id, name, phone FROM Agent ORDER BY name"
        )

        agents = cursor.fetchall()

    except mysql.connector.Error:
        app.logger.exception("Could not load agents")
        return "Unable to load agents. Please check the database connection.", 500

    finally:
        if cursor is not None:
            cursor.close()

        if connection is not None and connection.is_connected():
            connection.close()

    return render_template("add_property.html", agents=agents)


# --------------------------------------------------
# PROPERTY DETAILS: DISPLAY ONE PROPERTY
# --------------------------------------------------


@app.route("/property/<int:property_id>", methods=["GET", "POST"])
def property_details(property_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # ----------------------------------
        # POST: Save property inquiry
        # ----------------------------------

        if request.method == "POST":

            user_name = request.form.get("user_name", "").strip()
            phone = request.form.get("phone", "").strip()
            message = request.form.get("message", "").strip()

            # Validate form fields
            if not user_name or not phone or not message:

                flash("Please fill in all inquiry fields.", "error")

                return redirect(
                    url_for(
                        "property_details",
                        property_id=property_id
                    )
                )

            if len(user_name) > 100:
                flash("Name must be 100 characters or less.", "error")

                return redirect(
                    url_for(
                        "property_details",
                        property_id=property_id
                    )
                )

            if len(phone) > 20:
                flash("Phone number must be 20 characters or less.", "error")

                return redirect(
                    url_for(
                        "property_details",
                        property_id=property_id
                    )
                )

            if len(message) > 255:
                flash("Message must be 255 characters or less.", "error")

                return redirect(
                    url_for(
                        "property_details",
                        property_id=property_id
                    )
                )

            # Check whether property exists
            cursor.execute(
                """
                SELECT property_id
                FROM Property
                WHERE property_id = %s
                """,
                (property_id,)
            )

            property_exists = cursor.fetchone()

            if property_exists is None:

                return render_template(
                    "property_not_found.html"
                ), 404

            # Insert inquiry into MySQL
            cursor.execute(
                """
                INSERT INTO Inquiry
                    (property_id, user_name, phone, message)
                VALUES
                    (%s, %s, %s, %s)
                """,
                (
                    property_id,
                    user_name,
                    phone,
                    message
                )
            )

            connection.commit()

            flash(
                "Your inquiry has been submitted successfully!",
                "success"
            )

            return redirect(
                url_for(
                    "property_details",
                    property_id=property_id
                )
            )

        # ----------------------------------
        # GET: Fetch property details
        # ----------------------------------

        cursor.execute(
            """
            SELECT
                p.property_id,
                p.title,
                p.property_type,
                p.listing_type,
                p.area_sqft,
                p.price,
                p.rooms,
                p.status,
                l.city,
                l.locality,
                l.address,
                a.name AS agent_name,
                a.phone AS agent_phone,
                a.email AS agent_email

            FROM Property p

            JOIN Location l
                ON p.location_id = l.location_id

            JOIN Agent a
                ON p.agent_id = a.agent_id

            WHERE p.property_id = %s
            """,
            (property_id,)
        )

        property_data = cursor.fetchone()

        if property_data is None:

            return render_template(
                "property_not_found.html"
            ), 404

        return render_template(
            "property_details.html",
            property=property_data
        )

    except mysql.connector.Error:

        if connection is not None and connection.is_connected():
            connection.rollback()

        app.logger.exception(
            "Could not load property details or save inquiry"
        )

        return (
            "Unable to process your request. Please try again.",
            500
        )

    finally:

        if cursor is not None:
            cursor.close()

        if connection is not None and connection.is_connected():
            connection.close()


# IMPORTANT: Keep this block at the VERY END of app.py.
# All routes must be defined above it.


# --------------------------------------------------
# USER REGISTRATION
# --------------------------------------------------


# --------------------------------------------------
# USER LOGIN
# --------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter email and password.", "error")
            return redirect(url_for("login"))

        connection = None
        cursor = None

        try:

            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            query = """
                SELECT user_id, name, email, password, role, status
                FROM `User`
                WHERE email = %s
            """

            cursor.execute(query, (email,))
            user = cursor.fetchone()

            if user is None:
                flash("Invalid email or password.", "error")
                return redirect(url_for("login"))

            if not check_password_hash(user["password"], password):
                flash("Invalid email or password.", "error")
                return redirect(url_for("login"))

            if user["status"] != "Active":
                flash("Your account is not active yet.", "error")
                return redirect(url_for("login"))

            session["user_id"] = user["user_id"]
            session["name"] = user["name"]
            session["role"] = user["role"]

            flash("Login successful!", "success")

            return redirect(url_for("home"))

        except mysql.connector.Error:

            app.logger.exception("Login failed")

            flash("Unable to login. Please try again.", "error")

            return redirect(url_for("login"))

        finally:

            if cursor is not None:
                cursor.close()

            if connection is not None and connection.is_connected():
                connection.close()

    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "").strip()

        # Validate registration details
        if not name or not email or not password:
            flash("Please fill all required fields.", "error")
            return redirect(url_for("register"))

        if role not in ["Buyer", "Agent"]:
            flash("Please select a valid role.", "error")
            return redirect(url_for("register"))

        # Agent requires approval
        if role == "Agent":
            status = "Pending"
        else:
            status = "Active"

        # Hash password
        hashed_password = generate_password_hash(password)

        connection = None
        cursor = None

        try:

            connection = get_db_connection()
            cursor = connection.cursor()

            query = """
                INSERT INTO `User`
                (name, email, password, role, status)
                VALUES (%s, %s, %s, %s, %s)
            """

            cursor.execute(
                query,
                (
                    name,
                    email,
                    hashed_password,
                    role,
                    status
                )
            )

            connection.commit()

            if role == "Agent":

                flash(
                    "Registration submitted. Waiting for Admin approval.",
                    "success"
                )

            else:

                flash(
                    "Registration successful! Please login.",
                    "success"
                )

            return redirect(url_for("login"))

        except mysql.connector.IntegrityError:

            if connection is not None and connection.is_connected():
                connection.rollback()

            flash("This email is already registered.", "error")

            return redirect(url_for("register"))

        except mysql.connector.Error:

            if connection is not None and connection.is_connected():
                connection.rollback()

            app.logger.exception("Registration failed")

            flash("Unable to complete registration.", "error")

            return redirect(url_for("register"))

        finally:

            if cursor is not None:
                cursor.close()

            if connection is not None and connection.is_connected():
                connection.close()

    return render_template("register.html")


@app.route("/update-property", methods=["GET", "POST"])
@login_required
def update_listing_price():

    if request.method == "POST":

        property_id = request.form.get("property_id", "").strip()
        price_input = request.form.get("price", "").strip()

        # Validate Property ID and price
        try:
            property_id = int(property_id)
            new_price = Decimal(price_input)

            if (
                property_id <= 0
                or not new_price.is_finite()
                or new_price <= 0
                or new_price >= Decimal("10000000000")
                or new_price.as_tuple().exponent < -2
            ):
                flash("Please enter a valid Property ID and price.", "error")
                return redirect(url_for("update_listing_price"))

        except (ValueError, TypeError, InvalidOperation):
            flash("Please enter a valid Property ID and price.", "error")
            return redirect(url_for("update_listing_price"))

        connection = None
        cursor = None

        try:
            # Connect to MySQL
            connection = get_db_connection()
            cursor = connection.cursor()

            # Update property price
            query = """
                UPDATE Property
                SET price = %s
                WHERE property_id = %s
                  AND status = 'Available'
            """

            cursor.execute(query, (new_price, property_id))

            # Check whether property was updated
            if cursor.rowcount == 0:
                flash(
                    "Property not found or is not available.",
                    "error"
                )
                return redirect(url_for("update_listing_price"))

            # Save changes
            connection.commit()

            flash("Property price updated successfully!", "success")

            return redirect(url_for("home"))

        except mysql.connector.Error:

            if connection is not None and connection.is_connected():
                connection.rollback()

            app.logger.exception("Could not update property price")

            flash("Unable to update property price.", "error")

            return redirect(url_for("update_listing_price"))

        finally:

            if cursor is not None:
                cursor.close()

            if connection is not None and connection.is_connected():
                connection.close()

    return render_template("update_property.html")

@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out.", "success")

    return redirect(url_for("login"))
if __name__ == "__main__":
    app.run(debug=True)
