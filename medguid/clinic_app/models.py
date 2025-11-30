from django.db import models
from django.db.models import Avg
from global_app.models import Department, Surgery, Implant

def clinic_photo_upload_path(instance, filename):
    ext = filename.split('.')[-1]
    return f'clinic_photos/{instance.id}.{ext}'

class Clinic(models.Model):
    name = models.CharField(max_length=150)
    address = models.TextField()
    # New location fields
    state = models.CharField(max_length=100, default='', blank=True)
    district = models.CharField(max_length=100, default='', blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    contact_number = models.CharField(max_length=20, default="0000000000")
    email = models.EmailField(blank=True)
    photo = models.ImageField(upload_to=clinic_photo_upload_path, blank=True, null=True)

    def __str__(self):
        return self.name

    # Rating properties
    @property
    def average_rating(self):
        result = self.clinic_reviews.filter(status='approved').aggregate(avg=Avg('overall'))
        avg = result['avg'] or 0
        return round(avg, 1)

    @property
    def average_rating_int(self):
        result = self.clinic_reviews.filter(status='approved').aggregate(avg=Avg('overall'))
        avg = result['avg'] or 0
        return int(round(avg))

    @property
    def review_count(self):
        return self.clinic_reviews.filter(status='approved').count()

class ClinicReview(models.Model):
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="clinic_reviews")
    patient = models.ForeignKey('main.Patient', on_delete=models.CASCADE)
    overall = models.IntegerField(default=0)
    experience_text = models.TextField()
    testimonial = models.CharField(max_length=255, blank=True, null=True)
    prescription_proof = models.FileField(upload_to='prescriptions/', blank=True, null=True)
    reason_text = models.TextField(blank=True, null=True)
    is_anonymous = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='pending')  # pending/approved/rejected

    def __str__(self):
        return f"Review for {self.clinic.name} by {self.patient.username}"

    class Meta:
        unique_together = ('clinic', 'patient')

class ClinicDepartment(models.Model):
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name='clinic_departments')
    department = models.ForeignKey(Department, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.clinic.name} - {self.department.name}"

class ClinicSurgery(models.Model):
    clinic_department = models.ForeignKey(
        ClinicDepartment,
        on_delete=models.CASCADE,
        related_name='surgeries'
    )
    surgery = models.ForeignKey(
        Surgery,
        on_delete=models.CASCADE
    )
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.clinic_department.clinic.name} - {self.surgery.name}"

class ClinicImplant(models.Model):
    clinic_department = models.ForeignKey(
        ClinicDepartment,
        on_delete=models.CASCADE,
        related_name='implants'
    )
    implant = models.ForeignKey(
        Implant,
        on_delete=models.CASCADE
    )
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.clinic_department.clinic.name} - {self.implant.name}"