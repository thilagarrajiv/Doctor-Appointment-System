from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Details(db.Model):
    __tablename__ = 'details'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    age = db.Column(db.Integer, nullable=True)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)

    __mapper_args__ = {
        "polymorphic_on": role,
        "polymorphic_identity": "details",
    }

    def __repr__(self):
        return f"<Details {self.name}>"


class Admin(Details):
    __tablename__ = "admins"

    id = db.Column(db.Integer, db.ForeignKey("details.id"), primary_key=True)
    admin_id = db.Column(db.String(50), unique=True, nullable=False)
    language = db.Column(db.String(50), nullable=True)

    __mapper_args__ = {"polymorphic_identity": "admin"}

    def __repr__(self):
        return f"<Admin {self.name}>"


class Doctor(Details):
    __tablename__ = "doctors"

    id = db.Column(db.Integer, db.ForeignKey("details.id"), primary_key=True)
    doctor_id = db.Column(db.String(50), unique=True, nullable=False)
    category = db.Column(db.String(100), nullable=True)
    specialization_id = db.Column(db.Integer, db.ForeignKey("specializations.id"), nullable=False)
    is_available = db.Column(db.Boolean, nullable=False, default=False)
    availability_month_from = db.Column(db.String(7), nullable=True)
    availability_month_to = db.Column(db.String(7), nullable=True)
    availability_time_from = db.Column(db.Time, nullable=True)
    availability_time_to = db.Column(db.Time, nullable=True)
    working_days = db.Column(db.String(100), nullable=True)
    leave_dates = db.Column(db.String(2000), nullable=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=True)

    __mapper_args__ = {"polymorphic_identity": "doctor"}
    department = db.relationship("Department", back_populates="doctors")
    specialization = db.relationship("Specialization", back_populates="doctors")

    def __repr__(self):
        return f"<Doctor {self.name}>"


class Specialization(db.Model):
    __tablename__ = "specializations"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    department = db.relationship("Department", back_populates="specializations")
    doctors = db.relationship("Doctor", back_populates="specialization", lazy=True)

    def __repr__(self):
        return f"<Specialization {self.name}>"


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(500), nullable=False, default="")
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    doctors = db.relationship("Doctor", back_populates="department")
    specializations = db.relationship(
        "Specialization", back_populates="department", lazy=True
    )

    @property
    def active_member_count(self):
        return sum(1 for doctor in self.doctors if doctor.is_available)

    def __repr__(self):
        return f"<Department {self.name}>"


class HospitalSettings(db.Model):
    __tablename__ = "hospital_settings"

    id = db.Column(db.Integer, primary_key=True)
    hospital_name = db.Column(db.String(100), nullable=False)
    hospital_address = db.Column(db.String(255), nullable=False)
    working_hours_from = db.Column(db.Time, nullable=False)
    working_hours_to = db.Column(db.Time, nullable=False)
    working_days = db.Column(db.String(255), nullable=False)
    appointment_duration = db.Column(db.Integer, nullable=False, default=30)
    appointment_booking_enabled = db.Column(db.Boolean, nullable=False, default=True)
    appointment_cancellation_hours = db.Column(db.Integer, nullable=False, default=24)
    contact_phone = db.Column(db.String(15), nullable=False)
    contact_email = db.Column(db.String(100), nullable=False)

    def __repr__(self):
        return f"<HospitalSettings {self.hospital_name}>"


class Patient(Details):
    __tablename__ = "patients"
    __table_args__ = (
        db.UniqueConstraint("mobile_number", name="uq_patients_mobile_number"),
    )

    id = db.Column(db.Integer, db.ForeignKey("details.id"), primary_key=True)
    patient_id = db.Column(db.String(50), unique=True, nullable=True)
    mobile_number = db.Column(db.String(15), nullable=False)
    gender = db.Column(db.String(20), nullable=False)

    __mapper_args__ = {"polymorphic_identity": "patient"}

    def __repr__(self):
        return f"<Patient {self.name}>"


class Receptionist(Details):
    __tablename__ = "receptionists"

    id = db.Column(db.Integer, db.ForeignKey("details.id"), primary_key=True)
    receptionist_id = db.Column(db.String(50), unique=True, nullable=True)
    mobile_number = db.Column(db.String(15), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    __mapper_args__ = {"polymorphic_identity": "receptionist"}

    def __repr__(self):
        return f"<Receptionist {self.name}>"


class Appointment(db.Model):
    __tablename__ = "appointments"
    __table_args__ = (
        db.UniqueConstraint(
            "doctor_id",
            "appointment_date",
            "appointment_time",
            name="uq_appointment_doctor_slot",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    appointment_date = db.Column(db.Date, nullable=False)
    appointment_time = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    reason = db.Column(db.String(500), nullable=True)
    rejection_reason = db.Column(db.String(500), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)

    patient = db.relationship("Patient")
    doctor = db.relationship("Doctor")

    def __repr__(self):
        return f"<Appointment {self.id}: doctor {self.doctor_id} at {self.appointment_date}>"


class Prescription(db.Model):
    __tablename__ = "prescriptions"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True
    )
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True
    )
    medication = db.Column(db.String(150), nullable=False)
    dosage = db.Column(db.String(100), nullable=False)
    frequency = db.Column(db.String(100), nullable=False)
    duration = db.Column(db.String(100), nullable=False)
    instructions = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    patient = db.relationship("Patient")
    doctor = db.relationship("Doctor")

    def __repr__(self):
        return f"<Prescription {self.id} for patient {self.patient_id}>"


class Consultation(db.Model):
    __tablename__ = "consultations"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True
    )
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctors.id"), nullable=False, index=True
    )
    appointment_id = db.Column(
        db.Integer, db.ForeignKey("appointments.id"), nullable=True, index=True
    )
    symptoms = db.Column(db.Text, nullable=False, default="")
    diagnosis = db.Column(db.Text, nullable=False, default="")
    treatment_notes = db.Column(db.Text, nullable=False, default="")
    follow_up_date = db.Column(db.Date, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    patient = db.relationship("Patient")
    doctor = db.relationship("Doctor")
    appointment = db.relationship("Appointment")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patients.id"), nullable=False, index=True
    )
    appointment_id = db.Column(
        db.Integer, db.ForeignKey("appointments.id"), nullable=False, index=True
    )
    event_type = db.Column(db.String(40), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    patient = db.relationship("Patient")
    appointment = db.relationship("Appointment")

    def __repr__(self):
        return f"<Notification {self.id} for patient {self.patient_id}>"
    
