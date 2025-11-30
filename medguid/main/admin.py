from django.contrib import admin
from django.contrib.auth.hashers import make_password
from .models import Patient, Doctor, LoginRecord, Staff, Topdoctors, Review
from .models import Service, Schedule
from .models import Department, Specialization
from .models import Clinic  # ADD THIS LINE


# --- ADD THIS NEW ACTION FUNCTION ---
@admin.action(description="Move to Topdoctors")
def move_to_top_doctors(modeladmin, request, queryset):
    """
    Action to copy selected Doctor objects to the Topdoctors model.
    It avoids creating duplicates if the doctor is already in the list.
    """
    doctors_moved = 0
    for doctor in queryset:
        obj, created = Topdoctors.objects.get_or_create(
            id=doctor.id,
            defaults={
                'username': doctor.username,
                'phone': doctor.phone,
                'email': doctor.email,
                'address': doctor.address,
                'qualification': doctor.qualification,
                'specialization': doctor.specialization,
                'fees': doctor.fees,
                'photo': doctor.photo,
            }
        )
        if created:
            doctors_moved += 1

    modeladmin.message_user(request, f"{doctors_moved} doctor(s) successfully moved to the Topdoctors list.")


# -------------------------------
# PATIENT ADMIN
# -------------------------------
@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ('id', 'username', 'phone', 'email', 'address', 'show_password')
    search_fields = ('username', 'phone', 'email')

    def show_password(self, obj):
        return obj.user.password if hasattr(obj, 'user') and obj.user else "—"
    show_password.short_description = "Password (hashed)"

    def save_model(self, request, obj, form, change):
        """Hash password if admin sets/updates it"""
        if hasattr(obj, 'user') and obj.user and 'password' in form.cleaned_data:
            raw_password = form.cleaned_data['password']
            if raw_password:  # only if not empty
                obj.user.password = make_password(raw_password)
                obj.user.save()
        super().save_model(request, obj, form, change)


# -------------------------------
# DOCTOR ADMIN
# -------------------------------
@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'username', 'phone', 'email', 'address',
        'qualification', 'specialization', 'fees', 'photo',
        'show_password'
    )
    search_fields = ('username', 'phone', 'email', 'specialization')
    actions = [move_to_top_doctors]

    def show_password(self, obj):
        return obj.user.password if hasattr(obj, 'user') and obj.user else "—"
    show_password.short_description = "Password (hashed)"

    def save_model(self, request, obj, form, change):
        """Hash password if admin sets/updates it"""
        if hasattr(obj, 'user') and obj.user and 'password' in form.cleaned_data:
            raw_password = form.cleaned_data['password']
            if raw_password:
                obj.user.password = make_password(raw_password)
                obj.user.save()
        super().save_model(request, obj, form, change)


# -------------------------------
# OTHER ADMINS
# -------------------------------
@admin.register(LoginRecord)
class LoginRecordAdmin(admin.ModelAdmin):
    list_display = ('user_id', 'username', 'occupation', 'login_time', 'verified', 'device_ip')
    search_fields = ('user_id', 'username', 'occupation', 'device_ip')


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ('id', 'username', 'phone', 'email', 'role')
    search_fields = ('username', 'phone', 'email', 'role')


@admin.register(Topdoctors)
class TopdoctorsAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'username', 'phone', 'email', 'address',
        'qualification', 'specialization', 'fees', 'photo'
    )
    search_fields = ('username', 'phone', 'email', 'specialization')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('doctor', 'patient', 'overall', 'bedside_manner', 'wait_time', 'created_at')
    list_filter = ('overall', 'doctor')
    search_fields = ('doctor__username', 'patient__username', 'experience_text')


@admin.register(Specialization)
class SpecializationAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)