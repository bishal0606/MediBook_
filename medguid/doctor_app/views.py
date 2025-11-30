# doctor_app/views.py - COMPLETE DOCTOR VIEWS

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
import random
import string
import calendar
from twilio.rest import Client
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, get_user_model
from django.db.models import Q
from django.contrib.auth.models import User
from datetime import datetime
from django.contrib.auth import authenticate
from django.db import IntegrityError
from datetime import date, datetime
from django.views.decorators.cache import never_cache
import json
from django.db.models import Avg, Count
from django.conf import settings
from global_app.models import Department
from clinic_app.models import Clinic
from main.models import Patient, Doctor, Review, Topdoctors, LoginRecord, Specialization, Schedule

# Import utility functions
from main.utils import generate_otp, send_otp, verify_otp, get_review_stats

# ---------------------------
# DOCTOR SIGNUP 
# ---------------------------
def doctor_signup(request):
    """Handle doctor registration with multi-step form"""
    departments = Department.objects.all()
    specializations = Specialization.objects.all()
    clinics = Clinic.objects.all()
    
    context = {
        'departments': departments,
        'specializations': specializations,
        'clinics': clinics,
        'edit_mode': False,
        'GOOGLE_MAPS_API_KEY': settings.GOOGLE_MAPS_API_KEY,
        'DEFAULT_LATITUDE': settings.DEFAULT_LATITUDE,
        'DEFAULT_LONGITUDE': settings.DEFAULT_LONGITUDE
    }

    if request.method == 'POST':
        try:
            # Handle doctor registration
            dept_id = request.POST.get('department')
            specialization_id = request.POST.get('specialization')

            department = Department.objects.get(id=dept_id) if dept_id else None
            specialization = Specialization.objects.get(id=specialization_id) if specialization_id else None

            email = request.POST.get('email')
            password = request.POST.get('d_password')
            
            # Get clinic data with schedules
            clinics_data_str = request.POST.get('clinics_data', '[]')
            try:
                clinics_data = json.loads(clinics_data_str)
            except json.JSONDecodeError:
                clinics_data = []

            # Check if doctor already exists
            if Doctor.objects.filter(email=email).exists():
                messages.error(request, "A doctor with this email already exists.")
                return render(request, 'doctor_signup.html', context)

            # Create user and doctor
            django_user = User.objects.create_user(
                username=email,
                email=email,
                password=password
            )

            # Create doctor
            doctor = Doctor.objects.create(
                username=request.POST.get('username'),
                phone=request.POST.get('phone'),
                email=email,
                address=request.POST.get('address'),
                # New location fields
                state=request.POST.get('state', ''),
                district=request.POST.get('district', ''),
                latitude=request.POST.get('latitude') or None,
                longitude=request.POST.get('longitude') or None,
                qualification=request.POST.get('qualification'),
                specialization=specialization,
                fees=request.POST.get('fees') or 0,
                photo=request.FILES.get('photo'),
                experience=request.POST.get('experience') or 0,
                department=department,
                visiting_days=request.POST.get('visiting_days', ''),
                degree_proof=request.FILES.get('degree_proof'),
                status='pending',
                user=django_user
            )

            # Add clinics and create schedules
            for clinic_data in clinics_data:
                clinic_id = clinic_data['id']
                doctor.clinics.add(clinic_id)
                
                # Create schedules for this clinic
                for schedule_data in clinic_data.get('schedules', []):
                    day = schedule_data.get('day')
                    start_time = schedule_data.get('startTime')
                    end_time = schedule_data.get('endTime')
                    duration = schedule_data.get('duration', '30')  # Get slot duration
                    
                    if day and start_time and end_time:
                        try:
                            Schedule.objects.create(
                                doctor=doctor,
                                clinic_id=clinic_id,
                                day=day,
                                start_time=start_time,
                                end_time=end_time,
                                slot_duration=int(duration),  # Use the provided duration
                                max_patients=10
                            )
                        except Exception as e:
                            print(f"Error creating schedule: {e}")
                            continue

            messages.success(
                request,
                "Doctor application submitted! Your application is pending review. You'll be notified once approved."
            )
            return redirect('doctor_login')

        except Exception as e:
            messages.error(request, f"Error during registration: {str(e)}")
            return render(request, 'doctor_signup.html', context)

    return render(request, 'doctor_signup.html', context)

def edit_doctor_profile(request):
    """Edit doctor profile - reuse the same template"""
    if not request.user.is_authenticated or not hasattr(request.user, 'doctor_profile'):
        messages.error(request, "Please login as a doctor to edit your profile.")
        return redirect('login_selection')
    
    doctor = request.user.doctor_profile
    departments = Department.objects.all()
    specializations = Specialization.objects.all()
    clinics = Clinic.objects.all()
    
    # Prepare existing data for the form
    existing_schedules = Schedule.objects.filter(doctor=doctor)
    existing_clinics_data = []
    
    for clinic in doctor.clinics.all():
        clinic_schedules = existing_schedules.filter(clinic=clinic)
        schedules_dict = {}
        
        for schedule in clinic_schedules:
            schedules_dict[schedule.day] = {
                'startTime': schedule.start_time.strftime('%H:%M'),
                'endTime': schedule.end_time.strftime('%H:%M'),
                'duration': str(schedule.slot_duration)
            }
        
        existing_clinics_data.append({
            'id': clinic.id,
            'name': clinic.name,
            'schedules': schedules_dict
        })
    
    context = {
        'doctor': doctor,
        'departments': departments,
        'specializations': specializations,
        'clinics': clinics,
        'edit_mode': True,
        'existing_data': {
            'clinics': existing_clinics_data
        },
        'GOOGLE_MAPS_API_KEY': settings.GOOGLE_MAPS_API_KEY,
        'DEFAULT_LATITUDE': settings.DEFAULT_LATITUDE,
        'DEFAULT_LONGITUDE': settings.DEFAULT_LONGITUDE
    }

    if request.method == 'POST':
        try:
            # Update doctor information
            dept_id = request.POST.get('department')
            specialization_id = request.POST.get('specialization')

            department = Department.objects.get(id=dept_id) if dept_id else None
            specialization = Specialization.objects.get(id=specialization_id) if specialization_id else None

            doctor.username = request.POST.get('username')
            doctor.phone = request.POST.get('phone')
            doctor.address = request.POST.get('address')
            # Update location fields
            doctor.state = request.POST.get('state', '')
            doctor.district = request.POST.get('district', '')
            doctor.latitude = request.POST.get('latitude') or None
            doctor.longitude = request.POST.get('longitude') or None
            doctor.qualification = request.POST.get('qualification')
            doctor.specialization = specialization
            doctor.fees = request.POST.get('fees') or 0
            doctor.experience = request.POST.get('experience') or 0
            doctor.department = department
            doctor.visiting_days = request.POST.get('visiting_days', '')
            
            # Update photo if new one is provided
            if 'photo' in request.FILES:
                doctor.photo = request.FILES['photo']
            
            # Update degree proof if new one is provided
            if 'degree_proof' in request.FILES:
                doctor.degree_proof = request.FILES['degree_proof']
            
            doctor.save()

            # Update clinics and schedules
            clinics_data_str = request.POST.get('clinics_data', '[]')
            try:
                clinics_data = json.loads(clinics_data_str)
            except json.JSONDecodeError:
                clinics_data = []

            # Clear existing schedules
            Schedule.objects.filter(doctor=doctor).delete()
            
            # Update clinics and create new schedules
            doctor.clinics.clear()
            for clinic_data in clinics_data:
                clinic_id = clinic_data['id']
                doctor.clinics.add(clinic_id)
                
                # Create schedules for this clinic
                for schedule_data in clinic_data.get('schedules', []):
                    day = schedule_data.get('day')
                    start_time = schedule_data.get('startTime')
                    end_time = schedule_data.get('endTime')
                    duration = schedule_data.get('duration', '30')
                    
                    if day and start_time and end_time:
                        try:
                            Schedule.objects.create(
                                doctor=doctor,
                                clinic_id=clinic_id,
                                day=day,
                                start_time=start_time,
                                end_time=end_time,
                                slot_duration=int(duration),
                                max_patients=10
                            )
                        except Exception as e:
                            print(f"Error creating schedule: {e}")
                            continue

            messages.success(request, "Profile updated successfully!")
            return redirect('doctor_dashboard')

        except Exception as e:
            messages.error(request, f"Error updating profile: {str(e)}")
    
    return render(request, 'doctor_signup.html', context)

# ---------------------------
# DOCTOR LOGIN
# ---------------------------
def doctor_login_view(request):
    UserModel = get_user_model()

    if request.method == "POST":
        identifier = request.POST.get("identifier")  # doctor email
        otp = request.POST.get("otp")
        password = request.POST.get("password")  # new
        action = request.POST.get("action")

        try:
            doctor = Doctor.objects.get(email=identifier)
        except Doctor.DoesNotExist:
            messages.error(request, "Doctor with this email does not exist.")
            return render(request, "doctor_login.html")

        # ---------------- OTP flow ----------------
        if action == "send_otp":
            generated_otp = generate_otp()
            request.session["login_otp"] = generated_otp
            request.session["login_identifier"] = identifier
            send_otp(str(doctor.phone), generated_otp)
            messages.info(request, f"OTP sent to your registered phone.")
            return render(request, "doctor_login.html", {"identifier": identifier})

        if action == "login":  # OTP login
            session_otp = request.session.get("login_otp")
            session_identifier = request.session.get("login_identifier")
            if not verify_otp(otp, session_otp) or identifier != session_identifier:
                messages.error(request, "OTP not matched.")
                return render(request, "doctor_login.html", {"identifier": identifier})

            # Require approval before login
            if doctor.status != 'approved':
                messages.error(request, "Your account is not approved yet. Please wait for manager approval.")
                return render(request, "doctor_login.html", {"identifier": identifier})
            # OTP verified → login
            django_user, created = UserModel.objects.get_or_create(
                username=identifier,
                defaults={"email": doctor.email}
            )
            django_user.backend = "django.contrib.auth.backends.ModelBackend"
            login(request, django_user)
            request.session["user_id"] = doctor.id
            return redirect("doctor_dashboard")

        # ---------------- Password flow ----------------
        if action == "password_login":
            try:
                user_obj = User.objects.get(email=identifier)  # get user by email
                username = user_obj.username
            except User.DoesNotExist:
                messages.error(request, "No account found with this email.")
                return render(request, "doctor_login.html", {"identifier": identifier})

            user = authenticate(request, username=username, password=password)
            if user is not None:
                if doctor.status != 'approved':
                    messages.error(request, "Your account is not approved yet. Please wait for manager approval.")
                    return render(request, "doctor_login.html", {"identifier": identifier})
                login(request, user)
                request.session["user_id"] = doctor.id
                return redirect("doctor_dashboard")
            else:
                messages.error(request, "Invalid email or password.")
                return render(request, "doctor_login.html", {"identifier": identifier})
    return render(request, "doctor_login.html")

# ---------------------------
# DOCTOR PROFILE
# ---------------------------
from django.db.models import Avg

def doctor_profile_view(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)
    
    # Get sort parameter from URL, default to newest first
    sort_by = request.GET.get('sort', 'newest')
    
    # Base queryset - only show approved reviews
    reviews = Review.objects.filter(doctor=doctor, status='approved')
    
    # Apply sorting based on the parameter
    if sort_by == 'best':
        reviews = reviews.order_by('-overall', '-created_at')
    elif sort_by == 'worst':
        reviews = reviews.order_by('overall', '-created_at')
    else:  # newest (default)
        reviews = reviews.order_by('-created_at')
    
    # Calculate averages using utility function
    stats = get_review_stats(doctor)
    avg_bedside_manner = stats['avg_bedside_manner']
    avg_wait_time = stats['avg_wait_time']
    avg_overall = stats['avg_overall']
    review_count = stats['review_count']
    
    context = {
        'doctor': doctor,
        'reviews': reviews,
        'avg_bedside_manner': avg_bedside_manner,
        'avg_wait_time': avg_wait_time,
        'avg_overall': avg_overall,
        'review_count': review_count,
        'current_sort': sort_by,  # Pass current sort to template
    }
    return render(request, 'doctor_profile.html', context)

# ---------------------------
# DOCTOR ALL REVIEWS 
# ---------------------------

def doctor_all_reviews(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)
    reviews = Review.objects.filter(doctor=doctor, status='approved').order_by('-created_at')
    
    sort_by = request.GET.get('sort', 'best')
    if sort_by == 'worst':
        reviews = reviews.order_by('overall')  # Lowest rated first
    else:
        reviews = reviews.order_by('-overall')  # Highest rated first (default)
    
    # Calculate averages using utility function
    stats = get_review_stats(doctor)
    avg_bedside_manner = stats['avg_bedside_manner']
    avg_wait_time = stats['avg_wait_time']
    avg_overall = stats['avg_overall']
    review_count = stats['review_count']
    
    # Handle back navigation
    referrer = request.META.get('HTTP_REFERER', '')
    back_url = None
    
    if 'feedback' in referrer:
        back_url = '/feedback/'
    elif 'doctor' in referrer and doctor_id in referrer:
        back_url = f'/doctor/{doctor_id}/'
    else:
        back_url = f'/doctor/{doctor_id}/'
    
    context = {
        'doctor': doctor,
        'reviews': reviews,  # This will contain ALL reviews, not limited to 3
        'avg_bedside_manner': avg_bedside_manner,
        'avg_wait_time': avg_wait_time,
        'avg_overall': avg_overall,
        'review_count': review_count,
        'back_url': back_url,
    }
    return render(request, 'doctor_all_reviews.html', context)
