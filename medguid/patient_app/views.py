from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from main.models import Patient, Doctor, Review, Appointment, Schedule, Clinic
import random
import string
from twilio.rest import Client
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, get_user_model
from django.db.models import Q
from django.contrib.auth.models import User
from datetime import datetime
from django.contrib.auth import authenticate
from django.db import IntegrityError
import calendar
from datetime import date, datetime
from django.views.decorators.cache import never_cache
from django.db.models import Avg, Count
import json
from django.utils import timezone

# Utility functions
def generate_otp():
    """Generate a 6-digit OTP"""
    return ''.join(random.choices(string.digits, k=6))

def send_otp(phone_number, otp):
    """Send OTP via Twilio (you need to implement this based on your Twilio setup)"""
    try:
        # Your Twilio implementation here
        # client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        # message = client.messages.create(
        #     body=f'Your OTP for MediBook login is: {otp}',
        #     from_=settings.TWILIO_PHONE_NUMBER,
        #     to=phone_number
        # )
        print(f"OTP sent to {phone_number}: {otp}")  # Remove this in production
        return True
    except Exception as e:
        print(f"Error sending OTP: {e}")
        return False

def verify_otp(entered_otp, stored_otp):
    """Verify OTP"""
    return entered_otp == stored_otp

# ---------------------------
# PATIENT SIGNUP
# ---------------------------
def patient_signup(request):
    """Handle patient-only signup"""
    if request.method == 'POST':
        # Handle patient registration
        phone = request.POST.get('p_phone')
        email = request.POST.get('p_email')
        password = request.POST.get('p_password')

        # Check if patient already exists
        if Patient.objects.filter(phone=phone).exists():
            messages.error(request, "A patient with this phone number already exists.")
            return render(request, 'patient_signup.html')

        # Create user and patient
        django_user = None
        if User.objects.filter(username=phone).exists():
            django_user = User.objects.get(username=phone)
            django_user.email = email or ''
            django_user.set_password(password)
            django_user.save()
        else:
            django_user = User.objects.create_user(
                username=phone,
                email=email or '',
                password=password
            )

        kwargs = {}
        if hasattr(Patient, 'user'):
            kwargs['user'] = django_user

        patient = Patient.objects.create(
            username=request.POST.get('p_username'),
            phone=phone,
            email=email,
            address=request.POST.get('p_address'),
            **kwargs
        )
        
        messages.success(request, f"Patient account created! Your User ID is: {patient.id}")
        return redirect('patient_login')

    # GET request - just render the form
    return render(request, 'patient_signup.html')

# ---------------------------
# PATIENT LOGIN
# ---------------------------
def patient_login_view(request):
    UserModel = get_user_model()

    if request.method == "POST":
        identifier = request.POST.get("identifier")  # patient phone
        otp = request.POST.get("otp")
        password = request.POST.get("password")  # new
        action = request.POST.get("action")

        try:
            patient = Patient.objects.get(phone=identifier)
        except Patient.DoesNotExist:
            messages.error(request, "Patient with this phone number does not exist.")
            return render(request, "patient_login.html")

        # ---------------- OTP flow ----------------
        if action == "send_otp":
            generated_otp = generate_otp()
            request.session["login_otp"] = generated_otp
            request.session["login_identifier"] = identifier
            send_otp(str(patient.phone), generated_otp)
            messages.info(request, f"OTP sent to your registered phone.")
            return render(request, "patient_login.html", {"identifier": identifier})

        if action == "login":  # OTP login
            session_otp = request.session.get("login_otp")
            session_identifier = request.session.get("login_identifier")
            if not verify_otp(otp, session_otp) or identifier != session_identifier:
                messages.error(request, "OTP not matched.")
                return render(request, "patient_login.html", {"identifier": identifier})

            # OTP verified → login
            django_user, created = UserModel.objects.get_or_create(
                username=identifier,
                defaults={"email": patient.email}
            )
            django_user.backend = "django.contrib.auth.backends.ModelBackend"
            login(request, django_user)
            
            # Link user to patient profile
            patient.user = django_user
            patient.save()
            
            request.session["user_id"] = patient.id
            next_url = request.GET.get("next") or request.POST.get("next")

            if next_url:
                return redirect(next_url)
            return redirect("patient_dashboard")

        # ---------------- Password flow ----------------
        if action == "password_login":
            user = authenticate(request, username=identifier, password=password)
            if user is not None:
                login(request, user)
                
                # Link user to patient profile
                patient.user = user
                patient.save()
                
                request.session["user_id"] = patient.id
                next_url = request.GET.get("next") or request.POST.get("next")

                if next_url:
                    return redirect(next_url)
                return redirect("patient_dashboard")
            else:
                messages.error(request, "Invalid phone or password.")
                return render(request, "patient_login.html", {"identifier": identifier})

    return render(request, "patient_login.html")

# ---------------------------
# PATIENT DASHBOARD - UPDATED FOR COMPACT DESIGN
# ---------------------------
@never_cache
@login_required(login_url='patient_login')
def patient_dashboard(request):
    """Patient dashboard focused on bookings"""
    # Try to get the Patient object linked to this user
    patient = getattr(request.user, "patient_profile", None)

    # Fallback to session if patient_profile isn't set
    if not patient:
        pid = request.session.get("user_id")
        if pid:
            try:
                patient = Patient.objects.get(id=pid)
            except Patient.DoesNotExist:
                patient = None

    if not patient:
        messages.error(request, "Please login as a patient to access the dashboard.")
        return redirect('login_selection')

    # Get all appointments for this patient
    try:
        all_appointments = Appointment.objects.filter(patient=patient).order_by('-appointment_date', '-appointment_time')
    except Exception as e:
        print(f"Error fetching appointments: {e}")
        all_appointments = []

    # Separate appointments by status and date
    today = timezone.now().date()
    
    # Upcoming appointments (today or future, not completed/cancelled)
    upcoming_appointments = all_appointments.filter(
        appointment_date__gte=today,
        status__in=['pending', 'confirmed']
    ).order_by('appointment_date', 'appointment_time')
    
    # Completed appointments
    completed_appointments = all_appointments.filter(
        status='completed'
    ).order_by('-appointment_date', '-appointment_time')
    
    # Cancelled appointments
    cancelled_appointments = all_appointments.filter(
        status='cancelled'
    ).order_by('-appointment_date', '-appointment_time')

    # Also include appointments from past dates in completed (if they're not explicitly marked as completed)
    past_appointments = all_appointments.filter(
        appointment_date__lt=today,
        status__in=['pending', 'confirmed']
    )
    
    # If you want to automatically mark past appointments as completed:
    # for appointment in past_appointments:
    #     appointment.status = 'completed'
    #     appointment.save()
    
    # Combine explicitly completed with past appointments
    all_completed = list(completed_appointments) + list(past_appointments)
    
    # Get unique doctors and clinics count
    try:
        total_doctors = all_appointments.values('doctor').distinct().count()
        total_clinics = all_appointments.values('clinic').distinct().count()
    except Exception as e:
        print(f"Error counting doctors/clinics: {e}")
        total_doctors = 0
        total_clinics = 0

    context = {
        "patient": patient,
        "upcoming_appointments": upcoming_appointments,
        "completed_appointments": all_completed,
        "cancelled_appointments": cancelled_appointments,
        "total_doctors": total_doctors,
        "total_clinics": total_clinics,
    }
    
    return render(request, "patient_dashboard.html", context)
@login_required(login_url='patient_login')
def appointment_details(request, appointment_id):
    """View detailed appointment information"""
    # Try to get the Patient object linked to this user
    patient = getattr(request.user, "patient_profile", None)

    # Fallback to session if patient_profile isn't set
    if not patient:
        pid = request.session.get("user_id")
        if pid:
            try:
                patient = Patient.objects.get(id=pid)
            except Patient.DoesNotExist:
                patient = None

    if not patient:
        messages.error(request, "Please login as a patient to view appointment details.")
        return redirect('login_selection')

    # Get the appointment
    try:
        appointment = Appointment.objects.get(id=appointment_id, patient=patient)
    except Appointment.DoesNotExist:
        messages.error(request, "Appointment not found or you don't have permission to view it.")
        return redirect('patient_dashboard')

    context = {
        'appointment': appointment,
        'patient': patient,
    }
    
    return render(request, 'appointment_details.html', context)