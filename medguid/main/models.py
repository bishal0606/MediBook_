from django.db import models
from django.db.models import Avg, Count
from django.utils.timezone import now
from django.contrib.auth.models import User
from global_app.models import Department
from clinic_app.models import Clinic


# -------------------------
# ID GENERATORS
# -------------------------
def generate_patient_id():
    year = str(now().year)[-2:]  # last 2 digits of year
    prefix = f"PAT-{year}-"

    last_patient = Patient.objects.filter(id__startswith=prefix).order_by("id").last()
    if last_patient:
        try:
            last_num = int(last_patient.id.split("-")[-1])
        except Exception:
            last_num = 0
        new_number = last_num + 1
    else:
        new_number = 1

    return f"{prefix}{new_number:06d}"  # e.g. PAT-25-000001


def generate_doctor_id():
    year = str(now().year)[-2:]
    prefix = f"DOC-{year}-"

    last_doctor = Doctor.objects.filter(id__startswith=prefix).order_by("id").last()
    if last_doctor:
        try:
            last_num = int(last_doctor.id.split("-")[-1])
        except Exception:
            last_num = 0
        new_number = last_num + 1
    else:
        new_number = 1

    return f"{prefix}{new_number:06d}"  # e.g. DOC-25-000001


# -------------------------
# PATIENT MODEL
# -------------------------
class Patient(models.Model):
    user = models.OneToOneField(
    User,
    on_delete=models.CASCADE,
    related_name="patient_profile",
    null=True,
    blank=True
)

    id = models.CharField(primary_key=True, max_length=20, unique=True, default=generate_patient_id, editable=False)
    username = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, unique=True)  # login via phone
    email = models.EmailField(blank=True, null=True)
    address = models.TextField()
    # New location fields
    state = models.CharField(max_length=100, default='', blank=True)
    district = models.CharField(max_length=100, default='', blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)

    def __str__(self):
        return f"{self.username} ({self.id})"

# class Department(models.Model):
#     name = models.CharField(max_length=100, unique=True)

#     def __str__(self):
#         return self.name
class Specialization(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


# -------------------------
# DOCTOR MODEL
# -------------------------
def doctor_photo_upload_path(instance, filename):
    ext = filename.split('.')[-1]
    return f'doctor_photos/{instance.id}.{ext}'


def degree_proof_upload_path(instance, filename):
    ext = filename.split('.')[-1]
    return f'degree_proofs/{instance.id}.{ext}'

# class Clinic(models.Model):
#     name = models.CharField(max_length=200, unique=True)
#     address = models.TextField()
#     phone = models.CharField(max_length=15, blank=True, null=True)
#     email = models.EmailField(blank=True, null=True)
#     is_active = models.BooleanField(default=True)
#     created_at = models.DateTimeField(auto_now_add=True)
#     updated_at = models.DateTimeField(auto_now=True)
    
#     def __str__(self):
#         return self.name

#     class Meta:
#         db_table = 'clinic'

class Doctor(models.Model):
    user = models.OneToOneField(
    User,
    on_delete=models.CASCADE,
    related_name="doctor_profile",
    null=True,
    blank=True
)
    id = models.CharField(primary_key=True, max_length=20, unique=True, default=generate_doctor_id, editable=False)
    username = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    email = models.EmailField(unique=True)  # login via email
    address = models.TextField()
    # New location fields
    state = models.CharField(max_length=100, default='', blank=True)
    district = models.CharField(max_length=100, default='', blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    qualification = models.CharField(max_length=255)
    #specialization = models.CharField(max_length=255)
    fees = models.DecimalField(max_digits=10, decimal_places=2)
    photo = models.ImageField(upload_to=doctor_photo_upload_path)

    experience = models.PositiveIntegerField(default=0)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    specialization = models.ForeignKey(Specialization, on_delete=models.SET_NULL, null=True, blank=True)
    clinics = models.ManyToManyField(Clinic, related_name='doctors', blank=True)
    clinic_address = models.TextField(blank=True, null=True)
    visiting_days = models.CharField(max_length=200, blank=True, null=True)  # comma-separated
    visiting_hours_start = models.TimeField(blank=True, null=True)
    visiting_hours_end = models.TimeField(blank=True, null=True)
    degree_proof = models.FileField(upload_to=degree_proof_upload_path, null=True, blank=True)
    status = models.CharField(max_length=20, default='pending')  # approval status

    def __str__(self):
        return f"Dr. {self.username} ({self.id})"

    # --- AVG COUNT AND RATING ---
    @property
    def average_rating(self):
        result = self.reviews.filter(status='approved').aggregate(avg=Avg('overall'))
        avg = result['avg'] or 0
        return round(avg, 1)  # one decimal for text

    @property
    def average_rating_int(self):
        result = self.reviews.filter(status='approved').aggregate(avg=Avg('overall'))
        avg = result['avg'] or 0
        return int(round(avg))  # full star count

    @property
    def review_count(self):
        return self.reviews.filter(status='approved').count()


# -------------------------
# OTHER MODELS (UNCHANGED)
# -------------------------

class Staff(models.Model):
    ROLE_CHOICES = [
        ('chief_staff', 'Chief Staff'),
        ('staff', 'Staff'),
        ('doctor', 'Doctor'),
    ]
    id = models.CharField(primary_key=True, max_length=20)
    username = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    email = models.EmailField()
    role = models.CharField(max_length=30, choices=ROLE_CHOICES)

    def __str__(self):
        return f"{self.username} ({self.role})"


class LoginRecord(models.Model):
    user_id = models.CharField(max_length=23)
    username = models.CharField(max_length=150)
    occupation = models.CharField(max_length=20, default='Unknown', blank=True, null=True)
    login_time = models.DateTimeField(auto_now_add=True)
    verified = models.BooleanField(default=False)
    device_ip = models.GenericIPAddressField()

    def __str__(self):
        return f"{self.user_id} ({self.username}) [{self.occupation}] at {self.login_time} - {'Verified' if self.verified else 'Not Verified'}"


class Topdoctors(models.Model):
    id = models.CharField(primary_key=True, max_length=23, editable=False)
    username = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    address = models.TextField()
    qualification = models.CharField(max_length=255)
    specialization = models.CharField(max_length=255)
    fees = models.DecimalField(max_digits=10, decimal_places=2)
    photo = models.ImageField(upload_to='top_doctor_photos/')

    def __str__(self):
        return f"Top Doctor: {self.username}"


class Service(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='services')
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=255)
    icon = models.CharField(max_length=50, default='notes-medical')

    def __str__(self):
        return self.name


class Schedule(models.Model):
    DAY_CHOICES = [
        ('Monday', 'Monday'), ('Tuesday', 'Tuesday'), ('Wednesday', 'Wednesday'),
        ('Thursday', 'Thursday'), ('Friday', 'Friday'), ('Saturday', 'Saturday'),
        ('Sunday', 'Sunday')
    ]
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='schedules')
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name='schedules')
    day = models.CharField(max_length=10, choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_duration = models.PositiveIntegerField(default=30)  # in minutes
    max_patients = models.PositiveIntegerField(default=10)

    def __str__(self):
        return f"{self.doctor.username} - {self.clinic.name} - {self.day} ({self.start_time} - {self.end_time})"


class Review(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="reviews")
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)

    bedside_manner = models.IntegerField(default=0)
    wait_time = models.IntegerField(default=0)
    overall = models.IntegerField(default=0)

    experience_text = models.TextField()
    testimonial = models.CharField(max_length=255, blank=True, null=True)

    prescription_proof = models.FileField(upload_to='prescriptions/', blank=True, null=True)
    reason_text = models.TextField(blank=True, null=True)
    is_anonymous = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='pending')  # pending/approved/rejected

    def __str__(self):
        return f"Review for {self.doctor.username} by {self.patient.username}"

    class Meta:
        unique_together = ('doctor', 'patient')   # Prevent duplicate reviews
        # OR (newer Django style)
        # constraints = [
        #     models.UniqueConstraint(fields=['doctor', 'patient'], name='unique_doctor_patient_review')
        # ]
class Appointment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]
    
    id = models.CharField(primary_key=True, max_length=20, unique=True, editable=False)
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE)
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, null=True, blank=True)
    
    appointment_date = models.DateField()
    appointment_time = models.TimeField()
    
    symptoms = models.TextField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    booking_fee = models.DecimalField(max_digits=10, decimal_places=2, default=50)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    payment_method = models.CharField(max_length=50, blank=True, null=True)
    
    # Marketing fields
    discount_applied = models.ForeignKey('DiscountBar', on_delete=models.SET_NULL, null=True, blank=True, related_name='appointments')
    coupon_applied = models.ForeignKey('Coupon', on_delete=models.SET_NULL, null=True, blank=True, related_name='appointments')
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Discount amount applied")
    final_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Final amount after discount")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def save(self, *args, **kwargs):
        if not self.id:
            year = str(now().year)[-2:]
            prefix = f"APT-{year}-"
            last_appointment = Appointment.objects.filter(id__startswith=prefix).order_by("id").last()
            if last_appointment:
                try:
                    last_num = int(last_appointment.id.split("-")[-1])
                except Exception:
                    last_num = 0
                new_number = last_num + 1
            else:
                new_number = 1
            self.id = f"{prefix}{new_number:06d}"
        
        self.total_amount = self.consultation_fee + self.booking_fee
        
        # Calculate discount and final amount
        self.discount_amount = 0
        if self.discount_applied:
            if self.discount_applied.discount_type == 'percentage':
                self.discount_amount = (self.total_amount * self.discount_applied.discount_value) / 100
            else:
                self.discount_amount = min(self.discount_applied.discount_value, self.total_amount)
        
        if self.coupon_applied:
            coupon_discount = 0
            if self.coupon_applied.discount_type == 'percentage':
                coupon_discount = (self.total_amount * self.coupon_applied.discount_value) / 100
            else:
                coupon_discount = min(self.coupon_applied.discount_value, self.total_amount)
            
            # Use the higher discount between discount bar and coupon
            self.discount_amount = max(self.discount_amount, coupon_discount)
        
        self.final_amount = max(0, self.total_amount - self.discount_amount)
        
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"{self.id} - {self.patient.username} with Dr. {self.doctor.username}"

class TimeSlot(models.Model):
    schedule = models.ForeignKey(Schedule, on_delete=models.CASCADE, related_name='time_slots')
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_available = models.BooleanField(default=True)
    
    def __str__(self):
        return f"{self.schedule.doctor.username} - {self.schedule.day} {self.start_time}-{self.end_time}"


# -------------------------
# MARKETING MODELS
# -------------------------

class DiscountBar(models.Model):
    """Model for managing discount bar on homepage"""
    title = models.CharField(max_length=200, help_text="Discount bar message")
    discount_type = models.CharField(max_length=10, choices=[
        ('percentage', 'Percentage (%)'),
        ('amount', 'Fixed Amount (₹)')
    ], default='percentage')
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, help_text="Discount value (percentage or amount)")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Discount Bar"
        verbose_name_plural = "Discount Bars"
    
    def __str__(self):
        return f"{self.title} - {self.discount_value}{'%' if self.discount_type == 'percentage' else '₹'}"
    
    @property
    def display_text(self):
        """Get formatted display text for the discount bar"""
        if self.discount_type == 'percentage':
            return f"{self.title} - {self.discount_value}% OFF!"
        else:
            return f"{self.title} - ₹{self.discount_value} OFF!"


class Coupon(models.Model):
    """Model for managing coupon cards in slider"""
    title = models.CharField(max_length=100, help_text="Coupon title")
    discount_type = models.CharField(max_length=10, choices=[
        ('percentage', 'Percentage (%)'),
        ('amount', 'Fixed Amount (₹)')
    ], default='percentage')
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, help_text="Discount value")
    description = models.TextField(max_length=200, help_text="Short promotional description")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Coupon"
        verbose_name_plural = "Coupons"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.title} - {self.discount_value}{'%' if self.discount_type == 'percentage' else '₹'}"
    
    @property
    def display_discount(self):
        """Get formatted discount display"""
        if self.discount_type == 'percentage':
            return f"{self.discount_value}%"
        else:
            return f"₹{self.discount_value}"


class MarketingSettings(models.Model):
    """Model for global marketing settings"""
    discount_bar_enabled = models.BooleanField(default=True, help_text="Enable/disable discount bar on homepage")
    coupon_slider_enabled = models.BooleanField(default=True, help_text="Enable/disable coupon slider on homepage")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Marketing Settings"
        verbose_name_plural = "Marketing Settings"
    
    def __str__(self):
        return "Marketing Settings"
    
    def save(self, *args, **kwargs):
        # Ensure only one instance exists
        if not self.pk and MarketingSettings.objects.exists():
            return MarketingSettings.objects.first()
        super().save(*args, **kwargs)
    
    @classmethod
    def get_settings(cls):
        """Get or create marketing settings"""
        settings, created = cls.objects.get_or_create(pk=1)
        return settings