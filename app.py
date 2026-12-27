from html import escape
from io import BytesIO
import os
import re
import calendar
from datetime import date, datetime, time, timedelta
from flask import Flask, flash, redirect, render_template, request, send_file, session, url_for
from flask_migrate import Migrate
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
    Admin,
    Appointment,
    Consultation,
    Department,
    Details,
    Doctor,
    HospitalSettings,
    Notification,
    Patient,
    Prescription,
    Receptionist,
    Specialization,
    db,
)


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend", "templates"))
STATIC_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend", "static"))


app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR)

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'doctor_app.db')}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "development-only-secret")

db.init_app(app)
migrate = Migrate(app, db)


def required_form_fields(*fields):
    missing = [field for field in fields if not request.form.get(field, "").strip()]
    if missing:
        flash("Please complete all required fields.", "error")
        return False
    return True


def role_dashboard_url(role):
    endpoints = {
        "admin": "admin_home",
        "doctor": "doctor_dashboard",
        "patient": "patient_dashboard",
        "receptionist": "receptionist_dashboard",
    }
    return url_for(endpoints.get(role, "home"))


def add_appointment_notification(appointment, event_type, title, message):
    db.session.add(
        Notification(
            patient_id=appointment.patient_id,
            appointment_id=appointment.id,
            event_type=event_type,
            title=title,
            message=message,
        )
    )


def valid_registration_fields(require_age=True):
    """Validate values that HTML input constraints cannot enforce safely."""
    if require_age:
        try:
            age = int(request.form.get("age", ""))
        except (TypeError, ValueError):
            flash("Please enter a valid age.", "error")
            return False

        if not 1 <= age <= 120:
            flash("Age must be between 1 and 120.", "error")
            return False

    if len(request.form.get("password", "")) < 8:
        flash("Password must be at least 8 characters long.", "error")
        return False

    return True


def valid_age():
    try:
        age = int(request.form.get("age", ""))
    except (TypeError, ValueError):
        flash("Please enter a valid age.", "error")
        return False

    if not 1 <= age <= 120:
        flash("Age must be between 1 and 120.", "error")
        return False
    return True


def validate_month(value):
    if not value:
        return None
    if (
        len(value) != 7
        or value[4] != "-"
        or not value[:4].isdigit()
        or not value[5:].isdigit()
        or not 1 <= int(value[5:]) <= 12
    ):
        raise ValueError
    return value


def valid_patient_fields():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    mobile = request.form.get("mobile_number", "").strip()
    gender = request.form.get("gender", "").strip()

    if not re.fullmatch(r"[A-Za-z][A-Za-z\s.'-]*", name):
        flash("Please enter a valid patient name.", "error")
        return False
    if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email):
        flash("Please enter a valid email address.", "error")
        return False
    if not re.fullmatch(r"[6-9][0-9]{9}", mobile):
        flash("Mobile number must contain 10 digits and start with 6, 7, 8, or 9.", "error")
        return False
    if re.search(r"0{4}", mobile):
        flash("Mobile number cannot contain four consecutive zeros.", "error")
        return False
    if Patient.query.filter_by(mobile_number=mobile).first() is not None:
        flash("That mobile number is already registered.", "error")
        return False
    if gender not in {"Male", "Female"}:
        flash("Gender must be Male or Female.", "error")
        return False
    return True


def valid_patient_values(exclude_patient_id=None):
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    mobile = request.form.get("mobile_number", "").strip()
    gender = request.form.get("gender", "").strip()

    if not re.fullmatch(r"[A-Za-z][A-Za-z\s.'-]*", name):
        flash("Please enter a valid patient name.", "error")
        return False
    if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email):
        flash("Please enter a valid email address.", "error")
        return False
    if not re.fullmatch(r"[6-9][0-9]{9}", mobile):
        flash("Mobile number must contain 10 digits and start with 6, 7, 8, or 9.", "error")
        return False
    if re.search(r"0{4}", mobile):
        flash("Mobile number cannot contain four consecutive zeros.", "error")
        return False
    duplicate_email = Details.query.filter(
        Details.email == email.lower(),
        Details.id != exclude_patient_id,
    ).first()
    duplicate_mobile = Patient.query.filter(
        Patient.mobile_number == mobile,
        Patient.id != exclude_patient_id,
    ).first()
    if duplicate_email or duplicate_mobile:
        flash("That email or mobile number is already registered.", "error")
        return False
    if gender not in {"Male", "Female"}:
        flash("Gender must be Male or Female.", "error")
        return False
    return True


def valid_mobile_number():
    mobile = request.form.get("mobile_number", "").strip()
    if not re.fullmatch(r"[0-9]{10}", mobile):
        flash("Mobile number must contain exactly 10 digits.", "error")
        return False
    return True


def next_patient_id():
    highest_id = 1000
    patient_ids = Patient.query.with_entities(Patient.patient_id).all()
    for (patient_id,) in patient_ids:
        match = re.fullmatch(r"PAT-(\d+)", patient_id or "")
        if match:
            highest_id = max(highest_id, int(match.group(1)))
    return f"PAT-{highest_id + 1}"


def next_receptionist_id():
    highest_id = 1000
    receptionist_ids = Receptionist.query.with_entities(Receptionist.receptionist_id).all()
    for (receptionist_id,) in receptionist_ids:
        match = re.fullmatch(r"REC-(\d+)", receptionist_id or "")
        if match:
            highest_id = max(highest_id, int(match.group(1)))
    return f"REC-{highest_id + 1}"


def next_department_id():
    highest_id = 1000
    department_ids = Department.query.with_entities(Department.department_id).all()
    for (department_id,) in department_ids:
        match = re.fullmatch(r"DEPT-(\d+)", department_id or "")
        if match:
            highest_id = max(highest_id, int(match.group(1)))
    return f"DEPT-{highest_id + 1}"


def valid_receptionist_values(exclude_receptionist_id=None):
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    mobile = request.form.get("mobile_number", "").strip()

    if not re.fullmatch(r"[A-Za-z][A-Za-z\s.'-]*", name):
        flash("Please enter a valid receptionist name.", "error")
        return False
    if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email):
        flash("Please enter a valid email address.", "error")
        return False
    if not re.fullmatch(r"[0-9]{10}", mobile):
        flash("Mobile number must contain exactly 10 digits.", "error")
        return False
    duplicate_email = Details.query.filter(
        Details.email == email.lower(),
        Details.id != exclude_receptionist_id,
    ).first()
    duplicate_mobile = Receptionist.query.filter(
        Receptionist.mobile_number == mobile,
        Receptionist.id != exclude_receptionist_id,
    ).first()
    duplicate_id = Receptionist.query.filter(
        Receptionist.receptionist_id == request.form.get("receptionist_id", "").strip(),
        Receptionist.id != exclude_receptionist_id,
    ).first()
    if duplicate_email or duplicate_mobile or duplicate_id:
        flash("That email, receptionist ID, or mobile number is already registered.", "error")
        return False
    return True


def add_details(
    model,
    duplicate_message="That email or ID is already registered.",
    **fields,
):
    age_value = request.form.get("age", "").strip()
    details = model(
        name=request.form["name"].strip(),
        email=request.form["email"].strip().lower(),
        age=int(age_value) if age_value else None,
        password=generate_password_hash(request.form["password"]),
        **fields,
    )
    db.session.add(details)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(duplicate_message, "error")
        return False

    flash(f"{model.__name__} registered successfully.", "success")
    return True


def require_admin():
    if session.get("role") != "admin":
        flash("Please log in as an admin to manage doctor accounts.", "error")
        return False
    return True


def handle_login(allowed_roles, template):
    if request.method == "POST":
        login_value = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        user = Details.query.filter_by(email=login_value.lower()).first()

        if user is None and allowed_roles == {"patient"}:
            user = Patient.query.filter_by(patient_id=login_value.upper()).first()
        if user is None and allowed_roles == {"receptionist"}:
            user = Receptionist.query.filter_by(
                receptionist_id=login_value.upper()
            ).first()

        if (
            user is None
            or user.role not in allowed_roles
            or not check_password_hash(user.password, password)
        ):
            flash("Invalid email or password.", "error")
            return redirect(request.path)
        if not getattr(user, "is_active", True):
            flash("This account is inactive. Contact the administrator.", "error")
            return redirect(request.path)

        session.clear()
        session["user_id"] = user.id
        session["user_name"] = user.name
        session["role"] = user.role
        flash(f"Welcome, {user.name}.", "success")
        return redirect(role_dashboard_url(user.role))

    return render_template(template)


@app.route("/login", methods=["GET", "POST"])
def login():
    return handle_login({"patient"}, "login.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    return handle_login({"admin"}, "admin_login.html")


@app.route("/doctor/login", methods=["GET", "POST"])
def doctor_login():
    return handle_login({"doctor"}, "doctor_login.html")


@app.route("/receptionist/login", methods=["GET", "POST"])
def receptionist_login():
    return handle_login({"receptionist"}, "receptionist_login.html")


@app.route("/logout")
def logout():
    role = session.get("role")
    session.clear()
    flash("You have been logged out.", "success")
    login_pages = {
        "admin": "admin_login",
        "doctor": "doctor_login",
        "patient": "login",
        "receptionist": "receptionist_login",
    }
    return redirect(url_for(login_pages.get(role, "home")))


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    role = session.get("role")
    if role not in {"admin", "doctor", "patient", "receptionist"}:
        session.clear()
        flash("Please log in to continue.", "error")
        return redirect(url_for("home"))

    return redirect(role_dashboard_url(role))


def render_role_dashboard(expected_role, model, template):
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != expected_role:
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(model, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    dashboard_data = {}
    if expected_role == "admin":
        dashboard_data["departments"] = Department.query.order_by(Department.name).all()
    if expected_role == "patient":
        dashboard_data["appointments"] = Appointment.query.filter_by(
            patient_id=profile.id
        ).order_by(Appointment.appointment_date, Appointment.appointment_time).all()
        dashboard_data["appointment_records_heading"] = "Your Appointments"
        dashboard_data["patient_search_query"] = request.args.get("q", "").strip()
        search_query = dashboard_data["patient_search_query"]
        dashboard_data["patient_search_results"] = []
        if search_query:
            search_term = f"%{search_query}%"
            matching_patient = Patient.query.filter(
                Patient.id == profile.id,
                db.or_(
                    Patient.name.ilike(search_term),
                    Patient.patient_id.ilike(search_term),
                ),
            ).first()
            dashboard_data["patient_search_results"] = (
                [matching_patient] if matching_patient is not None else []
            )
        dashboard_data["available_doctors"] = Doctor.query.filter_by(
            is_available=True
        ).order_by(Doctor.name).all()
        today = date.today()
        dashboard_data["completed_appointments"] = Appointment.query.filter(
            Appointment.patient_id == profile.id,
            Appointment.status == "completed",
        ).count()
        dashboard_data["upcoming_appointments"] = Appointment.query.filter(
            Appointment.patient_id == profile.id,
            Appointment.appointment_date >= today,
            Appointment.status.in_(("scheduled", "confirmed", "not_confirmed")),
        ).count()
        dashboard_data["prescriptions_count"] = Prescription.query.filter_by(
            patient_id=profile.id
        ).count()
        dashboard_data["today"] = today.isoformat()
    elif expected_role == "doctor":
        dashboard_data["appointments"] = Appointment.query.filter_by(
            doctor_id=profile.id
        ).order_by(
            Appointment.appointment_date, Appointment.appointment_time
        ).all()
        dashboard_data["appointment_records_heading"] = "All Appointments"
    elif expected_role == "receptionist":
        dashboard_data["appointments"] = Appointment.query.order_by(
            Appointment.appointment_date, Appointment.appointment_time
        ).all()
        dashboard_data["appointment_records_heading"] = "Appointment Records"

    return render_template(
        template,
        profile=profile,
        dashboard_endpoint=f"{expected_role}_dashboard",
        **dashboard_data,
    )


@app.route("/admin/dashboard")
def admin_dashboard():
    return render_role_dashboard("admin", Admin, "admin_dashboard.html")


@app.route("/admin/home")
def admin_home():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "admin":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Admin, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    male_patient_count = Patient.query.filter(
        db.func.lower(Patient.gender) == "male"
    ).count()
    female_patient_count = Patient.query.filter(
        db.func.lower(Patient.gender) == "female"
    ).count()
    other_patient_count = Patient.query.count() - male_patient_count - female_patient_count
    available_doctor_count = Doctor.query.filter_by(is_available=True).count()
    unavailable_doctor_count = Doctor.query.filter_by(is_available=False).count()

    return render_template(
        "admin_home.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        doctor_count=Doctor.query.count(),
        patient_count=Patient.query.count(),
        receptionist_count=Receptionist.query.count(),
        male_patient_count=male_patient_count,
        female_patient_count=female_patient_count,
        other_patient_count=other_patient_count,
        available_doctor_count=available_doctor_count,
        unavailable_doctor_count=unavailable_doctor_count,
    )


def render_admin_directory(title, description, records, columns, empty_message):
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "admin":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Admin, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    return render_template(
        "admin_directory.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        page_title=title,
        page_description=description,
        records=records,
        columns=columns,
        empty_message=empty_message,
    )


@app.route("/admin/patients")
def admin_patients():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    return render_template(
        "admin_patients.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        patients=Patient.query.order_by(Patient.name).all(),
        active_page="details",
        edit_patient=None,
        view_patient=None,
    )


@app.route("/admin/patients/add", methods=["GET", "POST"])
def add_patient():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    if request.method == "POST":
        if (
            required_form_fields(
                "name", "email", "age", "password", "mobile_number", "gender"
            )
            and valid_registration_fields()
            and valid_patient_values()
        ):
            add_details(
                Patient,
                duplicate_message="That email, patient ID, or mobile number is already registered.",
                patient_id=next_patient_id(),
                mobile_number=request.form["mobile_number"].strip(),
                gender=request.form["gender"].strip(),
            )
            return redirect(url_for("admin_patients"))

    return render_template(
        "admin_patients.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        patients=Patient.query.order_by(Patient.name).all(),
        active_page="add",
        edit_patient=None,
        view_patient=None,
    )


@app.route("/admin/patients/search", methods=["GET"])
def search_patients():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    query = request.args.get("q", "").strip()
    patients = []
    if query:
        search_term = f"%{query}%"
        patients = Patient.query.filter(
            db.or_(
                Patient.name.ilike(search_term),
                Patient.email.ilike(search_term),
                Patient.patient_id.ilike(search_term),
                Patient.mobile_number.ilike(search_term),
            )
        ).order_by(Patient.name).all()

    return render_template(
        "admin_patients.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        patients=patients,
        active_page="search",
        search_query=query,
        edit_patient=None,
        view_patient=None,
    )


@app.route("/admin/patients/<int:patient_id>")
def view_patient(patient_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    patient = db.session.get(Patient, patient_id)
    if patient is None:
        flash("Patient not found.", "error")
        return redirect(url_for("admin_patients"))

    return render_template(
        "admin_patients.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        patients=Patient.query.order_by(Patient.name).all(),
        active_page="view",
        edit_patient=None,
        view_patient=patient,
    )


@app.route("/admin/patients/<int:patient_id>/edit", methods=["GET", "POST"])
def edit_patient(patient_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    patient = db.session.get(Patient, patient_id)
    if patient is None:
        flash("Patient not found.", "error")
        return redirect(url_for("admin_patients"))

    if request.method == "POST":
        if (
            required_form_fields(
                "name", "email", "age", "mobile_number", "gender"
            )
            and valid_age()
            and valid_patient_values(exclude_patient_id=patient.id)
        ):
            password = request.form.get("password", "").strip()
            if password and len(password) < 8:
                flash("Password must be at least 8 characters long.", "error")
                return redirect(url_for("edit_patient", patient_id=patient.id))

            patient.name = request.form["name"].strip()
            patient.email = request.form["email"].strip().lower()
            patient.age = int(request.form["age"].strip())
            patient.mobile_number = request.form["mobile_number"].strip()
            patient.gender = request.form["gender"].strip()
            if password:
                patient.password = generate_password_hash(password)

            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That email or mobile number is already registered.", "error")
                return redirect(url_for("edit_patient", patient_id=patient.id))

            flash("Patient updated successfully.", "success")
            return redirect(url_for("view_patient", patient_id=patient.id))

    return render_template(
        "admin_patients.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        patients=Patient.query.order_by(Patient.name).all(),
        active_page="edit",
        edit_patient=patient,
        view_patient=None,
    )


@app.route("/admin/patients/<int:patient_id>/delete", methods=["POST"])
def delete_patient(patient_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response
    del profile

    patient = db.session.get(Patient, patient_id)
    if patient is None:
        flash("Patient not found.", "error")
        return redirect(url_for("admin_patients"))

    if Appointment.query.filter_by(patient_id=patient.id).first() is not None:
        flash("This patient cannot be deleted because they have appointment records.", "error")
        return redirect(url_for("view_patient", patient_id=patient.id))

    db.session.delete(patient)
    db.session.commit()
    flash("Patient deleted successfully.", "success")
    return redirect(url_for("admin_patients"))


@app.route("/admin/receptionists")
def admin_receptionists():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    return render_template(
        "admin_receptionists.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        receptionists=Receptionist.query.order_by(Receptionist.name).all(),
        active_page="details",
        edit_receptionist=None,
        suggested_receptionist_id=next_receptionist_id(),
    )


@app.route("/admin/receptionists/add", methods=["GET", "POST"])
def add_receptionist():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    if request.method == "POST":
        if (
            required_form_fields(
                "name", "email", "age", "password", "receptionist_id", "mobile_number"
            )
            and valid_registration_fields()
            and valid_receptionist_values()
        ):
            add_details(
                Receptionist,
                duplicate_message="That email, receptionist ID, or mobile number is already registered.",
                receptionist_id=request.form["receptionist_id"].strip(),
                mobile_number=request.form["mobile_number"].strip(),
                is_active=request.form.get("access_status") == "active",
            )
            return redirect(url_for("admin_receptionists"))

    return render_template(
        "admin_receptionists.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        receptionists=Receptionist.query.order_by(Receptionist.name).all(),
        active_page="add",
        edit_receptionist=None,
        suggested_receptionist_id=next_receptionist_id(),
    )


@app.route("/admin/receptionists/search", methods=["GET"])
def search_receptionists():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    query = request.args.get("q", "").strip()
    receptionists = []
    if query:
        search_term = f"%{query}%"
        receptionists = Receptionist.query.filter(
            db.or_(
                Receptionist.name.ilike(search_term),
                Receptionist.email.ilike(search_term),
                Receptionist.receptionist_id.ilike(search_term),
                Receptionist.mobile_number.ilike(search_term),
            )
        ).order_by(Receptionist.name).all()

    return render_template(
        "admin_receptionists.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        receptionists=receptionists,
        active_page="search",
        search_query=query,
        edit_receptionist=None,
    )


@app.route("/admin/receptionists/<int:receptionist_id>/edit", methods=["GET", "POST"])
def edit_receptionist(receptionist_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    receptionist = db.session.get(Receptionist, receptionist_id)
    if receptionist is None:
        flash("Receptionist not found.", "error")
        return redirect(url_for("admin_receptionists"))

    if request.method == "POST":
        if (
            required_form_fields(
                "name", "email", "age", "receptionist_id", "mobile_number"
            )
            and valid_age()
            and valid_receptionist_values(exclude_receptionist_id=receptionist.id)
        ):
            password = request.form.get("password", "").strip()
            if password and len(password) < 8:
                flash("Password must be at least 8 characters long.", "error")
                return redirect(url_for("edit_receptionist", receptionist_id=receptionist.id))

            receptionist.name = request.form["name"].strip()
            receptionist.email = request.form["email"].strip().lower()
            receptionist.age = int(request.form["age"].strip())
            receptionist.receptionist_id = request.form["receptionist_id"].strip()
            receptionist.mobile_number = request.form["mobile_number"].strip()
            receptionist.is_active = request.form.get("access_status") == "active"
            if password:
                receptionist.password = generate_password_hash(password)

            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That email, receptionist ID, or mobile number is already registered.", "error")
                return redirect(url_for("edit_receptionist", receptionist_id=receptionist.id))

            flash("Receptionist updated successfully.", "success")
            return redirect(url_for("admin_receptionists"))

    return render_template(
        "admin_receptionists.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        receptionists=Receptionist.query.order_by(Receptionist.name).all(),
        active_page="edit",
        edit_receptionist=receptionist,
    )


@app.route("/admin/receptionists/<int:receptionist_id>/delete", methods=["POST"])
def delete_receptionist(receptionist_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response
    del profile

    receptionist = db.session.get(Receptionist, receptionist_id)
    if receptionist is None:
        flash("Receptionist not found.", "error")
        return redirect(url_for("admin_receptionists"))

    db.session.delete(receptionist)
    db.session.commit()
    flash("Receptionist deleted successfully.", "success")
    return redirect(url_for("admin_receptionists"))


@app.route("/admin/specializations", methods=["GET", "POST"])
def admin_specializations():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "admin":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Admin, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("name", request.form.get("specialization", "")).strip()
        department_id = request.form.get("department_id", type=int)
        department = db.session.get(Department, department_id) if department_id else None
        if not name:
            flash("Please enter a specialization name.", "error")
            return redirect(url_for("admin_specializations"))
        if department is None:
            flash("Please choose a valid department.", "error")
            return redirect(url_for("admin_specializations"))

        if len(name) > 100:
            flash("Specialization name must be 100 characters or fewer.", "error")
            return redirect(url_for("admin_specializations"))

        existing = Specialization.query.filter(
            db.func.lower(Specialization.name) == name.lower()
        ).first()
        if existing is not None:
            flash("That specialization already exists.", "error")
            return redirect(url_for("admin_specializations"))

        specialization = Specialization(name=name, department=department)
        db.session.add(specialization)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That specialization already exists.", "error")
            return redirect(url_for("admin_specializations"))

        flash("Specialization added successfully.", "success")
        return redirect(url_for("admin_specializations"))

    return render_template(
        "admin_specializations.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        specializations=Specialization.query.order_by(Specialization.name).all(),
        departments=Department.query.filter(
            db.func.lower(Department.name).notin_(
                ("neurologist", "general physician", "gynaecologist")
            )
        ).order_by(Department.name).all(),
    )


@app.route("/admin/specializations/<int:specialization_id>/delete", methods=["POST"])
def delete_specialization(specialization_id):
    if not require_admin():
        return redirect(url_for("admin_login"))

    specialization = db.session.get(Specialization, specialization_id)
    if specialization is None:
        flash("Specialization not found.", "error")
        return redirect(url_for("admin_specializations"))

    db.session.delete(specialization)
    db.session.commit()
    flash("Specialization deleted successfully.", "success")
    return redirect(url_for("admin_specializations"))


def department_form_is_valid(exclude_department_id=None):
    department_id = request.form.get("department_id", "").strip().upper()
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()

    if not re.fullmatch(r"DEPT-[0-9]+", department_id):
        flash("Department ID must use the format DEPT-1001.", "error")
        return False
    if not re.fullmatch(r"[A-Za-z][A-Za-z\s.'&-]*", name):
        flash("Please enter a valid department name.", "error")
        return False
    if len(name) > 100:
        flash("Department name must be 100 characters or fewer.", "error")
        return False
    if not description:
        flash("Please enter a department description.", "error")
        return False
    if len(description) > 500:
        flash("Department description must be 500 characters or fewer.", "error")
        return False

    duplicate_id = Department.query.filter(
        Department.department_id == department_id,
        Department.id != exclude_department_id,
    ).first()
    duplicate_name = Department.query.filter(
        db.func.lower(Department.name) == name.lower(),
        Department.id != exclude_department_id,
    ).first()
    if duplicate_id or duplicate_name:
        flash("That department ID or name already exists.", "error")
        return False
    return True


@app.route("/admin/departments", methods=["GET", "POST"])
def admin_departments():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "admin":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Admin, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    if request.method == "POST":
        if department_form_is_valid():
            department = Department(
                department_id=request.form["department_id"].strip().upper(),
                name=request.form["name"].strip(),
                description=request.form["description"].strip(),
                is_active=request.form.get("status") == "active",
            )
            db.session.add(department)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That department ID or name already exists.", "error")
                return redirect(url_for("admin_departments"))

            flash("Department added successfully.", "success")
            return redirect(url_for("admin_departments"))
        return redirect(url_for("admin_departments"))

    return render_template(
        "admin_departments.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        departments=Department.query.order_by(Department.department_id).all(),
        suggested_department_id=next_department_id(),
        edit_department=None,
    )


@app.route("/admin/departments/<int:department_id>/edit", methods=["GET", "POST"])
def edit_department(department_id):
    if not require_admin():
        return redirect(url_for("admin_login"))

    department = db.session.get(Department, department_id)
    if department is None:
        flash("Department not found.", "error")
        return redirect(url_for("admin_departments"))

    if request.method == "POST":
        if department_form_is_valid(exclude_department_id=department.id):
            department.department_id = request.form["department_id"].strip().upper()
            department.name = request.form["name"].strip()
            department.description = request.form["description"].strip()
            department.is_active = request.form.get("status") == "active"
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That department ID or name already exists.", "error")
                return redirect(url_for("edit_department", department_id=department.id))

            flash("Department updated successfully.", "success")
            return redirect(url_for("admin_departments"))
        return redirect(url_for("edit_department", department_id=department.id))

    profile = db.session.get(Admin, session["user_id"])
    return render_template(
        "admin_departments.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        departments=Department.query.order_by(Department.department_id).all(),
        suggested_department_id=next_department_id(),
        edit_department=department,
    )


@app.route("/admin/departments/<int:department_id>/delete", methods=["POST"])
def delete_department(department_id):
    if not require_admin():
        return redirect(url_for("admin_login"))

    department = db.session.get(Department, department_id)
    if department is None:
        flash("Department not found.", "error")
        return redirect(url_for("admin_departments"))

    db.session.delete(department)
    db.session.commit()
    flash("Department deleted successfully.", "success")
    return redirect(url_for("admin_departments"))


@app.route("/admin/hospital-settings", methods=["GET", "POST"])
def admin_hospital_settings():
    if not require_admin():
        return redirect(url_for("admin_login"))

    profile = db.session.get(Admin, session["user_id"])
    settings = HospitalSettings.query.first()
    if settings is None:
        settings = HospitalSettings(
            hospital_name="CarePoint Hospital",
            hospital_address="",
            working_hours_from=time(8, 0),
            working_hours_to=time(18, 0),
            working_days="Monday,Tuesday,Wednesday,Thursday,Friday",
            appointment_duration=30,
            appointment_booking_enabled=True,
            appointment_cancellation_hours=24,
            contact_phone="",
            contact_email="",
        )
        db.session.add(settings)
        db.session.commit()

    if request.method == "POST":
        hospital_name = request.form.get("hospital_name", "").strip()
        hospital_address = request.form.get("hospital_address", "").strip()
        working_hours_from = request.form.get("working_hours_from", "").strip()
        working_hours_to = request.form.get("working_hours_to", "").strip()
        working_days = request.form.getlist("working_days")
        appointment_duration = request.form.get("appointment_duration", "").strip()
        appointment_cancellation_hours = request.form.get(
            "appointment_cancellation_hours", ""
        ).strip()
        contact_phone = request.form.get("contact_phone", "").strip()
        contact_email = request.form.get("contact_email", "").strip().lower()

        try:
            parsed_hours_from = time.fromisoformat(working_hours_from)
            parsed_hours_to = time.fromisoformat(working_hours_to)
            parsed_duration = int(appointment_duration)
            parsed_cancellation_hours = int(appointment_cancellation_hours)
            if parsed_hours_to <= parsed_hours_from:
                raise ValueError
            if parsed_duration < 5 or parsed_duration > 240:
                raise ValueError
            if parsed_cancellation_hours < 0 or parsed_cancellation_hours > 720:
                raise ValueError
        except (TypeError, ValueError):
            flash(
                "Enter valid working hours, an appointment duration from 5 to 240 "
                "minutes, and a cancellation period from 0 to 720 hours.",
                "error",
            )
            return redirect(url_for("admin_hospital_settings"))

        if (
            not hospital_name
            or not hospital_address
            or not working_days
            or not re.fullmatch(r"[0-9]{10}", contact_phone)
            or not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", contact_email)
        ):
            flash("Complete all hospital settings with valid contact details.", "error")
            return redirect(url_for("admin_hospital_settings"))

        settings.hospital_name = hospital_name
        settings.hospital_address = hospital_address
        settings.working_hours_from = parsed_hours_from
        settings.working_hours_to = parsed_hours_to
        settings.working_days = ",".join(working_days)
        settings.appointment_duration = parsed_duration
        settings.appointment_booking_enabled = request.form.get("appointment_booking_enabled") == "enabled"
        settings.appointment_cancellation_hours = parsed_cancellation_hours
        settings.contact_phone = contact_phone
        settings.contact_email = contact_email
        db.session.commit()
        flash("Hospital settings updated successfully.", "success")
        return redirect(url_for("admin_hospital_settings"))

    return render_template(
        "admin_hospital_settings.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        settings=settings,
        working_days=settings.working_days.split(",") if settings.working_days else [],
    )


REPORT_TYPES = {
    "monthly": "Monthly Report",
}
app.jinja_env.globals["report_types"] = REPORT_TYPES


def default_appointment_report_month():
    latest_appointment = Appointment.query.order_by(
        Appointment.appointment_date.desc()
    ).first()
    if latest_appointment is not None:
        return latest_appointment.appointment_date.strftime("%Y-%m")
    return date.today().strftime("%Y-%m")


def available_appointment_report_months():
    appointment_dates = Appointment.query.with_entities(
        Appointment.appointment_date
    ).order_by(Appointment.appointment_date.desc()).all()
    months = list(dict.fromkeys(
        appointment_date.strftime("%Y-%m")
        for (appointment_date,) in appointment_dates
        if appointment_date is not None
    ))
    return [
        (
            month,
            date(int(month[:4]), int(month[5:]), 1).strftime("%B %Y"),
        )
        for month in months
    ]


@app.route("/admin/reports")
@app.route("/admin/reports/<report_type>")
def admin_reports(report_type="monthly"):
    if not require_admin():
        return redirect(url_for("admin_login"))

    if report_type != "monthly":
        return redirect(url_for("admin_reports", report_type="monthly"))

    profile = db.session.get(Admin, session["user_id"])
    today = date.today()
    records = []
    record_type = "appointments"
    report_period = None
    status_counts = {}

    if report_type == "monthly":
        selected_month = request.args.get("month") or default_appointment_report_month()
        try:
            validate_month(selected_month)
            year, month = (int(part) for part in selected_month.split("-"))
        except (TypeError, ValueError):
            flash("Please select a valid month.", "error")
            return redirect(url_for("admin_reports", report_type="monthly"))

        month_start = date(year, month, 1)
        month_end = date(year, month, calendar.monthrange(year, month)[1])
        records = Appointment.query.filter(
            Appointment.appointment_date.between(month_start, month_end)
        ).order_by(Appointment.appointment_date, Appointment.appointment_time).all()
        report_period = month_start.strftime("%B %Y")
        status_counts = {
            status: sum(1 for appointment in records if appointment.status == status)
            for status in ("scheduled", "confirmed", "completed", "cancelled")
        }

    return render_template(
        "admin_reports.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        report_type=report_type,
        report_title=REPORT_TYPES[report_type],
        report_types=REPORT_TYPES,
        record_type=record_type,
        records=records,
        report_date=today,
        report_period=report_period,
        status_counts=status_counts,
        selected_month=selected_month if report_type == "monthly" else None,
        available_months=available_appointment_report_months(),
    )


@app.route("/admin/reports/monthly/download")
def download_monthly_report():
    if not require_admin():
        return redirect(url_for("admin_login"))

    selected_month = request.args.get("month") or default_appointment_report_month()
    try:
        validate_month(selected_month)
        year, month = (int(part) for part in selected_month.split("-"))
    except (TypeError, ValueError):
        flash("Please select a valid month.", "error")
        return redirect(url_for("admin_reports", report_type="monthly"))

    month_start = date(year, month, 1)
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    records = Appointment.query.filter(
        Appointment.appointment_date.between(month_start, month_end)
    ).order_by(Appointment.appointment_date, Appointment.appointment_time).all()

    pdf_buffer = BytesIO()
    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=letter,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "MonthlyReportTitle",
        parent=styles["Heading1"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#166534"),
        spaceAfter=12,
    )
    body_style = styles["BodyText"]
    story = [
        Paragraph("CarePoint - Monthly Appointment Report", title_style),
        Paragraph(f"<b>Period:</b> {month_start.strftime('%B %Y')}", body_style),
        Paragraph(f"<b>Total appointments:</b> {len(records)}", body_style),
        Spacer(1, 12),
    ]

    table_data = [["Patient", "Doctor", "Time", "Status"]]
    for appointment in records:
        table_data.append([
            escape(appointment.patient.name),
            escape(appointment.doctor.name),
            appointment.appointment_time.strftime("%I:%M %p"),
            escape(appointment.status.replace("_", " ").title()),
        ])
    if not records:
        table_data.append(["No appointments found", "", "", ""])

    table = Table(table_data, repeatRows=1, colWidths=[2.0 * inch, 2.0 * inch, 1.2 * inch, 1.45 * inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#166534")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#bcd9c5")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f7f5")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    document.build(story)
    pdf_buffer.seek(0)
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"monthly-report-{selected_month}.pdf",
    )


@app.route("/admin/appointments")
@app.route("/admin/appointments/doctor")
def admin_doctor_appointments():
    return render_admin_appointments("Doctor Appointments", "doctor")


def admin_appointment_profile_or_redirect():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return None, redirect(url_for("home"))

    if session.get("role") != "admin":
        flash("You do not have access to this page.", "error")
        return None, redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Admin, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return None, redirect(url_for("home"))

    return profile, None


@app.route("/admin/appointments/<int:appointment_id>/cancel", methods=["POST"])
def cancel_appointment(appointment_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response
    del profile

    return_endpoint = {
        "doctor": "admin_doctor_appointments",
        "scheduled": "admin_scheduled_appointments",
    }.get(request.form.get("return_to"), "admin_doctor_appointments")
    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None:
        flash("Appointment not found.", "error")
        return redirect(url_for(return_endpoint))
    if appointment.status not in {"scheduled", "confirmed", "not_confirmed"}:
        flash("This appointment is already cancelled or cannot be cancelled.", "error")
        return redirect(url_for(return_endpoint))

    settings = HospitalSettings.query.first()
    cancellation_hours = settings.appointment_cancellation_hours if settings else 24
    appointment_datetime = datetime.combine(
        appointment.appointment_date,
        appointment.appointment_time,
    )
    cancellation_deadline = appointment_datetime - timedelta(hours=cancellation_hours)
    if datetime.now() > cancellation_deadline:
        flash(
            f"Appointments must be cancelled at least {cancellation_hours} hours before the scheduled time.",
            "error",
        )
        return redirect(url_for(return_endpoint))

    appointment.status = "cancelled"
    appointment.cancelled_at = datetime.utcnow()
    add_appointment_notification(
        appointment,
        "status_updated",
        "Appointment status updated",
        (
            f"Your appointment with Dr. {appointment.doctor.name} on "
            f"{appointment.appointment_date.strftime('%B %d, %Y')} at "
            f"{appointment.appointment_time.strftime('%I:%M %p')} was cancelled."
        ),
    )
    db.session.commit()
    flash("Appointment cancelled successfully.", "success")
    return redirect(url_for(return_endpoint))


@app.route("/admin/appointments/new/patient", methods=["GET", "POST"])
def appointment_patient_step():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    if request.method == "POST":
        if not required_form_fields("patient_id"):
            return redirect(url_for("appointment_patient_step"))
        try:
            patient_id = int(request.form["patient_id"])
        except ValueError:
            flash("Please choose a valid patient.", "error")
            return redirect(url_for("appointment_patient_step"))

        patient = db.session.get(Patient, patient_id)
        if patient is None:
            flash("Please choose a valid patient.", "error")
            return redirect(url_for("appointment_patient_step"))

        session["appointment_patient_id"] = patient.id
        session.pop("appointment_doctor_id", None)
        return redirect(url_for("appointment_doctor_step"))

    return render_template(
        "admin_appointment_step.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        step="patient",
        patients=Patient.query.order_by(Patient.name).all(),
    )


@app.route("/admin/appointments/new/doctor", methods=["GET", "POST"])
def appointment_doctor_step():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    patient_id = session.get("appointment_patient_id")
    patient = db.session.get(Patient, patient_id) if isinstance(patient_id, int) else None
    if patient is None:
        session.pop("appointment_patient_id", None)
        session.pop("appointment_doctor_id", None)
        flash("Select a patient before choosing a doctor.", "error")
        return redirect(url_for("appointment_patient_step"))

    if request.method == "POST":
        if not required_form_fields("doctor_id"):
            return redirect(url_for("appointment_doctor_step"))
        try:
            doctor_id = int(request.form["doctor_id"])
        except ValueError:
            flash("Please choose a valid available doctor.", "error")
            return redirect(url_for("appointment_doctor_step"))

        doctor = db.session.get(Doctor, doctor_id)
        if doctor is None or not doctor.is_available:
            flash("Please choose a valid available doctor.", "error")
            return redirect(url_for("appointment_doctor_step"))

        session["appointment_doctor_id"] = doctor.id
        return redirect(url_for("appointment_time_step"))

    return render_template(
        "admin_appointment_step.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        step="doctor",
        patient=patient,
        doctors=Doctor.query.filter_by(is_available=True).order_by(Doctor.name).all(),
    )


@app.route("/admin/appointments/new/time", methods=["GET", "POST"])
def appointment_time_step():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    patient_id = session.get("appointment_patient_id")
    doctor_id = session.get("appointment_doctor_id")
    patient = db.session.get(Patient, patient_id) if isinstance(patient_id, int) else None
    doctor = db.session.get(Doctor, doctor_id) if isinstance(doctor_id, int) else None
    if patient is None:
        session.pop("appointment_patient_id", None)
        session.pop("appointment_doctor_id", None)
        flash("Select a patient before choosing an appointment time.", "error")
        return redirect(url_for("appointment_patient_step"))
    if doctor is None or not doctor.is_available:
        session.pop("appointment_doctor_id", None)
        flash("Select an available doctor before choosing an appointment time.", "error")
        return redirect(url_for("appointment_doctor_step"))

    if request.method == "POST":
        if not required_form_fields("appointment_date"):
            return redirect(url_for("appointment_time_step"))
        confirmation = "not_confirmed"
        try:
            appointment_date = date.fromisoformat(request.form["appointment_date"])
            if request.form.get("appointment_time"):
                appointment_time = time.fromisoformat(request.form["appointment_time"])
            else:
                if not required_form_fields(
                    "appointment_hour", "appointment_minute", "appointment_period"
                ):
                    return redirect(url_for("appointment_time_step"))
                hour = int(request.form["appointment_hour"])
                minute = int(request.form["appointment_minute"])
                period = request.form["appointment_period"].upper()
                if hour < 1 or hour > 12 or minute < 0 or minute > 59 or period not in {"AM", "PM"}:
                    raise ValueError
                hour24 = hour % 12 + (12 if period == "PM" else 0)
                appointment_time = time(hour24, minute)
        except ValueError:
            flash("Please enter a valid appointment date and time.", "error")
            return redirect(url_for("appointment_time_step"))

        if appointment_date < date.today():
            flash("Appointment date cannot be in the past.", "error")
            return redirect(url_for("appointment_time_step"))

        appointment_month = appointment_date.strftime("%Y-%m")
        if (
            (doctor.availability_month_from and appointment_month < doctor.availability_month_from)
            or (doctor.availability_month_to and appointment_month > doctor.availability_month_to)
        ):
            flash("The selected date is outside this doctor's available months.", "error")
            return redirect(url_for("appointment_time_step"))
        if (
            (doctor.availability_time_from and appointment_time < doctor.availability_time_from)
            or (doctor.availability_time_to and appointment_time >= doctor.availability_time_to)
        ):
            flash("The selected time is outside this doctor's available hours.", "error")
            return redirect(url_for("appointment_time_step"))

        appointment = Appointment.query.filter_by(
            doctor_id=doctor.id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
        ).first()
        if appointment is not None:
            flash("That doctor already has an appointment at the selected time.", "error")
            return redirect(url_for("appointment_time_step"))

        appointment = Appointment(
            patient_id=patient.id,
            doctor_id=doctor.id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            status=confirmation,
        )
        db.session.add(appointment)
        try:
            db.session.flush()
            status_label = {
                "confirmed": "Confirmed",
                "not_confirmed": "Pending confirmation",
            }[confirmation]
            add_appointment_notification(
                appointment,
                "appointment_booked",
                "Appointment booked",
                (
                    f"An appointment with Dr. {doctor.name} was booked for "
                    f"{appointment_date.strftime('%B %d, %Y')} at "
                    f"{appointment_time.strftime('%I:%M %p')}. "
                    f"Status: {status_label}."
                ),
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That doctor already has an appointment at the selected time.", "error")
            return redirect(url_for("appointment_time_step"))

        session.pop("appointment_patient_id", None)
        session.pop("appointment_doctor_id", None)
        flash("Appointment created successfully.", "success")
        return redirect(url_for("admin_doctor_appointments"))

    return render_template(
        "admin_appointment_step.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        step="time",
        patient=patient,
        doctor=doctor,
        minimum_date=date.today().isoformat(),
    )


@app.route("/admin/appointments/scheduled")
def admin_scheduled_appointments():
    return render_admin_appointments("Scheduled Appointments", "scheduled")


@app.route("/admin/appointments/cancelled")
def admin_cancelled_appointments():
    return render_admin_appointments("Cancelled Appointments", "cancelled")


def render_admin_appointments(title, status):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    messages = {
        "doctor": "No appointments have been created yet.",
        "scheduled": "No scheduled appointments have been recorded yet.",
        "cancelled": "No cancelled appointments have been recorded yet.",
    }
    appointments_query = Appointment.query.order_by(
        Appointment.appointment_date, Appointment.appointment_time
    )
    if status == "doctor":
        appointments_query = appointments_query.filter(Appointment.status != "cancelled")
    elif status == "scheduled":
        appointments_query = appointments_query.filter(
            Appointment.status.in_(("scheduled", "confirmed", "not_confirmed"))
        )
    elif status == "cancelled":
        appointments_query = appointments_query.filter_by(status=status)

    return render_template(
        "admin_appointments.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        page_title=title,
        empty_message=messages[status],
        appointment_status=status,
        appointments=appointments_query.all(),
    )


@app.route("/doctor/dashboard")
def doctor_dashboard():
    return render_role_dashboard("doctor", Doctor, "doctor_dashboard.html")


@app.route("/doctor/profile")
def doctor_profile():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("doctor_login"))

    return render_template(
        "doctor_profile.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
    )


@app.route("/doctor/schedule", methods=["GET", "POST"])
def doctor_schedule():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("doctor_login"))

    if request.method == "POST":
        availability_month_from = request.form.get("availability_month_from", "").strip()
        availability_month_to = request.form.get("availability_month_to", "").strip()
        availability_time_from = request.form.get("availability_time_from", "").strip()
        availability_time_to = request.form.get("availability_time_to", "").strip()
        try:
            parsed_month_from = validate_month(availability_month_from)
            parsed_month_to = validate_month(availability_month_to)
            parsed_time_from = time.fromisoformat(availability_time_from) if availability_time_from else None
            parsed_time_to = time.fromisoformat(availability_time_to) if availability_time_to else None
        except ValueError:
            flash("Enter valid available dates and times.", "error")
            return redirect(url_for("doctor_schedule"))

        if parsed_month_from and parsed_month_to and parsed_month_from > parsed_month_to:
            flash("The available end month must be after the start month.", "error")
            return redirect(url_for("doctor_schedule"))
        if parsed_time_from and parsed_time_to and parsed_time_from >= parsed_time_to:
            flash("The available end time must be after the start time.", "error")
            return redirect(url_for("doctor_schedule"))

        leave_dates_text = request.form.get("leave_dates", "").strip()
        parsed_leave_dates = []
        invalid_leave_dates = False
        for leave_date_text in (part.strip() for part in leave_dates_text.split(",")):
            if not leave_date_text:
                continue
            try:
                leave_date = date.fromisoformat(leave_date_text)
            except ValueError:
                invalid_leave_dates = True
                continue
            if leave_date.isoformat() not in parsed_leave_dates:
                parsed_leave_dates.append(leave_date.isoformat())

        if invalid_leave_dates:
            flash("Choose valid leave dates from the date picker.", "error")
            return redirect(url_for("doctor_schedule"))

        profile.is_available = request.form.get("availability") == "available"
        profile.availability_month_from = parsed_month_from
        profile.availability_month_to = parsed_month_to
        profile.availability_time_from = parsed_time_from
        profile.availability_time_to = parsed_time_to
        allowed_weekdays = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
        selected_weekdays = request.form.getlist("working_days")
        if any(day not in allowed_weekdays for day in selected_weekdays):
            flash("Choose valid working days.", "error")
            return redirect(url_for("doctor_schedule"))
        profile.working_days = ",".join(day for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday") if day in selected_weekdays) or None
        profile.leave_dates = ",".join(sorted(parsed_leave_dates)) or None
        db.session.commit()
        flash("Your schedule was updated successfully.", "success")
        return redirect(url_for("doctor_schedule"))

    leave_dates = [
        date.fromisoformat(leave_date)
        for leave_date in (profile.leave_dates or "").split(",")
        if leave_date
    ]
    return render_template(
        "doctor_schedule.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        leave_dates=leave_dates,
    )


def doctor_profile_or_redirect():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return None, redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return None, redirect(role_dashboard_url(session.get("role")))
    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return None, redirect(url_for("doctor_login"))
    return profile, None


@app.route("/doctor/patient-details")
def doctor_patient_details():
    profile, response = doctor_profile_or_redirect()
    if response is not None:
        return response

    search_query = request.args.get("q", "").strip()
    appointment_status = request.args.get("status", "all").strip()
    patients_query = Patient.query
    if appointment_status in {"confirmed", "cancelled", "completed"}:
        matching_patient_ids = db.session.query(Appointment.patient_id).filter_by(
            doctor_id=profile.id,
            status=appointment_status,
        )
        patients_query = patients_query.filter(Patient.id.in_(matching_patient_ids))
    elif appointment_status not in {"", "all"}:
        appointment_status = "all"
    if search_query:
        search_term = f"%{search_query}%"
        patients_query = patients_query.filter(
            db.or_(
                Patient.name.ilike(search_term),
                Patient.patient_id.ilike(search_term),
                Patient.mobile_number.ilike(search_term),
            )
        )
    patients = patients_query.order_by(Patient.name).all()
    patient_appointments = Appointment.query.filter_by(doctor_id=profile.id)
    if appointment_status in {"confirmed", "cancelled", "completed"}:
        patient_appointments = patient_appointments.filter(
            Appointment.status == appointment_status
        )
    return render_template(
        "doctor_patient_details.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        patients=patients,
        search_query=search_query,
        appointment_status=appointment_status or "all",
        patient_appointments=patient_appointments.all(),
    )


@app.route("/doctor/patient-details/<int:patient_id>")
def doctor_view_patient(patient_id):
    profile, response = doctor_profile_or_redirect()
    if response is not None:
        return response

    patient = db.session.get(Patient, patient_id)
    if patient is None:
        flash("Patient not found.", "error")
        return redirect(url_for("doctor_patient_details"))
    return render_template(
        "doctor_patient_detail.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        patient=patient,
    )


@app.route("/doctor/my-appointments")
def doctor_my_appointments():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("doctor_login"))

    confirmed_appointments = Appointment.query.filter_by(
        doctor_id=profile.id,
        status="confirmed",
    ).order_by(Appointment.appointment_date, Appointment.appointment_time).all()
    return render_template(
        "doctor_my_appointments.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        appointments=confirmed_appointments,
    )


@app.route("/doctor/appointment-history")
def doctor_appointment_history():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("doctor_login"))

    history_status = request.args.get("status", "all").strip()
    history_query = Appointment.query.filter(
        Appointment.doctor_id == profile.id,
        Appointment.status.in_(("completed", "cancelled")),
    )
    if history_status in {"completed", "cancelled"}:
        history_query = history_query.filter(Appointment.status == history_status)
    else:
        history_status = "all"
    history_appointments = history_query.order_by(
        Appointment.appointment_date.desc(), Appointment.appointment_time.desc()
    ).all()

    return render_template(
        "doctor_appointment_history.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        appointments=history_appointments,
        history_status=history_status,
    )


@app.route("/doctor/notifications")
def doctor_notifications():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("doctor_login"))

    notifications = (
        Notification.query.join(Appointment, Notification.appointment_id == Appointment.id)
        .filter(Appointment.doctor_id == profile.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .all()
    )
    return render_template(
        "doctor_notifications.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        notifications=notifications,
    )


@app.route("/doctor/appointment-requests")
def doctor_appointment_requests():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("doctor_login"))

    requests = Appointment.query.filter(
        Appointment.doctor_id == profile.id,
        Appointment.status.in_(("scheduled", "not_confirmed")),
    ).order_by(Appointment.appointment_date, Appointment.appointment_time).all()
    return render_template(
        "doctor_appointment_requests.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        requests=requests,
    )


@app.route("/doctor/appointment-requests/<int:appointment_id>/<action>", methods=["POST"])
def doctor_update_appointment_request(appointment_id, action):
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    appointment = db.session.get(Appointment, appointment_id)
    if profile is None or appointment is None:
        flash("Appointment request not found.", "error")
        return redirect(url_for("doctor_appointment_requests"))
    if appointment.doctor_id != profile.id:
        flash("This appointment request belongs to another doctor.", "error")
        return redirect(url_for("doctor_appointment_requests"))
    if appointment.status not in {"scheduled", "not_confirmed"}:
        flash("This appointment request has already been processed.", "error")
        return redirect(url_for("doctor_appointment_requests"))

    if action == "accept":
        appointment.status = "confirmed"
        event_type = "status_updated"
        title = "Appointment accepted"
        message = (
            f"Dr. {profile.name} accepted your appointment for "
            f"{appointment.appointment_date.strftime('%B %d, %Y')} at "
            f"{appointment.appointment_time.strftime('%I:%M %p')}."
        )
        success_message = "Appointment request accepted successfully."
    elif action == "reject":
        rejection_reason = request.form.get("rejection_reason", "").strip()
        if not rejection_reason:
            flash("Enter a reason for rejecting this appointment request.", "error")
            return redirect(url_for("doctor_appointment_requests"))
        if len(rejection_reason) > 500:
            flash("The rejection reason must be 500 characters or fewer.", "error")
            return redirect(url_for("doctor_appointment_requests"))
        appointment.status = "cancelled"
        appointment.rejection_reason = rejection_reason
        event_type = "status_updated"
        title = "Appointment rejected"
        message = (
            f"Dr. {profile.name} rejected your appointment request. Reason: {rejection_reason}. "
            f"The requested date was "
            f"{appointment.appointment_date.strftime('%B %d, %Y')} at "
            f"{appointment.appointment_time.strftime('%I:%M %p')}."
        )
        success_message = "Appointment request rejected successfully."
    else:
        flash("Invalid appointment request action.", "error")
        return redirect(url_for("doctor_appointment_requests"))

    add_appointment_notification(appointment, event_type, title, message)
    db.session.commit()
    flash(success_message, "success")
    return redirect(url_for("doctor_appointment_requests"))


@app.route("/doctor/appointments")
def doctor_appointments():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    appointment_status = request.args.get("status", "all").strip()
    appointments_query = Appointment.query.filter_by(doctor_id=profile.id)
    status_filters = {
        "pending": ("scheduled", "not_confirmed"),
        "confirmed": ("confirmed",),
        "cancelled": ("cancelled",),
        "completed": ("completed",),
    }
    if appointment_status in status_filters:
        appointments_query = appointments_query.filter(
            Appointment.status.in_(status_filters[appointment_status])
        )
    else:
        appointment_status = "all"
    appointments = appointments_query.order_by(
        Appointment.appointment_date, Appointment.appointment_time
    ).all()
    return render_template(
        "doctor_appointments.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        appointments=appointments,
        appointment_records_heading="All Appointments" if appointment_status == "all" else f"{appointment_status.title()} Appointments",
        appointment_status=appointment_status,
    )


@app.route("/doctor/appointments/<int:appointment_id>/edit", methods=["GET", "POST"])
def doctor_edit_appointment(appointment_id):
    profile, response = doctor_profile_or_redirect()
    if response is not None:
        return response
    appointment = Appointment.query.filter_by(
        id=appointment_id, doctor_id=profile.id
    ).first()
    if appointment is None:
        flash("Appointment not found.", "error")
        return redirect(url_for("doctor_appointments"))
    if appointment.status not in {"scheduled", "not_confirmed", "confirmed"}:
        flash("Only active appointments can be edited.", "error")
        return redirect(url_for("doctor_appointments"))

    if request.method == "POST":
        try:
            new_date = date.fromisoformat(request.form.get("appointment_date", ""))
            new_time = time.fromisoformat(request.form.get("appointment_time", ""))
        except ValueError:
            flash("Choose a valid appointment date and time.", "error")
            return redirect(url_for("doctor_edit_appointment", appointment_id=appointment.id))

        today = date.today()
        now = datetime.now().time()
        if new_date < today or (new_date == today and new_time <= now):
            flash("Choose a future appointment time.", "error")
            return redirect(url_for("doctor_edit_appointment", appointment_id=appointment.id))
        appointment_month = new_date.strftime("%Y-%m")
        working_days = (profile.working_days or "").split(",")
        if working_days and working_days != [""] and new_date.strftime("%A") not in working_days:
            flash("Choose a date on one of your working days.", "error")
            return redirect(url_for("doctor_edit_appointment", appointment_id=appointment.id))
        if (
            not profile.is_available
            or (profile.availability_month_from and appointment_month < profile.availability_month_from)
            or (profile.availability_month_to and appointment_month > profile.availability_month_to)
            or (profile.availability_time_from and new_time < profile.availability_time_from)
            or (profile.availability_time_to and new_time >= profile.availability_time_to)
            or new_date.isoformat() in (profile.leave_dates or "").split(",")
        ):
            flash("That time is outside your available schedule.", "error")
            return redirect(url_for("doctor_edit_appointment", appointment_id=appointment.id))
        occupied_slot = Appointment.query.filter(
            Appointment.doctor_id == profile.id,
            Appointment.appointment_date == new_date,
            Appointment.appointment_time == new_time,
            Appointment.id != appointment.id,
            Appointment.status != "cancelled",
        ).first()
        if occupied_slot:
            flash("That time slot already has an appointment.", "error")
            return redirect(url_for("doctor_edit_appointment", appointment_id=appointment.id))

        appointment.appointment_date = new_date
        appointment.appointment_time = new_time
        add_appointment_notification(
            appointment,
            "appointment_rescheduled",
            "Appointment rescheduled",
            f"Dr. {profile.name} rescheduled your appointment to {new_date.strftime('%B %d, %Y')} at {new_time.strftime('%I:%M %p')}.",
        )
        db.session.commit()
        flash("Appointment updated successfully.", "success")
        return redirect(url_for("doctor_appointments"))

    return render_template(
        "doctor_edit_appointment.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        appointment=appointment,
        today=date.today().isoformat(),
    )


@app.route("/doctor/appointments/<int:appointment_id>/cancel", methods=["POST"])
def doctor_cancel_appointment(appointment_id):
    profile, response = doctor_profile_or_redirect()
    if response is not None:
        return response
    appointment = Appointment.query.filter_by(
        id=appointment_id, doctor_id=profile.id
    ).first()
    if appointment is None:
        flash("Appointment not found.", "error")
    elif appointment.status not in {"scheduled", "not_confirmed", "confirmed"}:
        flash("This appointment cannot be cancelled.", "error")
    else:
        appointment.status = "cancelled"
        add_appointment_notification(
            appointment,
            "status_updated",
            "Appointment cancelled",
            f"Dr. {profile.name} cancelled your appointment for {appointment.appointment_date.strftime('%B %d, %Y')} at {appointment.appointment_time.strftime('%I:%M %p')}.",
        )
        db.session.commit()
        flash("Appointment cancelled and added to appointment history.", "success")
    return redirect(url_for("doctor_appointments"))


@app.route("/doctor/consultations", methods=["GET", "POST"])
def doctor_consultations():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    doctor = db.session.get(Doctor, session["user_id"])
    if doctor is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("doctor_login"))

    doctor_appointments = (
        Appointment.query.filter(
            Appointment.doctor_id == doctor.id,
            Appointment.status.in_(("confirmed", "completed")),
        )
        .order_by(Appointment.appointment_date.desc(), Appointment.appointment_time.desc())
        .all()
    )

    if request.method == "POST":
        if not required_form_fields("patient_id", "symptoms", "diagnosis", "treatment_notes"):
            return redirect(url_for("doctor_consultations"))

        try:
            patient_id = int(request.form["patient_id"])
        except (TypeError, ValueError):
            flash("Please choose a valid patient.", "error")
            return redirect(url_for("doctor_consultations"))

        patient = next(
            (
                appointment.patient
                for appointment in doctor_appointments
                if appointment.patient_id == patient_id
            ),
            None,
        )
        if patient is None:
            flash("Please choose a patient from your confirmed appointments.", "error")
            return redirect(url_for("doctor_consultations"))

        appointment_id = request.form.get("appointment_id", "").strip()
        selected_appointment = None
        if appointment_id:
            try:
                appointment_id = int(appointment_id)
                selected_appointment = next(
                    (
                        appointment
                        for appointment in doctor_appointments
                        if appointment.id == appointment_id
                        and appointment.patient_id == patient.id
                    ),
                    None,
                )
            except (TypeError, ValueError):
                selected_appointment = None
            if selected_appointment is None:
                flash("Please choose a valid appointment.", "error")
                return redirect(url_for("doctor_consultations"))

        follow_up_date = None
        follow_up_value = request.form.get("follow_up_date", "").strip()
        if follow_up_value:
            try:
                follow_up_date = date.fromisoformat(follow_up_value)
            except ValueError:
                flash("Please enter a valid follow-up date.", "error")
                return redirect(url_for("doctor_consultations"))

        consultation = Consultation(
            patient=patient,
            doctor=doctor,
            appointment=selected_appointment,
            symptoms=request.form["symptoms"].strip(),
            diagnosis=request.form["diagnosis"].strip(),
            treatment_notes=request.form["treatment_notes"].strip(),
            follow_up_date=follow_up_date,
        )
        db.session.add(consultation)
        db.session.commit()
        flash("Consultation record created successfully.", "success")
        return redirect(url_for("doctor_consultations"))

    consultations = (
        Consultation.query.filter_by(doctor_id=doctor.id)
        .order_by(Consultation.created_at.desc(), Consultation.id.desc())
        .all()
    )
    return render_template(
        "doctor_consultations.html",
        profile=doctor,
        dashboard_endpoint="doctor_dashboard",
        doctor_appointments=doctor_appointments,
        consultations=consultations,
    )


@app.route("/doctor/prescriptions", methods=["GET", "POST"])
def doctor_prescriptions():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "doctor":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    doctor = db.session.get(Doctor, session["user_id"])
    if doctor is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    patients = (
        Patient.query.join(Appointment, Appointment.patient_id == Patient.id)
        .filter(Appointment.doctor_id == doctor.id)
        .distinct()
        .order_by(Patient.name)
        .all()
    )

    if request.method == "POST":
        if not required_form_fields(
            "patient_id", "medication", "dosage", "frequency", "duration"
        ):
            return redirect(url_for("doctor_prescriptions"))

        try:
            patient_id = int(request.form["patient_id"])
        except ValueError:
            flash("Please choose a valid patient.", "error")
            return redirect(url_for("doctor_prescriptions"))

        patient = next((item for item in patients if item.id == patient_id), None)
        if patient is None:
            flash("Please choose one of your patients.", "error")
            return redirect(url_for("doctor_prescriptions"))

        prescription = Prescription(
            patient=patient,
            doctor=doctor,
            medication=request.form["medication"].strip(),
            dosage=request.form["dosage"].strip(),
            frequency=request.form["frequency"].strip(),
            duration=request.form["duration"].strip(),
            instructions=request.form.get("instructions", "").strip(),
        )
        db.session.add(prescription)
        db.session.commit()
        flash("Prescription created successfully.", "success")
        return redirect(url_for("doctor_prescriptions"))

    prescriptions = (
        Prescription.query.filter_by(doctor_id=doctor.id)
        .order_by(Prescription.created_at.desc(), Prescription.id.desc())
        .all()
    )
    return render_template(
        "doctor_prescriptions.html",
        profile=doctor,
        dashboard_endpoint="doctor_dashboard",
        patients=patients,
        prescriptions=prescriptions,
    )


@app.route("/patient/dashboard")
def patient_dashboard():
    return render_role_dashboard("patient", Patient, "patient_dashboard.html")


@app.route("/patient/notifications")
def patient_notifications():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    patient = db.session.get(Patient, session["user_id"])
    if patient is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    notifications = (
        Notification.query.filter_by(patient_id=patient.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .all()
    )
    return render_template(
        "patient_notifications.html",
        profile=patient,
        dashboard_endpoint="patient_dashboard",
        notifications=notifications,
    )


@app.route("/patient/prescriptions")
def patient_prescriptions():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    patient = db.session.get(Patient, session["user_id"])
    if patient is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    prescriptions = (
        Prescription.query.filter_by(patient_id=patient.id)
        .order_by(Prescription.created_at.desc(), Prescription.id.desc())
        .all()
    )
    return render_template(
        "patient_prescriptions.html",
        profile=patient,
        dashboard_endpoint="patient_dashboard",
        prescriptions=prescriptions,
    )


@app.route("/patient/prescriptions/<int:prescription_id>")
def patient_prescription_detail(prescription_id):
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    patient = db.session.get(Patient, session["user_id"])
    if patient is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    prescription = db.session.get(Prescription, prescription_id)
    if prescription is None or prescription.patient_id != patient.id:
        flash("Prescription not found.", "error")
        return redirect(url_for("patient_prescriptions"))

    return render_template(
        "patient_prescription_detail.html",
        profile=patient,
        dashboard_endpoint="patient_dashboard",
        prescription=prescription,
    )


@app.route("/patient/prescriptions/<int:prescription_id>/download")
def download_patient_prescription(prescription_id):
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    patient = db.session.get(Patient, session["user_id"])
    if patient is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    prescription = db.session.get(Prescription, prescription_id)
    if prescription is None or prescription.patient_id != patient.id:
        flash("Prescription not found.", "error")
        return redirect(url_for("patient_prescriptions"))

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PrescriptionTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#166534"),
        spaceAfter=18,
    )
    body_style = ParagraphStyle(
        "PrescriptionBody",
        parent=styles["BodyText"],
        leading=16,
    )
    story = [
        Paragraph("CarePoint Prescription", title_style),
        Paragraph(f"<b>Patient:</b> {escape(patient.name)}", body_style),
        Paragraph(f"<b>Doctor:</b> {escape(prescription.doctor.name)}", body_style),
        Paragraph(
            f"<b>Date:</b> {prescription.created_at.strftime('%B %d, %Y')}",
            body_style,
        ),
        Spacer(1, 0.2 * inch),
    ]
    prescription_details = [
        ["Medication", escape(prescription.medication)],
        ["Dosage", escape(prescription.dosage)],
        ["Frequency", escape(prescription.frequency)],
        ["Duration", escape(prescription.duration)],
    ]
    details_table = Table(prescription_details, colWidths=[1.4 * inch, 4.8 * inch])
    details_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eaf7ee")),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#166534")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d9e2ec")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.extend((details_table, Spacer(1, 0.2 * inch)))
    instructions = escape(
        prescription.instructions or "No additional instructions."
    ).replace("\n", "<br/>")
    story.append(Paragraph(f"<b>Instructions:</b><br/>{instructions}", body_style))

    pdf_buffer = BytesIO()
    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=letter,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
    )
    document.build(story)
    pdf_buffer.seek(0)
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"prescription-{prescription.id}.pdf",
    )


@app.route("/patient/profile", methods=["GET", "POST"])
def patient_profile():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Patient, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    if request.method == "POST":
        if (
            required_form_fields("name", "email", "age", "mobile_number", "gender")
            and valid_age()
            and valid_patient_values(exclude_patient_id=profile.id)
        ):
            profile.name = request.form["name"].strip()
            profile.email = request.form["email"].strip().lower()
            profile.age = int(request.form["age"].strip())
            profile.mobile_number = request.form["mobile_number"].strip()
            profile.gender = request.form["gender"].strip()

            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That email or mobile number is already registered.", "error")
                return redirect(url_for("patient_profile"))

            session["user_name"] = profile.name
            flash("Your profile was updated successfully.", "success")
            return redirect(url_for("patient_profile"))

    return render_template(
        "patient_profile.html",
        profile=profile,
        dashboard_endpoint="patient_dashboard",
    )


@app.route("/patient/profile/password", methods=["GET", "POST"])
def patient_change_password():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Patient, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    if request.method == "GET":
        return render_template(
            "patient_change_password.html",
            profile=profile,
            dashboard_endpoint="patient_dashboard",
        )

    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")
    if not current_password or not new_password or not confirm_password:
        flash("Please complete all password fields.", "error")
        return redirect(url_for("patient_change_password"))
    if not check_password_hash(profile.password, current_password):
        flash("Your current password is incorrect.", "error")
        return redirect(url_for("patient_change_password"))
    if len(new_password) < 8:
        flash("New password must be at least 8 characters long.", "error")
        return redirect(url_for("patient_change_password"))
    if new_password != confirm_password:
        flash("New password and confirmation do not match.", "error")
        return redirect(url_for("patient_change_password"))

    profile.password = generate_password_hash(new_password)
    db.session.commit()
    flash("Your password was changed successfully.", "success")
    return redirect(url_for("patient_change_password"))


def update_role_password(profile, redirect_endpoint):
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not current_password or not new_password or not confirm_password:
        flash("Please complete all password fields.", "error")
        return redirect(url_for(redirect_endpoint))
    if not check_password_hash(profile.password, current_password):
        flash("Your current password is incorrect.", "error")
        return redirect(url_for(redirect_endpoint))
    if len(new_password) < 8:
        flash("New password must be at least 8 characters long.", "error")
        return redirect(url_for(redirect_endpoint))
    if new_password != confirm_password:
        flash("New password and confirmation do not match.", "error")
        return redirect(url_for(redirect_endpoint))

    profile.password = generate_password_hash(new_password)
    db.session.commit()
    flash("Your password was changed successfully.", "success")
    return redirect(url_for(redirect_endpoint))


@app.route("/admin/profile/password", methods=["GET", "POST"])
def admin_change_password():
    if not require_admin():
        return redirect(url_for("admin_login"))
    profile = db.session.get(Admin, session["user_id"])
    if profile is None:
        session.clear()
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        return update_role_password(profile, "admin_change_password")
    return render_template(
        "change_password.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        portal_label="ADMIN PORTAL",
    )


@app.route("/doctor/profile/password", methods=["GET", "POST"])
def doctor_change_password():
    if session.get("role") != "doctor":
        flash("Please log in as a doctor.", "error")
        return redirect(url_for("doctor_login"))
    profile = db.session.get(Doctor, session["user_id"])
    if profile is None:
        session.clear()
        return redirect(url_for("doctor_login"))
    if request.method == "POST":
        return update_role_password(profile, "doctor_change_password")
    return render_template(
        "change_password.html",
        profile=profile,
        dashboard_endpoint="doctor_dashboard",
        portal_label="DOCTOR PORTAL",
    )


@app.route("/receptionist/profile/password", methods=["GET", "POST"])
def receptionist_change_password():
    if session.get("role") != "receptionist":
        flash("Please log in as a receptionist.", "error")
        return redirect(url_for("receptionist_login"))
    profile = db.session.get(Receptionist, session["user_id"])
    if profile is None:
        session.clear()
        return redirect(url_for("receptionist_login"))
    if request.method == "POST":
        return update_role_password(profile, "receptionist_change_password")
    return render_template(
        "change_password.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        portal_label="RECEPTIONIST PORTAL",
    )


@app.route("/admin/find-doctors", endpoint="admin_find_doctors")
@app.route("/patient/doctors")
def patient_find_doctors():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    role = session.get("role")
    if role not in {"admin", "patient"}:
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile_model = Admin if role == "admin" else Patient
    profile = db.session.get(profile_model, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    find_doctors_endpoint = (
        "admin_find_doctors" if role == "admin" else "patient_find_doctors"
    )
    name = request.args.get("name", "").strip()
    specialization = request.args.get("specialization", "").strip()
    department_id = request.args.get("department_id", "").strip()

    doctors_query = Doctor.query
    if name:
        doctors_query = doctors_query.filter(Doctor.name.ilike(f"%{name}%"))

    if specialization:
        doctors_query = doctors_query.join(Doctor.specialization).filter(
            db.func.lower(Specialization.name) == specialization.lower()
        )

    if department_id:
        try:
            department_id_value = int(department_id)
        except ValueError:
            flash("Please choose a valid department.", "error")
            return redirect(url_for(find_doctors_endpoint))
        doctors_query = doctors_query.filter(
            Doctor.specialization.has(
                Specialization.department.has(Department.id == department_id_value)
            )
        )

    doctors = doctors_query.order_by(Doctor.name).all()
    specializations = [
        specialization_name
        for (specialization_name,) in Specialization.query.with_entities(
            Specialization.name
        )
        .filter(Specialization.name.isnot(None), Specialization.name != "")
        .distinct()
        .order_by(Specialization.name)
        .all()
    ]
    departments = Department.query.order_by(Department.name).all()

    return render_template(
        "patient_find_doctors.html",
        profile=profile,
        dashboard_endpoint="patient_dashboard",
        doctors=doctors,
        specializations=specializations,
        departments=departments,
        filters={
            "name": name,
            "specialization": specialization,
            "department_id": department_id,
        },
        is_admin=role == "admin",
    )


@app.route("/patient/appointments")
def patient_appointments():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Patient, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    appointment_view = request.args.get("view", "upcoming").strip().lower()
    valid_views = {"upcoming", "pending", "confirmed", "completed", "cancelled"}
    if appointment_view not in valid_views:
        flash("That appointment category is not available.", "error")
        appointment_view = "upcoming"

    today = date.today()
    patient_appointments_query = Appointment.query.filter_by(patient_id=profile.id)
    active_statuses = ("scheduled", "not_confirmed", "confirmed")
    upcoming_filter = db.and_(
        Appointment.appointment_date >= today,
        Appointment.status.in_(active_statuses),
    )
    pending_filter = db.and_(
        Appointment.appointment_date >= today,
        Appointment.status.in_(("scheduled", "not_confirmed")),
    )
    confirmed_filter = db.and_(
        Appointment.appointment_date >= today,
        Appointment.status == "confirmed",
    )
    appointment_counts = {
        "upcoming": patient_appointments_query.filter(upcoming_filter).count(),
        "pending": patient_appointments_query.filter(pending_filter).count(),
        "confirmed": patient_appointments_query.filter(confirmed_filter).count(),
        "completed": patient_appointments_query.filter_by(status="completed").count(),
        "cancelled": patient_appointments_query.filter_by(status="cancelled").count(),
    }

    appointments_query = patient_appointments_query
    if appointment_view == "upcoming":
        appointments_query = appointments_query.filter(upcoming_filter)
    elif appointment_view == "pending":
        appointments_query = appointments_query.filter(pending_filter)
    elif appointment_view == "confirmed":
        appointments_query = appointments_query.filter(confirmed_filter)
    else:
        appointments_query = appointments_query.filter_by(status=appointment_view)

    appointments = appointments_query.order_by(
        Appointment.appointment_date, Appointment.appointment_time
    ).all()
    return render_template(
        "patient_appointments.html",
        profile=profile,
        dashboard_endpoint="patient_dashboard",
        appointments=appointments,
        appointment_view=appointment_view,
        appointment_counts=appointment_counts,
    )


@app.route("/patient/appointments/<int:appointment_id>/cancel", methods=["POST"])
def patient_cancel_appointment(appointment_id):
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    patient = db.session.get(Patient, session["user_id"])
    if patient is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None or appointment.patient_id != patient.id:
        flash("Appointment not found.", "error")
        return redirect(url_for("patient_appointments"))
    if appointment.status not in {"scheduled", "confirmed", "not_confirmed"}:
        flash("This appointment is already cancelled or cannot be cancelled.", "error")
        return redirect(url_for("patient_appointments"))

    settings = HospitalSettings.query.first()
    cancellation_hours = settings.appointment_cancellation_hours if settings else 24
    appointment_datetime = datetime.combine(
        appointment.appointment_date,
        appointment.appointment_time,
    )
    if datetime.now() > appointment_datetime - timedelta(hours=cancellation_hours):
        flash(
            f"Appointments must be cancelled at least {cancellation_hours} hours before the scheduled time.",
            "error",
        )
        return redirect(url_for("patient_appointments"))

    appointment.status = "cancelled"
    add_appointment_notification(
        appointment,
        "status_updated",
        "Appointment status updated",
        (
            f"Your appointment with Dr. {appointment.doctor.name} on "
            f"{appointment.appointment_date.strftime('%B %d, %Y')} at "
            f"{appointment.appointment_time.strftime('%I:%M %p')} was cancelled."
        ),
    )
    db.session.commit()
    flash("Appointment cancelled successfully.", "success")
    return redirect(url_for("patient_appointments"))


@app.route("/patient/appointments/<int:appointment_id>/reschedule", methods=["GET", "POST"])
def patient_reschedule_appointment(appointment_id):
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))
    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    patient = db.session.get(Patient, session["user_id"])
    if patient is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None or appointment.patient_id != patient.id:
        flash("Appointment not found.", "error")
        return redirect(url_for("patient_appointments"))
    if appointment.status not in {"scheduled", "confirmed", "not_confirmed"}:
        flash("This appointment cannot be rescheduled.", "error")
        return redirect(url_for("patient_appointments"))

    if request.method == "POST":
        if not required_form_fields(
            "appointment_date", "appointment_hour", "appointment_minute", "appointment_period"
        ):
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))
        try:
            appointment_date = date.fromisoformat(request.form["appointment_date"])
            hour = int(request.form["appointment_hour"])
            minute = int(request.form["appointment_minute"])
            period = request.form["appointment_period"].upper()
            if hour < 1 or hour > 12 or minute < 0 or minute > 59 or period not in {"AM", "PM"}:
                raise ValueError
            appointment_time = time(hour % 12 + (12 if period == "PM" else 0), minute)
        except ValueError:
            flash("Please enter a valid appointment date and time.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))

        if appointment_date < date.today():
            flash("Appointment date cannot be in the past.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))

        doctor = appointment.doctor
        appointment_month = appointment_date.strftime("%Y-%m")
        if not doctor.is_available:
            flash("This doctor is not currently available.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))
        if (
            (doctor.availability_month_from and appointment_month < doctor.availability_month_from)
            or (doctor.availability_month_to and appointment_month > doctor.availability_month_to)
        ):
            flash("The selected date is outside this doctor's available months.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))
        working_days = (doctor.working_days or "").split(",")
        if working_days and working_days != [""] and appointment_date.strftime("%A") not in working_days:
            flash("The selected date is not one of this doctor's working days.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))
        if appointment_date.isoformat() in (doctor.leave_dates or "").split(","):
            flash("The selected date is a leave day for this doctor.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))
        if (
            (doctor.availability_time_from and appointment_time < doctor.availability_time_from)
            or (doctor.availability_time_to and appointment_time >= doctor.availability_time_to)
        ):
            flash("The selected time is outside this doctor's available hours.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))

        conflicting_appointment = Appointment.query.filter(
            Appointment.doctor_id == doctor.id,
            Appointment.appointment_date == appointment_date,
            Appointment.appointment_time == appointment_time,
            Appointment.id != appointment.id,
        ).first()
        if conflicting_appointment is not None:
            flash("That doctor already has an appointment at the selected time.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))

        appointment.appointment_date = appointment_date
        appointment.appointment_time = appointment_time
        try:
            add_appointment_notification(
                appointment,
                "appointment_rescheduled",
                "Appointment rescheduled",
                (
                    f"Your appointment with Dr. {doctor.name} was rescheduled to "
                    f"{appointment_date.strftime('%B %d, %Y')} at "
                    f"{appointment_time.strftime('%I:%M %p')}."
                ),
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That doctor already has an appointment at the selected time.", "error")
            return redirect(url_for("patient_reschedule_appointment", appointment_id=appointment.id))
        flash("Appointment rescheduled successfully.", "success")
        return redirect(url_for("patient_appointments", view="upcoming"))

    return render_template(
        "patient_reschedule_appointment.html",
        profile=patient,
        dashboard_endpoint="patient_dashboard",
        appointment=appointment,
        minimum_date=date.today().isoformat(),
    )


@app.route("/patient/appointments/quick", methods=["POST"])
def quick_patient_appointment():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))

    if session.get("role") != "patient":
        flash("You do not have access to this page.", "error")
        return redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Patient, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return redirect(url_for("home"))

    settings = HospitalSettings.query.first()
    if settings is not None and not settings.appointment_booking_enabled:
        flash("Online appointment booking is currently disabled.", "error")
        return redirect(url_for("patient_dashboard"))

    if not required_form_fields("doctor_id", "appointment_date", "appointment_hour", "appointment_minute", "appointment_period"):
        return redirect(url_for("patient_dashboard"))

    try:
        doctor_id = int(request.form["doctor_id"])
        appointment_date = date.fromisoformat(request.form["appointment_date"])
        hour = int(request.form["appointment_hour"])
        minute = int(request.form["appointment_minute"])
        period = request.form["appointment_period"].upper()
        if hour < 1 or hour > 12 or minute < 0 or minute > 59 or period not in {"AM", "PM"}:
            raise ValueError
        appointment_time = time(hour % 12 + (12 if period == "PM" else 0), minute)
    except ValueError:
        flash("Please enter a valid doctor, date, and time.", "error")
        return redirect(url_for("patient_dashboard"))

    doctor = db.session.get(Doctor, doctor_id)
    if doctor is None or not doctor.is_available:
        flash("Please choose a valid available doctor.", "error")
        return redirect(url_for("patient_dashboard"))

    if appointment_date < date.today():
        flash("Appointment date cannot be in the past.", "error")
        return redirect(url_for("patient_dashboard"))

    appointment_month = appointment_date.strftime("%Y-%m")
    if (
        (doctor.availability_month_from and appointment_month < doctor.availability_month_from)
        or (doctor.availability_month_to and appointment_month > doctor.availability_month_to)
    ):
        flash("The selected date is outside this doctor's available months.", "error")
        return redirect(url_for("patient_dashboard"))
    working_days = (doctor.working_days or "").split(",")
    if working_days and working_days != [""] and appointment_date.strftime("%A") not in working_days:
        flash("The selected date is not one of this doctor's working days.", "error")
        return redirect(url_for("patient_dashboard"))
    if appointment_date.isoformat() in (doctor.leave_dates or "").split(","):
        flash("The selected date is a leave day for this doctor.", "error")
        return redirect(url_for("patient_dashboard"))
    if (
        (doctor.availability_time_from and appointment_time < doctor.availability_time_from)
        or (doctor.availability_time_to and appointment_time >= doctor.availability_time_to)
    ):
        flash("The selected time is outside this doctor's available hours.", "error")
        return redirect(url_for("patient_dashboard"))

    existing = Appointment.query.filter_by(
        doctor_id=doctor.id,
        appointment_date=appointment_date,
        appointment_time=appointment_time,
    ).first()
    if existing is not None:
        flash("That doctor already has an appointment at the selected time.", "error")
        return redirect(url_for("patient_dashboard"))

    appointment = Appointment(
        patient_id=profile.id,
        doctor_id=doctor.id,
        appointment_date=appointment_date,
        appointment_time=appointment_time,
        status="scheduled",
    )
    db.session.add(appointment)
    try:
        db.session.flush()
        add_appointment_notification(
            appointment,
            "appointment_booked",
            "Appointment booked",
            (
                f"Your appointment with Dr. {doctor.name} was booked for "
                f"{appointment_date.strftime('%B %d, %Y')} at "
                f"{appointment_time.strftime('%I:%M %p')}. "
                "Status: Scheduled."
            ),
        )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("That doctor already has an appointment at the selected time.", "error")
        return redirect(url_for("patient_dashboard"))

    flash("Appointment booked successfully.", "success")
    return redirect(url_for("patient_appointments"))


@app.route("/receptionist/dashboard")
def receptionist_dashboard():
    return render_role_dashboard(
        "receptionist", Receptionist, "receptionist_dashboard.html"
    )


def receptionist_profile_or_redirect():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return None, redirect(url_for("home"))

    if session.get("role") != "receptionist":
        flash("You do not have access to this page.", "error")
        return None, redirect(role_dashboard_url(session.get("role")))

    profile = db.session.get(Receptionist, session["user_id"])
    if profile is None:
        session.clear()
        flash("Your account could not be found. Please log in again.", "error")
        return None, redirect(url_for("home"))

    return profile, None


@app.route("/receptionist/profile")
def receptionist_profile():
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response

    return render_template(
        "receptionist_profile.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
    )


@app.route("/receptionist/patients/register", methods=["GET", "POST"])
def receptionist_patient_registration():
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response

    if request.method == "POST":
        if (
            required_form_fields(
                "name", "email", "age", "password", "mobile_number", "gender"
            )
            and valid_registration_fields()
            and valid_patient_values()
        ):
            add_details(
                Patient,
                duplicate_message="That email, patient ID, or mobile number is already registered.",
                patient_id=next_patient_id(),
                mobile_number=request.form["mobile_number"].strip(),
                gender=request.form["gender"].strip(),
            )
            return redirect(url_for("receptionist_patient_registration"))

    return render_template(
        "receptionist_patient_registration.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
    )


@app.route("/receptionist/patients")
def receptionist_patient_management():
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response

    search_query = request.args.get("q", "").strip()
    patients_query = Patient.query
    if search_query:
        search_term = f"%{search_query}%"
        patients_query = patients_query.filter(
            db.or_(
                Patient.name.ilike(search_term),
                Patient.email.ilike(search_term),
                Patient.patient_id.ilike(search_term),
                Patient.mobile_number.ilike(search_term),
            )
        )
    patients = patients_query.order_by(Patient.name).all()

    return render_template(
        "receptionist_patients.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        patients=patients,
        search_query=search_query,
    )


@app.route("/receptionist/patients/<int:patient_id>")
def receptionist_view_patient(patient_id):
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response

    patient = db.session.get(Patient, patient_id)
    if patient is None:
        flash("Patient not found.", "error")
        return redirect(url_for("receptionist_patient_management"))

    return render_template(
        "receptionist_patient_detail.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        patient=patient,
    )


@app.route("/receptionist/patients/<int:patient_id>/edit", methods=["GET", "POST"])
def receptionist_edit_patient(patient_id):
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        flash("Patient not found.", "error")
        return redirect(url_for("receptionist_patient_management"))
    if request.method == "POST":
        if required_form_fields("name", "age", "email", "mobile_number", "gender") and valid_age() and valid_patient_values(exclude_patient_id=patient.id):
            patient.name = request.form["name"].strip()
            patient.age = int(request.form["age"].strip())
            patient.email = request.form["email"].strip().lower()
            patient.mobile_number = request.form["mobile_number"].strip()
            patient.gender = request.form["gender"].strip()
            new_password = request.form.get("password", "").strip()
            if new_password:
                if len(new_password) < 8:
                    flash("Password must be at least 8 characters long.", "error")
                    return redirect(url_for("receptionist_edit_patient", patient_id=patient.id))
                patient.password = generate_password_hash(new_password)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("That email or mobile number is already registered.", "error")
                return redirect(url_for("receptionist_edit_patient", patient_id=patient.id))
            flash("Patient updated successfully.", "success")
            return redirect(url_for("receptionist_view_patient", patient_id=patient.id))
    return render_template(
        "receptionist_patient_registration.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        edit_patient=patient,
    )


@app.route("/receptionist/patients/<int:patient_id>/delete", methods=["POST"])
def receptionist_delete_patient(patient_id):
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        flash("Patient not found.", "error")
    elif Appointment.query.filter_by(patient_id=patient.id).first() is not None:
        flash("This patient cannot be cancelled because appointment records are linked to the account.", "error")
    else:
        db.session.delete(patient)
        db.session.commit()
        flash("Patient registration cancelled.", "success")
    return redirect(url_for("receptionist_patient_management"))


@app.route("/receptionist/appointments/book", methods=["GET", "POST"])
def receptionist_appointment_booking():
    return handle_receptionist_appointment_booking()


@app.route("/receptionist/appointments/walk-in", methods=["GET", "POST"])
def receptionist_walk_in_appointment():
    return handle_receptionist_appointment_booking(walk_in=True)


@app.route("/receptionist/doctors/availability")
def receptionist_doctor_availability():
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response

    selected_date = request.args.get("appointment_date", "").strip()
    selected_time = request.args.get("appointment_time", "").strip()
    appointment_date = None
    appointment_time = None
    if selected_date or selected_time:
        if not selected_date or not selected_time:
            flash("Choose both an appointment date and time.", "error")
        else:
            try:
                appointment_date = date.fromisoformat(selected_date)
                appointment_time = time.fromisoformat(selected_time)
            except ValueError:
                flash("Choose a valid appointment date and time.", "error")
                appointment_date = None
                appointment_time = None

    doctors = Doctor.query.order_by(Doctor.name).all()
    booked_doctor_ids = set()
    if appointment_date is not None and appointment_time is not None:
        if appointment_date < date.today():
            flash("Appointment date cannot be in the past.", "error")
        else:
            booked_doctor_ids = {
                doctor_id
                for (doctor_id,) in Appointment.query.filter_by(
                    appointment_date=appointment_date,
                    appointment_time=appointment_time,
                ).filter(Appointment.status != "cancelled").with_entities(Appointment.doctor_id)
            }

    doctor_availability = []
    for doctor in doctors:
        status = "Available" if doctor.is_available else "Unavailable"
        reason = "Select a date and time to check the appointment slot."
        if not doctor.is_available:
            reason = "Doctor is marked unavailable."
        elif appointment_date is not None and appointment_time is not None:
            if appointment_date < date.today():
                status = "Unavailable"
                reason = "Appointment date cannot be in the past."
            else:
                appointment_month = appointment_date.strftime("%Y-%m")
                working_days = (doctor.working_days or "").split(",")
                if working_days and working_days != [""] and appointment_date.strftime("%A") not in working_days:
                    status = "Unavailable"
                    reason = "The doctor does not work on this weekday."
                elif appointment_date.isoformat() in (doctor.leave_dates or "").split(","):
                    status = "Unavailable"
                    reason = "The doctor is on leave for this date."
                elif (
                    (
                        doctor.availability_month_from
                        and appointment_month < doctor.availability_month_from
                    )
                    or (
                        doctor.availability_month_to
                        and appointment_month > doctor.availability_month_to
                    )
                ):
                    status = "Unavailable"
                    reason = "Outside the doctor's available months."
                elif (
                    (
                        doctor.availability_time_from
                        and appointment_time < doctor.availability_time_from
                    )
                    or (
                        doctor.availability_time_to
                        and appointment_time >= doctor.availability_time_to
                    )
                ):
                    status = "Unavailable"
                    reason = "Outside the doctor's available hours."
                elif doctor.id in booked_doctor_ids:
                    status = "Unavailable"
                    reason = "This appointment slot is already booked."
                else:
                    reason = "Available for the selected date and time."

        doctor_availability.append(
            {"doctor": doctor, "status": status, "reason": reason}
        )

    return render_template(
        "receptionist_doctor_availability.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        doctor_availability=doctor_availability,
        selected_date=selected_date,
        selected_time=selected_time,
        slot_checked=appointment_date is not None and appointment_time is not None,
        minimum_date=date.today().isoformat(),
    )


@app.route("/receptionist/appointments")
def receptionist_appointment_management():
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response

    selected_date = request.args.get("appointment_date", "").strip()
    appointments_query = Appointment.query
    if selected_date:
        try:
            appointment_day = date.fromisoformat(selected_date)
        except ValueError:
            appointment_day = None
            selected_date = ""
        if appointment_day:
            appointments_query = appointments_query.filter_by(appointment_date=appointment_day)
    appointments = appointments_query.order_by(
        Appointment.appointment_date, Appointment.appointment_time
    ).all()
    return render_template(
        "receptionist_appointment_management.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        appointments=appointments,
        appointment_records_heading="Appointments for " + selected_date if selected_date else "All Appointments",
        selected_date=selected_date,
    )


@app.route("/receptionist/check-in", methods=["GET", "POST"])
def receptionist_check_in():
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response
    if request.method == "POST":
        try:
            appointment_id = int(request.form.get("appointment_id", ""))
        except ValueError:
            flash("Choose a valid appointment.", "error")
            return redirect(url_for("receptionist_check_in"))
        appointment = db.session.get(Appointment, appointment_id)
        next_status = request.form.get("status", "")
        transitions = {
            "scheduled": {"checked_in"},
            "not_confirmed": {"checked_in"},
            "confirmed": {"checked_in"},
            "checked_in": {"in_progress"},
            "in_progress": {"completed"},
        }
        if appointment is None or next_status not in transitions.get(appointment.status, set()):
            flash("That appointment status update is not allowed.", "error")
        else:
            appointment.status = next_status
            db.session.commit()
            flash(f"Appointment status updated to {next_status.replace('_', ' ')}.", "success")
        return redirect(url_for("receptionist_check_in", appointment_date=request.form.get("appointment_date", date.today().isoformat())))

    selected_date_text = request.args.get("appointment_date", "").strip()
    appointments_query = Appointment.query.filter(
        Appointment.status.in_(("scheduled", "not_confirmed", "confirmed", "checked_in", "in_progress"))
    )
    if selected_date_text:
        try:
            selected_date = date.fromisoformat(selected_date_text)
            appointments_query = appointments_query.filter_by(appointment_date=selected_date)
        except ValueError:
            selected_date_text = ""
    appointments = appointments_query.order_by(
        Appointment.appointment_date, Appointment.appointment_time
    ).all()
    return render_template(
        "receptionist_check_in.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        appointments=appointments,
        selected_date=selected_date_text,
    )


@app.route("/receptionist/reports/appointments")
def receptionist_appointment_report():
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response
    today = date.today()
    earliest = db.session.query(db.func.min(Appointment.appointment_date)).scalar()
    latest = db.session.query(db.func.max(Appointment.appointment_date)).scalar()
    default_start = earliest or today
    default_end = latest or today
    start_text = request.args.get("date_from", default_start.isoformat())
    end_text = request.args.get("date_to", default_end.isoformat())
    try:
        date_from = date.fromisoformat(start_text)
        date_to = date.fromisoformat(end_text)
        if date_from > date_to:
            raise ValueError
    except ValueError:
        flash("Choose a valid report date range.", "error")
        date_from, date_to = default_start, default_end
        start_text, end_text = date_from.isoformat(), date_to.isoformat()
    records = (
        Appointment.query.filter(
            Appointment.appointment_date >= date_from,
            Appointment.appointment_date <= date_to,
        )
        .order_by(Appointment.appointment_date, Appointment.appointment_time)
        .all()
    )
    status_counts = {}
    for appointment in records:
        status_counts[appointment.status] = status_counts.get(appointment.status, 0) + 1
    if request.args.get("format") == "pdf":
        pdf_buffer = BytesIO()
        document = SimpleDocTemplate(
            pdf_buffer, pagesize=letter, rightMargin=0.55 * inch,
            leftMargin=0.55 * inch, topMargin=0.55 * inch,
            bottomMargin=0.55 * inch,
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReceptionistAppointmentReportTitle", parent=styles["Heading1"],
            alignment=TA_CENTER, textColor=colors.HexColor("#166534"),
            spaceAfter=12,
        )
        story = [
            Paragraph("CarePoint - Appointment Report", title_style),
            Paragraph(f"<b>Period:</b> {date_from.isoformat()} to {date_to.isoformat()}", styles["BodyText"]),
            Paragraph(f"<b>Total appointments:</b> {len(records)}", styles["BodyText"]),
            Spacer(1, 12),
        ]
        table_data = [["Date", "Time", "Patient", "Doctor", "Status"]]
        for appointment in records:
            table_data.append([
                appointment.appointment_date.strftime("%b %d, %Y"),
                appointment.appointment_time.strftime("%I:%M %p"),
                escape(appointment.patient.name), escape(appointment.doctor.name),
                escape(appointment.status.replace("_", " ").title()),
            ])
        if not records:
            table_data.append(["No appointments found", "", "", "", ""])
        report_table = Table(table_data, repeatRows=1, colWidths=[1.05 * inch, 0.85 * inch, 1.65 * inch, 1.65 * inch, 1.25 * inch])
        report_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#166534")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#bcd9c5")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f7f5")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(report_table)
        document.build(story)
        pdf_buffer.seek(0)
        return send_file(
            pdf_buffer, mimetype="application/pdf", as_attachment=True,
            download_name=f"appointment-report-{date_from.isoformat()}-to-{date_to.isoformat()}.pdf",
        )
    return render_template(
        "receptionist_appointment_report.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        records=records,
        status_counts=status_counts,
        date_from=start_text,
        date_to=end_text,
    )


@app.route("/receptionist/appointments/<int:appointment_id>")
def receptionist_view_appointment(appointment_id):
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response
    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None:
        flash("Appointment not found.", "error")
        return redirect(url_for("receptionist_appointment_report"))
    return render_template(
        "receptionist_appointment_detail.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        appointment=appointment,
    )


@app.route("/receptionist/appointments/<int:appointment_id>/edit", methods=["GET", "POST"])
def receptionist_edit_appointment(appointment_id):
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response
    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None or appointment.status not in {"scheduled", "not_confirmed", "confirmed"}:
        flash("This appointment cannot be edited.", "error")
        return redirect(url_for("receptionist_appointment_booking"))
    patients = Patient.query.order_by(Patient.name).all()
    doctors = Doctor.query.filter_by(is_available=True).order_by(Doctor.name).all()
    if request.method == "POST":
        try:
            patient_id = int(request.form.get("patient_id", ""))
            doctor_id = int(request.form.get("doctor_id", ""))
            new_date = date.fromisoformat(request.form.get("appointment_date", ""))
            new_time = time.fromisoformat(request.form.get("appointment_time", ""))
        except ValueError:
            flash("Choose a valid patient, doctor, date, and time.", "error")
            return redirect(url_for("receptionist_edit_appointment", appointment_id=appointment.id))
        patient = db.session.get(Patient, patient_id)
        doctor = Doctor.query.filter_by(id=doctor_id, is_available=True).first()
        if patient is None or doctor is None or new_date < date.today():
            flash("Choose a valid patient, available doctor, and future date.", "error")
            return redirect(url_for("receptionist_edit_appointment", appointment_id=appointment.id))
        appointment_month = new_date.strftime("%Y-%m")
        working_days = (doctor.working_days or "").split(",")
        if (working_days and working_days != [""] and new_date.strftime("%A") not in working_days):
            flash("Choose one of the doctor's working days.", "error")
            return redirect(url_for("receptionist_edit_appointment", appointment_id=appointment.id))
        if ((doctor.availability_month_from and appointment_month < doctor.availability_month_from)
                or (doctor.availability_month_to and appointment_month > doctor.availability_month_to)
                or (doctor.availability_time_from and new_time < doctor.availability_time_from)
                or (doctor.availability_time_to and new_time >= doctor.availability_time_to)
                or new_date.isoformat() in (doctor.leave_dates or "").split(",")):
            flash("The selected time is outside the doctor's availability.", "error")
            return redirect(url_for("receptionist_edit_appointment", appointment_id=appointment.id))
        conflict = Appointment.query.filter(
            Appointment.doctor_id == doctor.id,
            Appointment.appointment_date == new_date,
            Appointment.appointment_time == new_time,
            Appointment.id != appointment.id,
            Appointment.status != "cancelled",
        ).first()
        if conflict:
            flash("That doctor already has an appointment at the selected time.", "error")
            return redirect(url_for("receptionist_edit_appointment", appointment_id=appointment.id))
        appointment.patient_id = patient.id
        appointment.doctor_id = doctor.id
        appointment.appointment_date = new_date
        appointment.appointment_time = new_time
        db.session.commit()
        flash("Appointment updated successfully.", "success")
        return redirect(url_for("receptionist_appointment_booking"))
    return render_template(
        "receptionist_appointment_booking.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        patients=patients,
        doctors=doctors,
        minimum_date=date.today().isoformat(),
        walk_in_mode=False,
        booking_endpoint="receptionist_appointment_booking",
        edit_appointment=appointment,
        appointments=[],
    )


@app.route("/receptionist/appointments/<int:appointment_id>/cancel", methods=["POST"])
def receptionist_cancel_appointment(appointment_id):
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response
    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None:
        flash("Appointment not found.", "error")
    elif appointment.status not in {"scheduled", "not_confirmed", "confirmed"}:
        flash("This appointment cannot be cancelled.", "error")
    else:
        appointment.status = "cancelled"
        add_appointment_notification(
            appointment,
            "status_updated",
            "Appointment cancelled",
            f"Your appointment with Dr. {appointment.doctor.name} on {appointment.appointment_date.strftime('%B %d, %Y')} at {appointment.appointment_time.strftime('%I:%M %p')} was cancelled by the receptionist.",
        )
        db.session.commit()
        flash("Appointment cancelled successfully.", "success")
    return redirect(url_for("receptionist_appointment_booking"))


def handle_receptionist_appointment_booking(walk_in=False):
    booking_endpoint = (
        "receptionist_walk_in_appointment"
        if walk_in
        else "receptionist_appointment_booking"
    )
    profile, response = receptionist_profile_or_redirect()
    if response is not None:
        return response

    patients = Patient.query.order_by(Patient.name).all()
    doctors = Doctor.query.filter_by(is_available=True).order_by(Doctor.name).all()

    if request.method == "POST":
        if not required_form_fields(
            "patient_id", "doctor_id", "appointment_date", "appointment_time"
        ):
            return redirect(url_for(booking_endpoint))

        try:
            patient_id = int(request.form["patient_id"])
            doctor_id = int(request.form["doctor_id"])
            appointment_date = date.fromisoformat(request.form["appointment_date"])
            appointment_time = time.fromisoformat(request.form["appointment_time"])
        except ValueError:
            flash("Please choose a valid patient, doctor, date, and time.", "error")
            return redirect(url_for(booking_endpoint))

        patient = db.session.get(Patient, patient_id)
        doctor = db.session.get(Doctor, doctor_id)
        if patient is None:
            flash("Please choose a valid patient.", "error")
            return redirect(url_for(booking_endpoint))
        if doctor is None or not doctor.is_available:
            flash("Please choose a valid available doctor.", "error")
            return redirect(url_for(booking_endpoint))
        if appointment_date < date.today():
            flash("Appointment date cannot be in the past.", "error")
            return redirect(url_for(booking_endpoint))

        appointment_month = appointment_date.strftime("%Y-%m")
        if (
            (doctor.availability_month_from and appointment_month < doctor.availability_month_from)
            or (doctor.availability_month_to and appointment_month > doctor.availability_month_to)
        ):
            flash("The selected date is outside this doctor's available months.", "error")
            return redirect(url_for(booking_endpoint))
        working_days = (doctor.working_days or "").split(",")
        if working_days and working_days != [""] and appointment_date.strftime("%A") not in working_days:
            flash("The selected date is not one of this doctor's working days.", "error")
            return redirect(url_for(booking_endpoint))
        if appointment_date.isoformat() in (doctor.leave_dates or "").split(","):
            flash("The selected date is a leave day for this doctor.", "error")
            return redirect(url_for(booking_endpoint))
        if (
            (doctor.availability_time_from and appointment_time < doctor.availability_time_from)
            or (doctor.availability_time_to and appointment_time >= doctor.availability_time_to)
        ):
            flash("The selected time is outside this doctor's available hours.", "error")
            return redirect(url_for(booking_endpoint))

        existing = Appointment.query.filter_by(
            doctor_id=doctor.id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
        ).filter(Appointment.status != "cancelled").first()
        if existing is not None:
            flash("That doctor already has an appointment at the selected time.", "error")
            return redirect(url_for(booking_endpoint))

        appointment = Appointment(
            patient_id=patient.id,
            doctor_id=doctor.id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            status="scheduled",
        )
        db.session.add(appointment)
        try:
            db.session.flush()
            add_appointment_notification(
                appointment,
                "appointment_booked",
                "Appointment booked",
                (
                    f"{'A walk-in appointment' if walk_in else 'An appointment'} "
                    f"with Dr. {doctor.name} was booked for "
                    f"{appointment_date.strftime('%B %d, %Y')} at "
                    f"{appointment_time.strftime('%I:%M %p')}. "
                    "Status: Scheduled."
                ),
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That doctor already has an appointment at the selected time.", "error")
            return redirect(url_for(booking_endpoint))

        flash(
            "Walk-in appointment booked successfully."
            if walk_in
            else "Appointment booked successfully.",
            "success",
        )
        return redirect(url_for(booking_endpoint))

    appointments = (
        Appointment.query.filter(
            Appointment.status.in_(("scheduled", "not_confirmed", "confirmed"))
        )
        .order_by(Appointment.appointment_date, Appointment.appointment_time)
        .all()
    )
    return render_template(
        "receptionist_appointment_booking.html",
        profile=profile,
        dashboard_endpoint="receptionist_dashboard",
        patients=patients,
        doctors=doctors,
        minimum_date=date.today().isoformat(),
        walk_in_mode=walk_in,
        booking_endpoint=booking_endpoint,
        appointments=appointments,
        appointment_records_heading="Manage Appointments",
        edit_appointment=None,
    )


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register")
def register():
    return render_template("patient_registration.html")


@app.route("/admin/setup", methods=["GET", "POST"])
def setup_admin():
    # Allow public setup only until the first admin exists. Later admins must
    # be provisioned by an existing admin rather than self-registering.
    if Admin.query.first() is not None:
        flash("Admin setup is already complete. Please log in.", "error")
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        if required_form_fields(
            "name", "email", "age", "password", "admin_id", "language"
        ) and valid_registration_fields():
            add_details(
                Admin,
                admin_id=request.form["admin_id"].strip(),
                language=request.form["language"].strip(),
            )
            if Admin.query.first() is not None:
                return redirect(url_for("admin_login"))

    return render_template("admin_setup.html")


@app.route("/doctor", methods=["GET", "POST"])
def manage_doctors():
    if not require_admin():
        return redirect(url_for("admin_login"))

    if request.method == "GET":
        return redirect(url_for("admin_doctors"))

    if required_form_fields(
        "name", "email", "age", "password", "doctor_id", "specialization"
    ) and valid_registration_fields():
        try:
            age = int(request.form["age"].strip())
        except (TypeError, ValueError):
            flash("Doctor age must be between 30 and 70.", "error")
            return redirect(url_for("admin_doctors"))
        if not 30 <= age <= 70:
            flash("Doctor age must be between 30 and 70.", "error")
            return redirect(url_for("admin_doctors"))
        availability_month_from = request.form.get("availability_month_from", "").strip()
        availability_month_to = request.form.get("availability_month_to", "").strip()
        availability_time_from = request.form.get("availability_time_from", "").strip()
        availability_time_to = request.form.get("availability_time_to", "").strip()
        try:
            parsed_month_from = validate_month(availability_month_from)
            parsed_month_to = validate_month(availability_month_to)
            parsed_time_from = time.fromisoformat(availability_time_from) if availability_time_from else None
            parsed_time_to = time.fromisoformat(availability_time_to) if availability_time_to else None
            if parsed_month_from and parsed_month_to and parsed_month_to < parsed_month_from:
                raise ValueError
            if parsed_time_from and parsed_time_to and parsed_time_to <= parsed_time_from:
                raise ValueError
        except ValueError:
            flash("Please enter a valid availability month and time range.", "error")
            return redirect(url_for("admin_doctors"))

        specialization_name = request.form.get("specialization", "").strip()
        specialization = Specialization.query.filter(
            db.func.lower(Specialization.name) == specialization_name.lower(),
        ).first()
        if specialization is None:
            flash("Please choose a valid specialization.", "error")
            return redirect(url_for("admin_doctors"))
        add_details(
            Doctor,
            doctor_id=request.form["doctor_id"].strip(),
            category=specialization.name,
            specialization_id=specialization.id,
            department_id=specialization.department.id,
            is_available=request.form.get("availability") == "available",
            availability_month_from=parsed_month_from,
            availability_month_to=parsed_month_to,
            availability_time_from=parsed_time_from,
            availability_time_to=parsed_time_to,
        )
    return redirect(url_for("admin_doctors"))


@app.route("/admin/doctors")
def admin_doctors():
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    return render_template(
        "admin_doctors.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        doctors=Doctor.query.order_by(Doctor.name).all(),
        specializations=Specialization.query.order_by(Specialization.name).all(),
        edit_doctor=None,
    )


@app.route("/admin/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
def edit_doctor(doctor_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response

    doctor = db.session.get(Doctor, doctor_id)
    if doctor is None:
        flash("Doctor account not found.", "error")
        return redirect(url_for("admin_doctors"))

    if request.method == "POST":
        if not required_form_fields(
            "name", "email", "age", "doctor_id", "specialization"
        ):
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))
        try:
            age = int(request.form["age"].strip())
        except (TypeError, ValueError):
            flash("Please enter a valid age.", "error")
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))
        if not 30 <= age <= 70:
            flash("Doctor age must be between 30 and 70.", "error")
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        doctor_id_value = request.form["doctor_id"].strip()
        specialization_name = request.form.get("specialization", "").strip()
        specialization = Specialization.query.filter(
            db.func.lower(Specialization.name) == specialization_name.lower(),
        ).first()
        if specialization is None:
            flash("Please choose a valid specialization.", "error")
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))
        password = request.form.get("password", "").strip()

        if password and len(password) < 8:
            flash("Password must be at least 8 characters long.", "error")
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))

        availability_month_from = request.form.get("availability_month_from", "").strip()
        availability_month_to = request.form.get("availability_month_to", "").strip()
        availability_time_from = request.form.get("availability_time_from", "").strip()
        availability_time_to = request.form.get("availability_time_to", "").strip()
        try:
            parsed_month_from = validate_month(availability_month_from)
            parsed_month_to = validate_month(availability_month_to)
            parsed_time_from = time.fromisoformat(availability_time_from) if availability_time_from else None
            parsed_time_to = time.fromisoformat(availability_time_to) if availability_time_to else None
            if parsed_month_from and parsed_month_to and parsed_month_to < parsed_month_from:
                raise ValueError
            if parsed_time_from and parsed_time_to and parsed_time_to <= parsed_time_from:
                raise ValueError
        except ValueError:
            flash("Please enter a valid availability month and time range.", "error")
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))

        duplicate_email = Details.query.filter(
            Details.email == email,
            Details.id != doctor.id,
        ).first()
        duplicate_doctor_id = Doctor.query.filter(
            Doctor.doctor_id == doctor_id_value,
            Doctor.id != doctor.id,
        ).first()
        if duplicate_email or duplicate_doctor_id:
            flash("That email or doctor ID is already registered.", "error")
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))

        doctor.name = name
        doctor.email = email
        doctor.age = age
        doctor.doctor_id = doctor_id_value
        doctor.category = specialization.name
        doctor.specialization_id = specialization.id
        doctor.department_id = specialization.department.id
        doctor.is_available = request.form.get("availability") == "available"
        doctor.availability_month_from = parsed_month_from
        doctor.availability_month_to = parsed_month_to
        doctor.availability_time_from = parsed_time_from
        doctor.availability_time_to = parsed_time_to
        if password:
            doctor.password = generate_password_hash(password)

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That email or doctor ID is already registered.", "error")
            return redirect(url_for("edit_doctor", doctor_id=doctor_id))

        flash("Doctor account updated successfully.", "success")
        return redirect(url_for("admin_doctors"))

    return render_template(
        "admin_doctors.html",
        profile=profile,
        dashboard_endpoint="admin_dashboard",
        doctors=Doctor.query.order_by(Doctor.name).all(),
        specializations=Specialization.query.order_by(Specialization.name).all(),
        edit_doctor=doctor,
    )


@app.route("/admin/doctors/<int:doctor_id>/delete", methods=["POST"])
def delete_doctor(doctor_id):
    profile, response = admin_appointment_profile_or_redirect()
    if response is not None:
        return response
    del profile

    doctor = db.session.get(Doctor, doctor_id)
    if doctor is None:
        flash("Doctor account not found.", "error")
        return redirect(url_for("admin_doctors"))

    if Appointment.query.filter_by(doctor_id=doctor_id).first() is not None:
        flash("This doctor account cannot be deleted because it has appointment records.", "error")
        return redirect(url_for("admin_doctors"))

    db.session.delete(doctor)
    db.session.commit()
    flash("Doctor account deleted successfully.", "success")
    return redirect(url_for("admin_doctors"))


@app.route("/patient", methods=["POST"])
def patient():
    if (
        required_form_fields(
            "name", "email", "age", "password", "mobile_number", "gender"
        )
        and valid_registration_fields()
        and valid_patient_fields()
    ):
        gender = request.form["gender"].strip()
        add_details(
            Patient,
            duplicate_message="That email, patient ID, or mobile number is already registered.",
            patient_id=next_patient_id(),
            mobile_number=request.form["mobile_number"].strip(),
            gender=gender,
        )
    return redirect(url_for("register"))


@app.route("/receptionist", methods=["POST"])
def receptionist():
    if not require_admin():
        return redirect(url_for("admin_login"))

    return redirect(url_for("add_receptionist"))


@app.route("/about")
def about():
    return render_template("about.html")


if __name__ == "__main__":
    app.run(debug=False)
