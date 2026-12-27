import os
import unittest
from datetime import date, datetime, time, timedelta

from werkzeug.security import check_password_hash, generate_password_hash


os.environ["DATABASE_URL"] = "sqlite://"

from app import app
from models import (
    Admin,
    Appointment,
    Department,
    Doctor,
    HospitalSettings,
    Notification,
    Patient,
    Prescription,
    Receptionist,
    Specialization,
    db,
)


class RouteTestCase(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        with app.app_context():
            db.drop_all()
            db.create_all()

        self.client = app.test_client()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_home_is_available_without_an_admin(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Choose your portal", response.data)
        self.assertNotIn(b"Create a patient account", response.data)
        self.assertNotIn(b'href="/register"', response.data)

    def test_patient_login_links_keep_their_portals(self):
        response = self.client.get("/login")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'name="email"', response.data)
        self.assertIn(b'name="password"', response.data)
        self.assertIn(b"Email address or Patient ID", response.data)
        self.assertIn(b'value="patient@gmail.com"', response.data)
        self.assertIn(b'value="asdf1234"', response.data)
        self.assertNotIn(b'href="/register"', response.data)
        self.assertIn(b'href="/doctor/login"', response.data)
        self.assertIn(b'href="/admin/login"', response.data)
        self.assertIn(b'href="/receptionist/login"', response.data)
        self.assertIn(b'href="/"', response.data)
        self.assertNotIn(b'href="tel:', response.data)
        self.assertNotIn(b"7418226520", response.data)

    def test_patient_can_sign_in_with_email_or_patient_id(self):
        with app.app_context():
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("password"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            db.session.add(patient)
            db.session.commit()
            patient_id = patient.id

        for login_value in ("patient@example.com", "PAT-1001"):
            with self.subTest(login_value=login_value):
                response = self.client.post(
                    "/login",
                    data={"email": login_value, "password": "password"},
                )
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers["Location"], "/patient/dashboard")
                with self.client.session_transaction() as session:
                    self.assertEqual(session["user_id"], patient_id)
                    self.assertEqual(session["role"], "patient")

    def test_patient_can_view_and_update_my_profile(self):
        with app.app_context():
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("password"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            db.session.add(patient)
            db.session.commit()
            patient_id = patient.id

        with self.client.session_transaction() as session:
            session["user_id"] = patient_id
            session["user_name"] = "Patient One"
            session["role"] = "patient"

        response = self.client.get("/patient/profile")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"My Profile", response.data)
        self.assertIn(b"Save profile", response.data)
        self.assertIn(b"Change password", response.data)
        self.assertIn(b"Patient ID: PAT-1001", response.data)

        response = self.client.post(
            "/patient/profile",
            data={
                "name": "Patient Updated",
                "email": "patient.updated@example.com",
                "age": "31",
                "mobile_number": "9876543211",
                "gender": "Male",
                "password": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/patient/profile")

        with app.app_context():
            patient = db.session.get(Patient, patient_id)
            self.assertEqual(patient.name, "Patient Updated")
            self.assertEqual(patient.email, "patient.updated@example.com")
            self.assertEqual(patient.age, 31)
            self.assertEqual(patient.mobile_number, "9876543211")
            self.assertEqual(patient.gender, "Male")

    def test_patient_password_change_requires_current_password_and_confirmation(self):
        with app.app_context():
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("old-password"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            db.session.add(patient)
            db.session.commit()
            patient_id = patient.id

        with self.client.session_transaction() as session:
            session["user_id"] = patient_id
            session["user_name"] = "Patient One"
            session["role"] = "patient"

        page_response = self.client.get("/patient/profile/password")
        self.assertEqual(page_response.status_code, 200)
        self.assertIn(b"Change Password", page_response.data)
        self.assertIn(b'name="current_password"', page_response.data)
        self.assertIn(b'name="new_password"', page_response.data)
        self.assertIn(b'name="confirm_password"', page_response.data)

        response = self.client.post(
            "/patient/profile/password",
            data={
                "current_password": "wrong-password",
                "new_password": "new-password",
                "confirm_password": "new-password",
            },
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            patient = db.session.get(Patient, patient_id)
            self.assertTrue(check_password_hash(patient.password, "old-password"))

        response = self.client.post(
            "/patient/profile/password",
            data={
                "current_password": "old-password",
                "new_password": "new-password",
                "confirm_password": "different-password",
            },
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            patient = db.session.get(Patient, patient_id)
            self.assertTrue(check_password_hash(patient.password, "old-password"))

        response = self.client.post(
            "/patient/profile/password",
            data={
                "current_password": "old-password",
                "new_password": "new-password",
                "confirm_password": "new-password",
            },
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            patient = db.session.get(Patient, patient_id)
            self.assertTrue(check_password_hash(patient.password, "new-password"))

    def test_patient_sidebar_places_logout_last_and_logs_out(self):
        with app.app_context():
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("password"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            db.session.add(patient)
            db.session.commit()
            patient_id = patient.id

        with self.client.session_transaction() as session:
            session["user_id"] = patient_id
            session["user_name"] = "Patient One"
            session["role"] = "patient"

        response = self.client.get("/patient/dashboard")
        self.assertEqual(response.status_code, 200)
        sidebar_menu = response.data.split(
            b'<nav class="sidebar-menu">', 1
        )[1].split(b"</nav>", 1)[0]
        self.assertNotIn(b"Security", sidebar_menu)
        self.assertLess(
            sidebar_menu.index(b"Change Password"),
            sidebar_menu.index(b"Logout"),
        )
        last_sidebar_link = sidebar_menu.rstrip().rsplit(b'<a class="sidebar-link', 1)[1]
        self.assertIn(b'href="/logout"', last_sidebar_link)

        logout_response = self.client.get("/logout")
        self.assertEqual(logout_response.status_code, 302)
        self.assertEqual(logout_response.headers["Location"], "/login")
        with self.client.session_transaction() as session:
            self.assertNotIn("user_id", session)

    def test_patient_can_find_doctors_with_search_filters(self):
        with app.app_context():
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("password"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            department = Department(
                department_id="DEPT-1001",
                name="Heart Care",
                description="",
                is_active=True,
            )
            available_doctor = Doctor(
                name="Doctor Available",
                email="available@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-1001",
                category="Cardiology",
                is_available=True,
                department=department,
            )
            unavailable_doctor = Doctor(
                name="Doctor Unavailable",
                email="unavailable@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-1002",
                category="Cardiology",
                is_available=False,
                department=department,
            )
            db.session.add_all((patient, department, available_doctor, unavailable_doctor))
            db.session.commit()
            patient_id = patient.id
            department_id = department.id

        with self.client.session_transaction() as session:
            session["user_id"] = patient_id
            session["user_name"] = "Patient One"
            session["role"] = "patient"

        response = self.client.get("/patient/doctors")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Find Doctor", response.data)
        self.assertIn(b"Search Doctor", response.data)
        self.assertIn(b"Doctor Available", response.data)
        self.assertIn(b"Doctor Unavailable", response.data)
        self.assertNotIn(b"/admin/doctors/", response.data)

        response = self.client.get(
            "/patient/doctors",
            query_string={
                "name": "Available",
                "specialization": "Cardiology",
                "department_id": department_id,
                "availability": "available",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Doctor Available", response.data)
        self.assertNotIn(b"Doctor Unavailable", response.data)

        response = self.client.get(
            "/patient/doctors",
            query_string={"availability": "unavailable"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Doctor Available", response.data)
        self.assertIn(b"Doctor Unavailable", response.data)

    def test_admin_can_find_all_doctors_and_manage_them_from_the_directory(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            first_department = Department(
                department_id="DEPT-1001",
                name="Heart Care",
                description="",
                is_active=True,
            )
            second_department = Department(
                department_id="DEPT-1002",
                name="General Care",
                description="",
                is_active=True,
            )
            first_doctor = Doctor(
                name="Doctor One",
                email="doctor1@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-1001",
                category="Cardiology",
                department=first_department,
            )
            second_doctor = Doctor(
                name="Doctor Two",
                email="doctor2@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-1002",
                category="General Medicine",
                department=second_department,
            )
            db.session.add_all(
                (admin, first_department, second_department, first_doctor, second_doctor)
            )
            db.session.commit()
            admin_id = admin.id
            first_doctor_id = first_doctor.id
            second_doctor_id = second_doctor.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/find-doctors")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Doctor One", response.data)
        self.assertIn(b"Doctor Two", response.data)
        self.assertIn(b"Find Doctor", response.data)
        self.assertIn(
            f'href="/admin/doctors/{first_doctor_id}/edit"'.encode(),
            response.data,
        )
        self.assertIn(
            f'action="/admin/doctors/{first_doctor_id}/delete"'.encode(),
            response.data,
        )
        self.assertIn(
            f'href="/admin/doctors/{second_doctor_id}/edit"'.encode(),
            response.data,
        )

    def test_each_staff_login_has_its_form_and_portal_links(self):
        for path, other_links in (
            (
                "/admin/login",
                (b'href="/login"', b'href="/doctor/login"', b'href="/receptionist/login"'),
            ),
            (
                "/doctor/login",
                (b'href="/admin/login"', b'href="/login"', b'href="/receptionist/login"'),
            ),
            (
                "/receptionist/login",
                (b'href="/admin/login"', b'href="/login"', b'href="/doctor/login"'),
            ),
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b'name="email"', response.data)
                self.assertIn(b'name="password"', response.data)
                self.assertNotIn(b'href="tel:', response.data)
                self.assertNotIn(b"7418226520", response.data)
                for link in other_links:
                    self.assertIn(link, response.data)
                self.assertIn(b'href="/"', response.data)

        admin_response = self.client.get("/admin/login")
        self.assertIn(b"Sign in to admin home", admin_response.data)
        self.assertIn(b"Secure administrator access", admin_response.data)
        self.assertIn(b"Manage doctors and reception teams", admin_response.data)

    def test_admin_home_shows_overview_after_login(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/home")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Welcome, Admin", response.data)
        self.assertIn(b"Registered doctor accounts", response.data)
        self.assertIn(b"Registered patient accounts", response.data)
        self.assertIn(b"Registered receptionist accounts", response.data)
        self.assertNotIn(b'href="tel:', response.data)
        self.assertNotIn(b"7418226520", response.data)

    def test_admin_sidebar_links_to_requested_sections(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/home")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"Doctor appointment sections", response.data)
        for link in (
            b'href="/admin/home"',
            b'href="/admin/doctors"',
            b'href="/admin/patients"',
            b'Patient Management',
            b'href="/admin/specializations"',
            b'href="/admin/departments"',
            b'Department Management',
            b'href="/admin/hospital-settings"',
            b'Hospital Settings',
            b'Reports',
            b'href="/admin/appointments/doctor"',
            b'href="/admin/receptionists"',
            b'Receptionist Management',
            b'href="/logout"',
            b'Logout',
        ):
            self.assertIn(link, response.data)

        patient_response = self.client.get("/admin/patients")
        self.assertIn(b'href="/admin/patients/add"', patient_response.data)
        self.assertIn(b'href="/admin/patients/search"', patient_response.data)

    def test_admin_can_manage_specializations(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.post(
            "/admin/specializations",
            data={"name": "Cardiology"},
        )
        self.assertEqual(response.status_code, 302)

        response = self.client.get("/admin/specializations")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Specialization Management", response.data)
        self.assertIn(b"Cardiology", response.data)

        with app.app_context():
            specialization = Specialization.query.filter_by(name="Cardiology").one()
            specialization_id = specialization.id

        response = self.client.post(
            f"/admin/specializations/{specialization_id}/delete"
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            self.assertIsNone(db.session.get(Specialization, specialization_id))

    def test_admin_can_add_edit_and_delete_departments(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/departments")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Department Management", response.data)
        self.assertIn(b'value="DEPT-1001"', response.data)
        self.assertIn(b"Active", response.data)

        response = self.client.post(
            "/admin/departments",
            data={
                "department_id": "DEPT-1001",
                "name": "Cardiology",
                "description": "Diagnosis and treatment of heart conditions.",
                "status": "active",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            department = Department.query.filter_by(department_id="DEPT-1001").one()
            department_id = department.id
            self.assertEqual(
                department.description,
                "Diagnosis and treatment of heart conditions.",
            )
            self.assertTrue(department.is_active)

        response = self.client.post(
            f"/admin/departments/{department_id}/edit",
            data={
                "department_id": "DEPT-1001",
                "name": "Cardiac Care",
                "description": "Advanced cardiac care services.",
                "status": "inactive",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            department = db.session.get(Department, department_id)
            self.assertEqual(department.name, "Cardiac Care")
            self.assertEqual(department.description, "Advanced cardiac care services.")
            self.assertFalse(department.is_active)

        response = self.client.get("/admin/departments")
        self.assertIn(b"Cardiac Care", response.data)
        self.assertIn(b"Advanced cardiac care services.", response.data)
        self.assertIn(b"Active Members", response.data)
        self.assertIn(b"Inactive", response.data)
        self.assertIn(b"Edit", response.data)
        self.assertIn(b"Delete", response.data)

        response = self.client.post(f"/admin/departments/{department_id}/delete")
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            self.assertIsNone(db.session.get(Department, department_id))

    def test_admin_reports_show_all_report_types(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/reports")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Monthly Report", response.data)

    def test_admin_can_create_and_download_monthly_report(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="monthly-admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-MONTHLY",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/reports/monthly?month=2026-12")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Create &amp; Show Report", response.data)
        self.assertIn(b"2026-12", response.data)

        response = self.client.get("/admin/reports/monthly/download?month=2026-12")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "application/pdf")
        self.assertIn(b"monthly-report-2026-12.pdf", response.headers["Content-Disposition"].encode())

    def test_admin_can_update_hospital_settings(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/hospital-settings")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Hospital Information", response.data)
        self.assertIn(b"Working Hours", response.data)
        self.assertIn(b"Working Days", response.data)
        self.assertIn(b"Appointment Settings", response.data)
        self.assertIn(b"Contact Information", response.data)

        response = self.client.post(
            "/admin/hospital-settings",
            data={
                "hospital_name": "CarePoint Medical Center",
                "hospital_address": "123 Health Street",
                "working_hours_from": "07:30",
                "working_hours_to": "17:30",
                "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                "appointment_duration": "45",
                "appointment_booking_enabled": "enabled",
                "appointment_cancellation_hours": "48",
                "contact_phone": "9876543210",
                "contact_email": "info@carepoint.example",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            settings = HospitalSettings.query.one()
            self.assertEqual(settings.hospital_name, "CarePoint Medical Center")
            self.assertEqual(settings.appointment_duration, 45)
            self.assertEqual(settings.appointment_cancellation_hours, 48)
            self.assertEqual(settings.contact_phone, "9876543210")
            self.assertEqual(
                settings.working_days,
                "Monday,Tuesday,Wednesday,Thursday,Friday",
            )

    def test_cancellation_rule_rejects_appointments_inside_the_notice_period(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("password"),
                mobile_number="1234567890",
                gender="Female",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                age=40,
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
                is_available=True,
            )
            settings = HospitalSettings(
                hospital_name="CarePoint Hospital",
                hospital_address="123 Health Street",
                working_hours_from=time(8, 0),
                working_hours_to=time(18, 0),
                working_days="Monday,Tuesday,Wednesday,Thursday,Friday",
                appointment_duration=30,
                appointment_booking_enabled=True,
                appointment_cancellation_hours=48,
                contact_phone="9876543210",
                contact_email="info@carepoint.example",
            )
            db.session.add_all((admin, patient, doctor, settings))
            db.session.commit()
            admin_id = admin.id

            appointment_datetime = datetime.now() + timedelta(hours=24)
            appointment = Appointment(
                patient_id=patient.id,
                doctor_id=doctor.id,
                appointment_date=appointment_datetime.date(),
                appointment_time=appointment_datetime.time().replace(microsecond=0),
                status="confirmed",
            )
            db.session.add(appointment)
            db.session.commit()
            appointment_id = appointment.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.post(
            f"/admin/appointments/{appointment_id}/cancel",
            data={"return_to": "doctor"},
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            appointment = db.session.get(Appointment, appointment_id)
            self.assertEqual(appointment.status, "confirmed")

    def test_admin_can_add_view_search_edit_and_delete_patients(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.post(
            "/admin/patients/add",
            data={
                "name": "Patient One",
                "email": "patient.one@example.com",
                "age": "30",
                "password": "password123",
                "mobile_number": "9876543210",
                "gender": "Female",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            patient = Patient.query.filter_by(email="patient.one@example.com").one()
            patient_id = patient.id

        response = self.client.get("/admin/patients/search?q=Patient+One")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Patient One", response.data)

        response = self.client.get(f"/admin/patients/{patient_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"VIEW PATIENT", response.data)

        response = self.client.post(
            f"/admin/patients/{patient_id}/edit",
            data={
                "name": "Patient Updated",
                "email": "patient.updated@example.com",
                "age": "31",
                "mobile_number": "9876543211",
                "gender": "Male",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            patient = db.session.get(Patient, patient_id)
            self.assertEqual(patient.name, "Patient Updated")
            self.assertEqual(patient.age, 31)
            self.assertEqual(patient.gender, "Male")

        response = self.client.post(f"/admin/patients/{patient_id}/delete")
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            self.assertIsNone(db.session.get(Patient, patient_id))

    def test_admin_directory_and_appointment_pages_are_accessible(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        for path, heading in (
            ("admin/patients", b"Patient Management"),
            ("admin/doctors", b"Doctor Management"),
            ("admin/receptionists", b"Receptionist Management"),
            ("admin/appointments/doctor", b"Appointment Management"),
            ("admin/appointments/scheduled", b"Scheduled Appointments"),
            ("admin/appointments/cancelled", b"Cancelled Appointments"),
        ):
            with self.subTest(path=path):
                response = self.client.get(f"/{path}")
                self.assertEqual(response.status_code, 200)
                self.assertIn(heading, response.data)
                if path == "admin/doctors":
                    self.assertIn(b"Doctor Registration", response.data)
                    self.assertIn(b"Doctor ID", response.data)
                    self.assertIn(b"Specialization", response.data)
                if path == "admin/appointments/doctor":
                    self.assertIn(b"<h1>Appointment Management</h1>", response.data)
                    self.assertIn(b"<p>Doctor Appointments</p>", response.data)
                    self.assertIn(b"Appointment Management", response.data)
                    for target in (
                        b'href="/admin/appointments/new/patient"',
                        b'href="/admin/appointments/new/doctor"',
                        b'href="/admin/appointments/new/time"',
                    ):
                        self.assertIn(target, response.data)
                    self.assertIn(b'class="appointment-steps"', response.data)
                    self.assertIn(b"Your schedule is clear", response.data)
                    self.assertIn(b"Create your first appointment", response.data)
                    self.assertNotIn(b"No appointment records", response.data)

    def test_doctor_form_includes_age_and_availability_schedule(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'name="age"', response.data)
        self.assertIn(b'min="30"', response.data)
        self.assertIn(b'max="70"', response.data)
        self.assertIn(b'name="availability"', response.data)
        self.assertIn(b'name="category"', response.data)
        self.assertIn(b'name="availability_month_from"', response.data)
        self.assertIn(b'name="availability_month_to"', response.data)
        self.assertIn(b'name="availability_time_from"', response.data)
        self.assertIn(b'name="availability_time_to"', response.data)

    def test_doctor_category_is_saved_and_shown_in_admin_directory(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.post(
            "/doctor",
            data={
                "name": "Adithya",
                "email": "adithya@example.com",
                "password": "password123",
                "doctor_id": "DOC-1",
                "category": "Skin Doctor",
                "availability": "available",
            },
        )

        self.assertEqual(response.status_code, 302)
        with app.app_context():
            doctor = Doctor.query.filter_by(email="adithya@example.com").one()
            self.assertEqual(doctor.specialization.name, "Skin Doctor")

        response = self.client.get("/admin/doctors")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Specialization", response.data)
        self.assertIn(b"Skin Doctor", response.data)

    def test_admin_can_edit_and_delete_a_doctor_account(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
                category="General Physician",
                is_available=True,
            )
            db.session.add_all((admin, doctor))
            db.session.commit()
            admin_id = admin.id
            doctor_id = doctor.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get(f"/admin/doctors/{doctor_id}/edit")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Update doctor", response.data)

        response = self.client.post(
            f"/admin/doctors/{doctor_id}/edit",
            data={
                "name": "Doctor Updated",
                "email": "updated@example.com",
                "age": "45",
                "doctor_id": "DOC-2",
                "category": "Cardiology",
                "availability": "unavailable",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            updated = db.session.get(Doctor, doctor_id)
            self.assertEqual(updated.name, "Doctor Updated")
            self.assertEqual(updated.email, "updated@example.com")
            self.assertEqual(updated.doctor_id, "DOC-2")
            self.assertEqual(updated.category, "Cardiology")
            self.assertEqual(updated.age, 45)
            self.assertFalse(updated.is_available)

        response = self.client.post(f"/admin/doctors/{doctor_id}/delete")
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            self.assertIsNone(db.session.get(Doctor, doctor_id))

    def test_appointment_workflow_saves_patient_doctor_and_time(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("password"),
                mobile_number="1234567890",
                gender="Female",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                age=40,
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
                category="General Physician",
                is_available=True,
                availability_month_from="2030-01",
                availability_month_to="2030-12",
                availability_time_from=time(9, 0),
                availability_time_to=time(17, 0),
            )
            db.session.add_all((admin, patient, doctor))
            db.session.commit()
            admin_id = admin.id
            patient_id = patient.id
            doctor_id = doctor.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        patient_response = self.client.post(
            "/admin/appointments/new/patient",
            data={"patient_id": str(patient_id)},
        )
        self.assertEqual(
            patient_response.headers["Location"], "/admin/appointments/new/doctor"
        )
        doctor_page = self.client.get("/admin/appointments/new/doctor")
        self.assertEqual(doctor_page.status_code, 200)
        self.assertIn(b'name="doctor_id"', doctor_page.data)
        self.assertIn(b'id="selected-doctor-details"', doctor_page.data)
        self.assertIn(b'data-detail="category"', doctor_page.data)

        doctor_response = self.client.post(
            "/admin/appointments/new/doctor",
            data={"doctor_id": str(doctor_id)},
        )
        self.assertEqual(
            doctor_response.headers["Location"], "/admin/appointments/new/time"
        )
        time_page = self.client.get("/admin/appointments/new/time")
        self.assertEqual(time_page.status_code, 200)
        self.assertIn(b'name="appointment_date"', time_page.data)
        self.assertIn(b'name="appointment_hour"', time_page.data)
        self.assertIn(b'name="appointment_minute"', time_page.data)
        self.assertIn(b'name="appointment_period"', time_page.data)
        self.assertIn(b">AM</option>", time_page.data)
        self.assertIn(b">PM</option>", time_page.data)
        self.assertIn(b'name="appointment_confirmation"', time_page.data)
        self.assertIn(b">Confirmed</option>", time_page.data)
        self.assertIn(b">Not confirmed</option>", time_page.data)

        time_response = self.client.post(
            "/admin/appointments/new/time",
            data={
                "appointment_date": "2030-05-01",
                "appointment_hour": "10",
                "appointment_minute": "30",
                "appointment_period": "AM",
                "appointment_confirmation": "confirmed",
            },
        )
        self.assertEqual(
            time_response.headers["Location"], "/admin/appointments/doctor"
        )

        with app.app_context():
            appointment = Appointment.query.one()
            self.assertEqual(appointment.patient_id, patient_id)
            self.assertEqual(appointment.doctor_id, doctor_id)
            self.assertEqual(appointment.status, "confirmed")
            self.assertEqual(appointment.appointment_date.isoformat(), "2030-05-01")
            self.assertEqual(appointment.appointment_time.strftime("%H:%M"), "10:30")
            appointment_id = appointment.id
            notification = Notification.query.one()
            self.assertEqual(notification.patient_id, patient_id)
            self.assertEqual(notification.appointment_id, appointment_id)
            self.assertEqual(notification.event_type, "appointment_booked")
            self.assertIn("Status: Confirmed", notification.message)

        response = self.client.get("/admin/appointments/doctor")
        self.assertIn(b"Patient One", response.data)
        self.assertIn(b"Doctor One", response.data)
        self.assertIn(b"May 01, 2030", response.data)
        self.assertIn(b"Confirmed", response.data)
        self.assertIn(">✓</span>".encode("utf-8"), response.data)
        self.assertIn(b"Cancel", response.data)
        self.assertIn(
            f'action="/admin/appointments/{appointment_id}/cancel"'.encode(),
            response.data,
        )

        with app.app_context():
            db.session.add(
                Appointment(
                    patient_id=patient_id,
                    doctor_id=doctor_id,
                    appointment_date=date(2030, 5, 2),
                    appointment_time=time(10, 30),
                    status="not_confirmed",
                )
            )
            db.session.commit()

        response = self.client.get("/admin/appointments/doctor")
        self.assertIn(b"Not Confirmed", response.data)
        self.assertIn(b"Confirmed", response.data)
        self.assertIn(">✓</span>".encode("utf-8"), response.data)

        with self.client.session_transaction() as session:
            session.clear()
        unauthorized_cancel = self.client.post(
            f"/admin/appointments/{appointment_id}/cancel",
            data={"return_to": "doctor"},
        )
        self.assertEqual(unauthorized_cancel.headers["Location"], "/")
        with app.app_context():
            appointment = db.session.get(Appointment, appointment_id)
            self.assertEqual(appointment.status, "confirmed")

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"
        cancel_response = self.client.post(
            f"/admin/appointments/{appointment_id}/cancel",
            data={"return_to": "doctor"},
        )
        self.assertEqual(
            cancel_response.headers["Location"], "/admin/appointments/doctor"
        )
        with app.app_context():
            appointment = db.session.get(Appointment, appointment_id)
            self.assertEqual(appointment.status, "cancelled")

        cancelled_response = self.client.get("/admin/appointments/cancelled")
        self.assertIn(b"Patient One", cancelled_response.data)
        self.assertIn(b"Cancelled", cancelled_response.data)
        self.assertNotIn(
            f'action="/admin/appointments/{appointment_id}/cancel"'.encode(),
            cancelled_response.data,
        )

    def test_patients_only_see_their_appointments_and_receptionists_see_all(self):
        with app.app_context():
            patient_one = Patient(
                name="Patient One",
                email="patient1@example.com",
                age=30,
                password=generate_password_hash("password"),
                mobile_number="1111111111",
                gender="Female",
            )
            patient_two = Patient(
                name="Patient Two",
                email="patient2@example.com",
                age=31,
                password=generate_password_hash("password"),
                mobile_number="2222222222",
                gender="Male",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                age=40,
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
                is_available=True,
            )
            receptionist = Receptionist(
                name="Receptionist One",
                email="receptionist@example.com",
                age=35,
                password=generate_password_hash("password"),
                mobile_number="3333333333",
            )
            db.session.add_all((patient_one, patient_two, doctor, receptionist))
            db.session.commit()
            patient_one_id = patient_one.id
            receptionist_id = receptionist.id
            doctor_id = doctor.id
            db.session.add_all(
                (
                    Appointment(
                        patient_id=patient_one.id,
                        doctor_id=doctor.id,
                        appointment_date=date(2030, 5, 1),
                        appointment_time=time(10, 0),
                        status="confirmed",
                    ),
                    Appointment(
                        patient_id=patient_two.id,
                        doctor_id=doctor.id,
                        appointment_date=date(2030, 5, 2),
                        appointment_time=time(11, 0),
                        status="not_confirmed",
                    ),
                )
            )
            db.session.commit()

        with self.client.session_transaction() as session:
            session["user_id"] = patient_one_id
            session["user_name"] = "Patient One"
            session["role"] = "patient"

        patient_response = self.client.get("/patient/dashboard")
        self.assertEqual(patient_response.status_code, 200)
        self.assertIn(b'href="/patient/appointments"', patient_response.data)
        self.assertIn(b"My Appointment", patient_response.data)
        self.assertIn(b"Patient menu", patient_response.data)
        self.assertIn(b"Your Appointments", patient_response.data)
        self.assertIn(b"QUICK APPOINTMENT", patient_response.data)
        self.assertIn(b"Search Patient", patient_response.data)
        self.assertIn(b"Search by patient name or patient ID", patient_response.data)
        self.assertIn(b"Find a doctor and book", patient_response.data)
        self.assertIn(b"Completed", patient_response.data)
        self.assertIn(b"Prescriptions", patient_response.data)
        self.assertIn(b"Upcoming", patient_response.data)
        self.assertIn(b"Patient One", patient_response.data)
        self.assertIn(b"May 01, 2030", patient_response.data)
        self.assertNotIn(b"Patient Two", patient_response.data)
        self.assertNotIn(b"May 02, 2030", patient_response.data)

        quick_booking = self.client.post(
            "/patient/appointments/quick",
            data={
                "doctor_id": str(doctor_id),
                "appointment_date": "2030-05-03",
                "appointment_hour": "2",
                "appointment_minute": "30",
                "appointment_period": "PM",
            },
        )
        self.assertEqual(quick_booking.status_code, 302)
        self.assertEqual(quick_booking.headers["Location"], "/patient/appointments")

        appointments_response = self.client.get("/patient/appointments")
        self.assertEqual(appointments_response.status_code, 200)
        self.assertIn(b"<h1>My Appointment</h1>", appointments_response.data)
        self.assertIn(b"Upcoming", appointments_response.data)
        self.assertIn(b"Pending", appointments_response.data)
        self.assertIn(b"Confirmed", appointments_response.data)
        self.assertIn(b"Patient One", appointments_response.data)
        self.assertIn(b"May 01, 2030", appointments_response.data)

        pending_appointments = self.client.get("/patient/appointments?view=pending")
        self.assertEqual(pending_appointments.status_code, 200)
        self.assertIn(b"May 03, 2030", pending_appointments.data)
        self.assertNotIn(b"May 01, 2030", pending_appointments.data)

        confirmed_appointments = self.client.get("/patient/appointments?view=confirmed")
        self.assertEqual(confirmed_appointments.status_code, 200)
        self.assertIn(b"May 01, 2030", confirmed_appointments.data)
        self.assertNotIn(b"May 03, 2030", confirmed_appointments.data)
        self.assertNotIn(b"Patient Two", appointments_response.data)

        with self.client.session_transaction() as session:
            session["user_id"] = receptionist_id
            session["user_name"] = "Receptionist One"
            session["role"] = "receptionist"

        receptionist_response = self.client.get("/receptionist/dashboard")
        self.assertEqual(receptionist_response.status_code, 200)
        self.assertIn(b"Receptionist menu", receptionist_response.data)
        self.assertIn(b'href="/receptionist/dashboard"', receptionist_response.data)
        self.assertIn(b'href="/receptionist/profile"', receptionist_response.data)
        self.assertIn(b"View My Profile", receptionist_response.data)
        self.assertIn(b'href="/logout"', receptionist_response.data)
        self.assertIn(b"Appointment Records", receptionist_response.data)
        self.assertNotIn(b"RECEPTIONIST DETAILS", receptionist_response.data)
        self.assertIn(b"Patient One", receptionist_response.data)
        self.assertIn(b"Patient Two", receptionist_response.data)
        self.assertIn(b"May 01, 2030", receptionist_response.data)
        self.assertIn(b"May 02, 2030", receptionist_response.data)
        self.assertIn(b'href="/receptionist/patients/register"', receptionist_response.data)

        profile_response = self.client.get("/receptionist/profile")
        self.assertEqual(profile_response.status_code, 200)
        self.assertIn(b"<h1>My Profile</h1>", profile_response.data)
        self.assertIn(b"RECEPTIONIST DETAILS", profile_response.data)
        self.assertIn(b"receptionist@example.com", profile_response.data)
        self.assertIn(b"3333333333", profile_response.data)

    def test_receptionist_can_register_a_patient_from_menu(self):
        with app.app_context():
            receptionist = Receptionist(
                name="Receptionist One",
                email="receptionist@example.com",
                age=35,
                password=generate_password_hash("password123"),
                mobile_number="3333333333",
            )
            db.session.add(receptionist)
            db.session.commit()
            receptionist_id = receptionist.id

        with self.client.session_transaction() as session:
            session["user_id"] = receptionist_id
            session["user_name"] = "Receptionist One"
            session["role"] = "receptionist"

        response = self.client.get("/receptionist/patients/register")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Patient Registration", response.data)
        self.assertIn(b"Register new Patient", response.data)
        self.assertIn(b'href="/receptionist/patients/register"', response.data)
        self.assertIn(b'name="name"', response.data)
        self.assertIn(b'name="password"', response.data)

        response = self.client.post(
            "/receptionist/patients/register",
            data={
                "name": "New Patient",
                "email": "new.patient@example.com",
                "age": "28",
                "password": "password123",
                "mobile_number": "9876543210",
                "gender": "Female",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/receptionist/patients/register"
        )
        with app.app_context():
            patient = Patient.query.filter_by(
                email="new.patient@example.com"
            ).one()
            self.assertEqual(patient.patient_id, "PAT-1001")
            self.assertEqual(patient.mobile_number, "9876543210")

        with self.client.session_transaction() as session:
            session["role"] = "patient"
        response = self.client.get("/receptionist/patients/register")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/patient/dashboard")

    def test_receptionist_can_search_and_view_patients(self):
        with app.app_context():
            receptionist = Receptionist(
                name="Receptionist One",
                email="receptionist@example.com",
                age=35,
                password=generate_password_hash("password123"),
                mobile_number="3333333333",
            )
            patient = Patient(
                name="Alice Patient",
                email="alice@example.com",
                age=29,
                password=generate_password_hash("password123"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            other_patient = Patient(
                name="Bob Patient",
                email="bob@example.com",
                age=31,
                password=generate_password_hash("password123"),
                patient_id="PAT-1002",
                mobile_number="9876543211",
                gender="Male",
            )
            db.session.add_all((receptionist, patient, other_patient))
            db.session.commit()
            receptionist_id = receptionist.id
            patient_id = patient.id

        with self.client.session_transaction() as session:
            session["user_id"] = receptionist_id
            session["user_name"] = "Receptionist One"
            session["role"] = "receptionist"

        response = self.client.get("/receptionist/dashboard")
        self.assertIn(b"Patient Management", response.data)
        self.assertIn(b'href="/receptionist/patients"', response.data)

        response = self.client.get("/receptionist/patients?q=alice")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Search Patient", response.data)
        self.assertIn(b"Alice Patient", response.data)
        self.assertIn(
            f'href="/receptionist/patients/{patient_id}"'.encode(),
            response.data,
        )
        self.assertNotIn(b"Bob Patient", response.data)

        response = self.client.get(f"/receptionist/patients/{patient_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"VIEW PATIENT", response.data)
        self.assertIn(b"alice@example.com", response.data)
        self.assertIn(b"9876543210", response.data)
        self.assertNotIn(b"Delete Patient", response.data)
        self.assertNotIn(b"Edit Patient", response.data)

        with self.client.session_transaction() as session:
            session["role"] = "patient"
        response = self.client.get("/receptionist/patients")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/patient/dashboard")

    def test_receptionist_can_book_an_appointment_for_a_patient(self):
        with app.app_context():
            receptionist = Receptionist(
                name="Receptionist One",
                email="receptionist@example.com",
                age=35,
                password=generate_password_hash("password123"),
                mobile_number="3333333333",
            )
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=29,
                password=generate_password_hash("password123"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                age=40,
                password=generate_password_hash("password123"),
                doctor_id="DOC-1001",
                is_available=True,
                availability_month_from="2030-06",
                availability_month_to="2030-06",
                availability_time_from=time(9, 0),
                availability_time_to=time(17, 0),
            )
            db.session.add_all((receptionist, patient, doctor))
            db.session.commit()
            receptionist_id = receptionist.id
            patient_id = patient.id
            doctor_id = doctor.id

        with self.client.session_transaction() as session:
            session["user_id"] = receptionist_id
            session["user_name"] = "Receptionist One"
            session["role"] = "receptionist"

        response = self.client.get("/receptionist/appointments/book")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Appointment Booking", response.data)
        self.assertIn(b"BOOK FOR A PATIENT", response.data)
        self.assertIn(b'href="/receptionist/appointments/book"', response.data)
        self.assertIn(b"Patient One", response.data)
        self.assertIn(b"Doctor One", response.data)

        response = self.client.get("/receptionist/appointments/walk-in")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Walk-in Appointment", response.data)
        self.assertIn(b"DIRECT HOSPITAL BOOKING", response.data)
        self.assertIn(b'href="/receptionist/appointments/walk-in"', response.data)
        self.assertIn(b"Book Walk-in Appointment", response.data)

        response = self.client.post(
            "/receptionist/appointments/book",
            data={
                "patient_id": str(patient_id),
                "doctor_id": str(doctor_id),
                "appointment_date": "2030-06-05",
                "appointment_time": "10:00",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/receptionist/appointments/book"
        )
        with app.app_context():
            appointment = Appointment.query.one()
            self.assertEqual(appointment.patient_id, patient_id)
            self.assertEqual(appointment.doctor_id, doctor_id)
            self.assertEqual(appointment.status, "scheduled")
            notification = Notification.query.filter_by(
                appointment_id=appointment.id,
                event_type="appointment_booked",
            ).one()
            self.assertIn("Status: Scheduled.", notification.message)

        response = self.client.post(
            "/receptionist/appointments/book",
            data={
                "patient_id": str(patient_id),
                "doctor_id": str(doctor_id),
                "appointment_date": "2030-06-05",
                "appointment_time": "10:00",
            },
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            self.assertEqual(Appointment.query.count(), 1)

        response = self.client.post(
            "/receptionist/appointments/walk-in",
            data={
                "patient_id": str(patient_id),
                "doctor_id": str(doctor_id),
                "appointment_date": "2030-06-05",
                "appointment_time": "10:30",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/receptionist/appointments/walk-in"
        )
        with app.app_context():
            self.assertEqual(Appointment.query.count(), 2)
            walk_in_appointment = Appointment.query.filter_by(
                appointment_time=time(10, 30)
            ).one()
            notification = Notification.query.filter_by(
                appointment_id=walk_in_appointment.id,
                event_type="appointment_booked",
            ).one()
            self.assertIn("A walk-in appointment", notification.message)

        with self.client.session_transaction() as session:
            session["role"] = "patient"
        response = self.client.get("/receptionist/appointments/book")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/patient/dashboard")
        response = self.client.get("/receptionist/appointments/walk-in")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/patient/dashboard")

    def test_receptionist_can_check_doctor_availability_for_a_slot(self):
        with app.app_context():
            receptionist = Receptionist(
                name="Receptionist One",
                email="receptionist@example.com",
                age=35,
                password=generate_password_hash("password123"),
                mobile_number="3333333333",
            )
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=29,
                password=generate_password_hash("password123"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            available_doctor = Doctor(
                name="Available Doctor",
                email="available.doctor@example.com",
                age=40,
                password=generate_password_hash("password123"),
                doctor_id="DOC-1001",
                is_available=True,
                availability_month_from="2030-06",
                availability_month_to="2030-06",
                availability_time_from=time(9, 0),
                availability_time_to=time(17, 0),
            )
            booked_doctor = Doctor(
                name="Booked Doctor",
                email="booked.doctor@example.com",
                age=41,
                password=generate_password_hash("password123"),
                doctor_id="DOC-1002",
                is_available=True,
            )
            unavailable_doctor = Doctor(
                name="Unavailable Doctor",
                email="unavailable.doctor@example.com",
                age=42,
                password=generate_password_hash("password123"),
                doctor_id="DOC-1003",
                is_available=False,
            )
            db.session.add_all(
                (
                    receptionist,
                    patient,
                    available_doctor,
                    booked_doctor,
                    unavailable_doctor,
                )
            )
            db.session.commit()
            receptionist_id = receptionist.id
            db.session.add(
                Appointment(
                    patient_id=patient.id,
                    doctor_id=booked_doctor.id,
                    appointment_date=date(2030, 6, 5),
                    appointment_time=time(10, 0),
                    status="scheduled",
                )
            )
            db.session.commit()

        with self.client.session_transaction() as session:
            session["user_id"] = receptionist_id
            session["user_name"] = "Receptionist One"
            session["role"] = "receptionist"

        response = self.client.get(
            "/receptionist/doctors/availability"
            "?appointment_date=2030-06-05&appointment_time=10%3A00"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Doctor Availability", response.data)
        self.assertIn(b'href="/receptionist/doctors/availability"', response.data)
        self.assertIn(b"Available for the selected date and time.", response.data)
        self.assertIn(b"This appointment slot is already booked.", response.data)
        self.assertIn(b"Doctor is marked unavailable.", response.data)

        with self.client.session_transaction() as session:
            session["role"] = "patient"
        response = self.client.get("/receptionist/doctors/availability")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/patient/dashboard")

    def test_receptionist_appointment_management_shows_todays_bookings(self):
        today = date.today()
        with app.app_context():
            receptionist = Receptionist(
                name="Receptionist One",
                email="receptionist@example.com",
                age=35,
                password=generate_password_hash("password123"),
                mobile_number="3333333333",
            )
            today_patient = Patient(
                name="Today Patient",
                email="today.patient@example.com",
                age=29,
                password=generate_password_hash("password123"),
                patient_id="PAT-1001",
                mobile_number="9876543210",
                gender="Female",
            )
            future_patient = Patient(
                name="Future Patient",
                email="future.patient@example.com",
                age=30,
                password=generate_password_hash("password123"),
                patient_id="PAT-1002",
                mobile_number="9876543211",
                gender="Male",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                age=40,
                password=generate_password_hash("password123"),
                doctor_id="DOC-1001",
                is_available=True,
            )
            db.session.add_all(
                (receptionist, today_patient, future_patient, doctor)
            )
            db.session.commit()
            receptionist_id = receptionist.id
            db.session.add_all(
                (
                    Appointment(
                        patient_id=today_patient.id,
                        doctor_id=doctor.id,
                        appointment_date=today,
                        appointment_time=time(10, 0),
                        status="scheduled",
                    ),
                    Appointment(
                        patient_id=future_patient.id,
                        doctor_id=doctor.id,
                        appointment_date=today + timedelta(days=1),
                        appointment_time=time(11, 0),
                        status="scheduled",
                    ),
                )
            )
            db.session.commit()

        with self.client.session_transaction() as session:
            session["user_id"] = receptionist_id
            session["user_name"] = "Receptionist One"
            session["role"] = "receptionist"

        response = self.client.get("/receptionist/appointments")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Appointment Management", response.data)
        self.assertIn(b"Today&#39;s Bookings", response.data)
        self.assertIn(b'href="/receptionist/appointments"', response.data)
        self.assertIn(b"Today Patient", response.data)
        self.assertNotIn(b"Future Patient", response.data)

        with self.client.session_transaction() as session:
            session["role"] = "patient"
        response = self.client.get("/receptionist/appointments")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/patient/dashboard")

    def test_patient_notifications_show_booking_and_status_updates_only_to_owner(self):
        with app.app_context():
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                password=generate_password_hash("password"),
                mobile_number="1111111111",
                gender="Female",
            )
            other_patient = Patient(
                name="Patient Two",
                email="patient2@example.com",
                password=generate_password_hash("password"),
                mobile_number="2222222222",
                gender="Male",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
                is_available=True,
            )
            db.session.add_all((patient, other_patient, doctor))
            db.session.commit()
            patient_id = patient.id
            other_patient_id = other_patient.id
            doctor_id = doctor.id

        with self.client.session_transaction() as session:
            session["user_id"] = patient_id
            session["user_name"] = "Patient One"
            session["role"] = "patient"

        booking_response = self.client.post(
            "/patient/appointments/quick",
            data={
                "doctor_id": str(doctor_id),
                "appointment_date": "2030-05-03",
                "appointment_hour": "2",
                "appointment_minute": "30",
                "appointment_period": "PM",
            },
        )
        self.assertEqual(booking_response.status_code, 302)
        with app.app_context():
            appointment = Appointment.query.one()
            appointment_id = appointment.id
            self.assertEqual(appointment.status, "scheduled")
            booking_notification = Notification.query.one()
            self.assertEqual(booking_notification.event_type, "appointment_booked")
            self.assertIn("Status: Scheduled", booking_notification.message)

        notifications_page = self.client.get("/patient/notifications")
        self.assertEqual(notifications_page.status_code, 200)
        self.assertIn(b"Notifications", notifications_page.data)
        self.assertIn(b"Appointment booked", notifications_page.data)
        self.assertIn(b"Doctor One", notifications_page.data)

        cancellation_response = self.client.post(
            f"/patient/appointments/{appointment_id}/cancel"
        )
        self.assertEqual(cancellation_response.status_code, 302)
        with app.app_context():
            self.assertEqual(Notification.query.count(), 2)

        notifications_page = self.client.get("/patient/notifications")
        self.assertIn(b"Appointment status updated", notifications_page.data)
        self.assertIn(b"was cancelled", notifications_page.data)

        with self.client.session_transaction() as session:
            session["user_id"] = other_patient_id
            session["user_name"] = "Patient Two"
            session["role"] = "patient"
        other_patient_page = self.client.get("/patient/notifications")
        self.assertEqual(other_patient_page.status_code, 200)
        self.assertIn(b"No notifications yet", other_patient_page.data)
        self.assertNotIn(b"Doctor One", other_patient_page.data)

    def test_doctor_appointment_management_shows_all_appointments(self):
        with app.app_context():
            doctor = Doctor(
                name="Doctor One",
                email="doctor1@example.com",
                age=40,
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
                is_available=True,
            )
            other_doctor = Doctor(
                name="Doctor Two",
                email="doctor2@example.com",
                age=41,
                password=generate_password_hash("password"),
                doctor_id="DOC-2",
                is_available=True,
            )
            patient_one = Patient(
                name="Patient One",
                email="patient1@example.com",
                age=30,
                password=generate_password_hash("password"),
                mobile_number="1111111111",
                gender="Female",
            )
            patient_two = Patient(
                name="Patient Two",
                email="patient2@example.com",
                age=31,
                password=generate_password_hash("password"),
                mobile_number="2222222222",
                gender="Male",
            )
            db.session.add_all((doctor, other_doctor, patient_one, patient_two))
            db.session.commit()
            doctor_id = doctor.id
            db.session.add_all(
                (
                    Appointment(
                        patient_id=patient_one.id,
                        doctor_id=doctor.id,
                        appointment_date=date(2030, 5, 1),
                        appointment_time=time(10, 0),
                        status="confirmed",
                    ),
                    Appointment(
                        patient_id=patient_two.id,
                        doctor_id=other_doctor.id,
                        appointment_date=date(2030, 5, 2),
                        appointment_time=time(11, 0),
                        status="scheduled",
                    ),
                )
            )
            db.session.commit()

        with self.client.session_transaction() as session:
            session["user_id"] = doctor_id
            session["user_name"] = "Doctor One"
            session["role"] = "doctor"

        dashboard_response = self.client.get("/doctor/dashboard")
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertIn(b'href="/doctor/appointments"', dashboard_response.data)
        self.assertIn(b'href="/doctor/profile"', dashboard_response.data)
        self.assertIn(b"My Profile", dashboard_response.data)
        self.assertIn(b'href="/logout"', dashboard_response.data)
        sidebar_start = dashboard_response.data.index(b'<aside class="dashboard-sidebar')
        sidebar_end = dashboard_response.data.index(b"</aside>", sidebar_start)
        sidebar_menu = dashboard_response.data[sidebar_start:sidebar_end]
        self.assertLess(
            sidebar_menu.index(b"Change Password"),
            sidebar_menu.index(b"Logout"),
        )
        last_sidebar_link = sidebar_menu.rstrip().rsplit(b'<a class="sidebar-link', 1)[1]
        self.assertIn(b'href="/logout"', last_sidebar_link)
        self.assertIn(b"Appointment Management", dashboard_response.data)
        self.assertIn(b"Patient One", dashboard_response.data)
        self.assertIn(b"Patient Two", dashboard_response.data)
        self.assertIn(b"All Appointments", dashboard_response.data)

        appointments_response = self.client.get("/doctor/appointments")
        self.assertEqual(appointments_response.status_code, 200)
        self.assertIn(b"<h1>Appointment Management</h1>", appointments_response.data)
        self.assertIn(b"Patient One", appointments_response.data)
        self.assertIn(b"May 01, 2030", appointments_response.data)
        self.assertIn(b"Patient Two", appointments_response.data)
        self.assertIn(b"May 02, 2030", appointments_response.data)

        profile_response = self.client.get("/doctor/profile")
        self.assertEqual(profile_response.status_code, 200)
        self.assertIn(b"<h1>My Profile</h1>", profile_response.data)
        self.assertIn(b"Doctor One", profile_response.data)
        self.assertIn(b"DOC-1", profile_response.data)

        patients_response = self.client.get("/doctor/patient-details")
        self.assertEqual(patients_response.status_code, 200)
        self.assertIn(b"<h1>Patient Details</h1>", patients_response.data)
        self.assertIn(b"Patient One", patients_response.data)
        self.assertIn(b"Patient Two", patients_response.data)

        history_response = self.client.get("/doctor/appointment-history")
        self.assertEqual(history_response.status_code, 200)
        self.assertIn(b"<h1>Appointment History</h1>", history_response.data)
        self.assertIn(b"No appointment history", history_response.data)

        schedule_response = self.client.get("/doctor/schedule")
        self.assertEqual(schedule_response.status_code, 200)
        self.assertIn(b"My Schedule", schedule_response.data)
        self.assertIn(b"Leave Dates", schedule_response.data)

        save_response = self.client.post(
            "/doctor/schedule",
            data={"leave_dates": "2030-05-03, 2030-05-04"},
        )
        self.assertEqual(save_response.status_code, 302)
        schedule_response = self.client.get("/doctor/schedule")
        self.assertIn(b"May 03, 2030", schedule_response.data)
        self.assertIn(b"May 04, 2030", schedule_response.data)

    def test_doctor_can_accept_or_reject_appointment_requests(self):
        with app.app_context():
            doctor = Doctor(
                name="Request Doctor",
                email="request-doctor@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-REQUEST",
                is_available=True,
            )
            patient = Patient(
                name="Request Patient",
                email="request-patient@example.com",
                password=generate_password_hash("password"),
                patient_id="PAT-REQUEST",
                mobile_number="3333333333",
                gender="Female",
            )
            db.session.add_all((doctor, patient))
            db.session.commit()
            appointment = Appointment(
                patient_id=patient.id,
                doctor_id=doctor.id,
                appointment_date=date(2030, 6, 10),
                appointment_time=time(14, 30),
                status="scheduled",
            )
            reject_appointment = Appointment(
                patient_id=patient.id,
                doctor_id=doctor.id,
                appointment_date=date(2030, 6, 11),
                appointment_time=time(15, 30),
                status="not_confirmed",
            )
            db.session.add_all((appointment, reject_appointment))
            db.session.commit()
            doctor_id = doctor.id
            appointment_id = appointment.id
            reject_appointment_id = reject_appointment.id

        with self.client.session_transaction() as session:
            session["user_id"] = doctor_id
            session["user_name"] = "Request Doctor"
            session["role"] = "doctor"

        page_response = self.client.get("/doctor/appointment-requests")
        self.assertEqual(page_response.status_code, 200)
        self.assertIn(b"Appointment Requests", page_response.data)
        self.assertIn(b"Request Patient", page_response.data)
        self.assertIn(b"Accept", page_response.data)
        self.assertIn(b"Reject", page_response.data)

        accept_response = self.client.post(
            f"/doctor/appointment-requests/{appointment_id}/accept"
        )
        self.assertEqual(accept_response.status_code, 302)
        with app.app_context():
            self.assertEqual(db.session.get(Appointment, appointment_id).status, "confirmed")

        my_appointments_response = self.client.get("/doctor/my-appointments")
        self.assertEqual(my_appointments_response.status_code, 200)
        self.assertIn(b"My Appointment", my_appointments_response.data)
        self.assertIn(b"Request Patient", my_appointments_response.data)
        self.assertIn(b"Confirmed", my_appointments_response.data)

        reject_response = self.client.post(
            f"/doctor/appointment-requests/{reject_appointment_id}/reject"
        )
        self.assertEqual(reject_response.status_code, 302)
        with app.app_context():
            self.assertEqual(
                db.session.get(Appointment, reject_appointment_id).status,
                "cancelled",
            )

        notifications_response = self.client.get("/doctor/notifications")
        self.assertEqual(notifications_response.status_code, 200)
        self.assertIn(b"Notifications", notifications_response.data)
        self.assertIn(b"Appointment accepted", notifications_response.data)
        self.assertIn(b"Appointment rejected", notifications_response.data)

    def test_doctor_can_create_consultation_record(self):
        with app.app_context():
            doctor = Doctor(
                name="Consult Doctor",
                email="consult-doctor@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-CONSULT",
                is_available=True,
            )
            patient = Patient(
                name="Consult Patient",
                email="consult-patient@example.com",
                password=generate_password_hash("password"),
                patient_id="PAT-CONSULT",
                mobile_number="4444444444",
                gender="Female",
            )
            db.session.add_all((doctor, patient))
            db.session.commit()
            appointment = Appointment(
                patient_id=patient.id,
                doctor_id=doctor.id,
                appointment_date=date(2030, 7, 10),
                appointment_time=time(11, 0),
                status="confirmed",
            )
            db.session.add(appointment)
            db.session.commit()
            doctor_id = doctor.id
            patient_id = patient.id
            appointment_id = appointment.id

        with self.client.session_transaction() as session:
            session["user_id"] = doctor_id
            session["user_name"] = "Consult Doctor"
            session["role"] = "doctor"

        page_response = self.client.get("/doctor/consultations")
        self.assertEqual(page_response.status_code, 200)
        self.assertIn(b"<h1>Consultation</h1>", page_response.data)
        self.assertIn(b"Save Consultation", page_response.data)

        create_response = self.client.post(
            "/doctor/consultations",
            data={
                "patient_id": str(patient_id),
                "appointment_id": str(appointment_id),
                "symptoms": "Fever and cough",
                "diagnosis": "Seasonal flu",
                "treatment_notes": "Rest and fluids",
                "follow_up_date": "2030-07-17",
            },
        )
        self.assertEqual(create_response.status_code, 302)
        page_response = self.client.get("/doctor/consultations")
        self.assertIn(b"Seasonal flu", page_response.data)
        self.assertIn(b"July 17, 2030", page_response.data)

    def test_doctor_can_create_and_patient_can_view_download_own_prescription(self):
        with app.app_context():
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
            )
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                password=generate_password_hash("password"),
                mobile_number="1111111111",
                gender="Female",
            )
            other_patient = Patient(
                name="Patient Two",
                email="patient2@example.com",
                password=generate_password_hash("password"),
                mobile_number="2222222222",
                gender="Male",
            )
            db.session.add_all((doctor, patient, other_patient))
            db.session.commit()
            doctor_id = doctor.id
            patient_id = patient.id
            other_patient_id = other_patient.id
            db.session.add(
                Appointment(
                    patient_id=patient_id,
                    doctor_id=doctor_id,
                    appointment_date=date(2030, 5, 1),
                    appointment_time=time(10, 0),
                    status="completed",
                )
            )
            db.session.commit()

        with self.client.session_transaction() as session:
            session["user_id"] = doctor_id
            session["user_name"] = "Doctor One"
            session["role"] = "doctor"

        doctor_page = self.client.get("/doctor/prescriptions")
        self.assertEqual(doctor_page.status_code, 200)
        self.assertIn(b"Patient One", doctor_page.data)
        self.assertNotIn(b"Patient Two", doctor_page.data)
        self.assertIn(b"Create prescription", doctor_page.data)

        prescription_data = {
            "patient_id": str(patient_id),
            "medication": "Example medicine",
            "dosage": "1 tablet",
            "frequency": "Twice daily",
            "duration": "7 days",
            "instructions": "Take with food.",
        }
        unauthorized_create = self.client.post(
            "/doctor/prescriptions",
            data={**prescription_data, "patient_id": str(other_patient_id)},
        )
        self.assertEqual(unauthorized_create.status_code, 302)
        with app.app_context():
            self.assertEqual(Prescription.query.count(), 0)

        create_response = self.client.post(
            "/doctor/prescriptions",
            data=prescription_data,
        )
        self.assertEqual(create_response.status_code, 302)
        self.assertEqual(create_response.headers["Location"], "/doctor/prescriptions")
        with app.app_context():
            prescription = Prescription.query.one()
            prescription_id = prescription.id
            self.assertEqual(prescription.patient_id, patient_id)
            self.assertEqual(prescription.doctor_id, doctor_id)

        with self.client.session_transaction() as session:
            session["user_id"] = patient_id
            session["user_name"] = "Patient One"
            session["role"] = "patient"

        patient_page = self.client.get("/patient/prescriptions")
        self.assertEqual(patient_page.status_code, 200)
        self.assertIn(b"My Prescriptions", patient_page.data)
        self.assertIn(b"Example medicine", patient_page.data)
        self.assertIn(b"Download PDF", patient_page.data)

        detail_page = self.client.get(f"/patient/prescriptions/{prescription_id}")
        self.assertEqual(detail_page.status_code, 200)
        self.assertIn(b"Take with food.", detail_page.data)

        download = self.client.get(
            f"/patient/prescriptions/{prescription_id}/download"
        )
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.mimetype, "application/pdf")
        self.assertTrue(download.data.startswith(b"%PDF"))
        self.assertIn("attachment;", download.headers["Content-Disposition"])

        with self.client.session_transaction() as session:
            session["user_id"] = other_patient_id
            session["user_name"] = "Patient Two"
            session["role"] = "patient"
        unauthorized_detail = self.client.get(
            f"/patient/prescriptions/{prescription_id}"
        )
        self.assertEqual(unauthorized_detail.status_code, 302)
        self.assertEqual(
            unauthorized_detail.headers["Location"], "/patient/prescriptions"
        )

    def test_appointment_cannot_be_scheduled_outside_doctor_availability(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            patient = Patient(
                name="Patient One",
                email="patient@example.com",
                age=30,
                password=generate_password_hash("password"),
                mobile_number="1234567890",
                gender="Female",
            )
            doctor = Doctor(
                name="Doctor One",
                email="doctor@example.com",
                age=40,
                password=generate_password_hash("password"),
                doctor_id="DOC-1",
                is_available=True,
                availability_month_from="2030-01",
                availability_month_to="2030-12",
                availability_time_from=time(9, 0),
                availability_time_to=time(17, 0),
            )
            db.session.add_all((admin, patient, doctor))
            db.session.commit()
            admin_id = admin.id
            patient_id = patient.id
            doctor_id = doctor.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        self.client.post(
            "/admin/appointments/new/patient",
            data={"patient_id": str(patient_id)},
        )
        self.client.post(
            "/admin/appointments/new/doctor",
            data={"doctor_id": str(doctor_id)},
        )
        response = self.client.post(
            "/admin/appointments/new/time",
            data={"appointment_date": "2031-01-01", "appointment_time": "18:00"},
        )

        self.assertEqual(
            response.headers["Location"], "/admin/appointments/new/time"
        )
        with app.app_context():
            self.assertEqual(Appointment.query.count(), 0)

    def test_patient_registration_requires_valid_mobile_and_gender(self):
        invalid_mobile = self.client.post(
            "/patient",
            data={
                "name": "Patient Test",
                "email": "patient.test@example.com",
                "age": "30",
                "password": "password123",
                "mobile_number": "123",
                "gender": "Male",
            },
        )
        self.assertEqual(invalid_mobile.status_code, 302)

        invalid_mobile_prefix = self.client.post(
            "/patient",
            data={
                "name": "Patient Test",
                "email": "patient.prefix@example.com",
                "age": "30",
                "password": "password123",
                "mobile_number": "5123456789",
                "gender": "Male",
            },
        )
        self.assertEqual(invalid_mobile_prefix.status_code, 302)

        mobile_with_four_zeros = self.client.post(
            "/patient",
            data={
                "name": "Patient Test",
                "email": "patient.zeros@example.com",
                "age": "30",
                "password": "password123",
                "mobile_number": "9000001234",
                "gender": "Male",
            },
        )
        self.assertEqual(mobile_with_four_zeros.status_code, 302)

        invalid_gender = self.client.post(
            "/patient",
            data={
                "name": "Patient Test",
                "email": "patient.test2@example.com",
                "age": "30",
                "password": "password123",
                "mobile_number": "9876543210",
                "gender": "Other",
            },
        )
        self.assertEqual(invalid_gender.status_code, 302)

    def test_patient_registration_assigns_unique_patient_id(self):
        registration = {
            "age": "30",
            "password": "password123",
            "mobile_number": "9876543211",
            "gender": "Male",
        }

        for index in range(2):
            response = self.client.post(
                "/patient",
                data={
                    **registration,
                    "name": ("Alice Example", "Brian Example")[index],
                    "email": f"patient.test{index + 1}@example.test",
                    "mobile_number": f"987654321{index + 1}",
                },
            )
            self.assertEqual(response.status_code, 302)

        with app.app_context():
            patients = Patient.query.order_by(Patient.id).all()
            patient_ids = [patient.patient_id for patient in patients]
            self.assertEqual(len(patient_ids), 2)
            self.assertEqual(patient_ids, ["PAT-1001", "PAT-1002"])

    def test_patient_registration_rejects_duplicate_mobile_number(self):
        patient_data = {
            "age": "30",
            "password": "password123",
            "mobile_number": "9876543210",
            "gender": "Male",
        }
        self.client.post(
            "/patient",
            data={
                **patient_data,
                "name": "First Patient",
                "email": "first.patient@example.test",
            },
        )
        self.client.post(
            "/patient",
            data={
                **patient_data,
                "name": "Second Patient",
                "email": "second.patient@example.test",
            },
        )

        with app.app_context():
            self.assertEqual(Patient.query.count(), 1)

    def test_receptionist_registration_requires_ten_digit_mobile(self):
        response = self.client.post(
            "/receptionist",
            data={
                "name": "Reception Test",
                "email": "reception.test@example.com",
                "age": "30",
                "password": "password123",
                "mobile_number": "123456789",
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_admin_can_manage_receptionists_and_control_access(self):
        with app.app_context():
            admin = Admin(
                name="Admin",
                email="admin@example.com",
                age=30,
                password=generate_password_hash("password"),
                admin_id="ADMIN-1",
                language="English",
            )
            db.session.add(admin)
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id
            session["user_name"] = "Admin"
            session["role"] = "admin"

        response = self.client.get("/admin/receptionists")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Receptionist Registration", response.data)
        self.assertIn(b'name="receptionist_id"', response.data)
        self.assertIn(b'name="access_status"', response.data)

        response = self.client.post(
            "/admin/receptionists/add",
            data={
                "name": "Reception One",
                "email": "reception.one@example.com",
                "age": "30",
                "password": "password123",
                "receptionist_id": "REC-1001",
                "mobile_number": "9876543210",
                "access_status": "active",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            receptionist = Receptionist.query.filter_by(
                receptionist_id="REC-1001"
            ).one()
            receptionist_id = receptionist.id
            self.assertTrue(receptionist.is_active)

        response = self.client.get("/admin/receptionists/search?q=REC-1001")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Reception One", response.data)

        response = self.client.post(
            f"/admin/receptionists/{receptionist_id}/edit",
            data={
                "name": "Reception Updated",
                "email": "reception.updated@example.com",
                "age": "31",
                "receptionist_id": "REC-1002",
                "mobile_number": "9876543211",
                "access_status": "inactive",
            },
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            receptionist = db.session.get(Receptionist, receptionist_id)
            self.assertEqual(receptionist.receptionist_id, "REC-1002")
            self.assertFalse(receptionist.is_active)

        self.client.get("/logout")
        response = self.client.post(
            "/receptionist/login",
            data={"email": "REC-1002", "password": "password123"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/receptionist/login")

        self.client.post(
            "/admin/login",
            data={"email": "admin@example.com", "password": "password"},
        )
        response = self.client.post(
            f"/admin/receptionists/{receptionist_id}/delete"
        )
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            self.assertIsNone(db.session.get(Receptionist, receptionist_id))

    def test_first_admin_setup_is_available_until_an_admin_exists(self):
        response = self.client.get("/admin/setup")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Set Up First Admin", response.data)
        self.assertIn(b'role="dialog"', response.data)
        self.assertIn(b'name="admin_id"', response.data)
        self.assertIn(b'name="language"', response.data)
        self.assertIn(b'href="/login"', response.data)
        self.assertIn(b'href="/doctor/login"', response.data)
        self.assertIn(b'href="/receptionist/login"', response.data)

        with app.app_context():
            db.session.add(
                Admin(
                    name="Admin",
                    email="admin@example.com",
                    age=30,
                    password=generate_password_hash("password"),
                    admin_id="ADMIN-1",
                    language="English",
                )
            )
            db.session.commit()

        response = self.client.get("/admin/setup")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/admin/login")


if __name__ == "__main__":
    unittest.main()
