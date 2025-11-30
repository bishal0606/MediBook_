from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics import renderPDF
from io import BytesIO
import os
from django.contrib import messages
from django.http import JsonResponse
from django.db import transaction
from django.utils import timezone
from .models import Patient, Doctor, Review, Topdoctors, LoginRecord, Department, Specialization, Schedule, Clinic, Appointment, DiscountBar, Coupon, MarketingSettings
import random
import string
from datetime import datetime
from twilio.rest import Client
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, get_user_model
from django.core.mail import send_mail
from django.db.models import Q
from django.contrib.auth.models import User
from django.db import connection
from datetime import datetime
from django.contrib.auth import authenticate
from django.db import IntegrityError
import calendar
from datetime import date, datetime, timedelta
from django.views.decorators.cache import never_cache
from django.db.models import Avg, Count
import json
from decouple import config
from django.http import JsonResponse
import json


# Import utility functions
from .utils import generate_otp, send_otp, verify_otp, calculate_distance, calculate_road_distance, calculate_multiple_road_distances, sort_by_distance, get_review_stats, get_clinic_stats

# ---------------------------
# INDEX
# ---------------------------
def index(request):
    # Get marketing data
    marketing_settings = MarketingSettings.get_settings()
    active_discount_bar = None
    active_coupons = []
    
    if marketing_settings.discount_bar_enabled:
        active_discount_bar = DiscountBar.objects.filter(is_active=True).first()
    
    if marketing_settings.coupon_slider_enabled:
        active_coupons = Coupon.objects.filter(is_active=True).order_by('-created_at')[:5]  # Limit to 5 for performance
    
    # Detect if the Review.status column exists (to prevent runtime SQL errors before migration)
    def review_status_supported():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
                return cursor.fetchone() is not None
        except Exception:
            return False

    status_supported = review_status_supported()

    if status_supported:
        top_doctors = Doctor.objects.filter(status='approved').annotate(
            avg_rating=Avg('reviews__overall', filter=Q(reviews__status='approved')),
            rev_count=Count('reviews', filter=Q(reviews__status='approved'))
        ).order_by('-avg_rating', '-rev_count')[:6]
        reviews = Review.objects.filter(is_anonymous=False, status='approved').order_by('-created_at')
    else:
        top_doctors = Doctor.objects.filter(status='approved').annotate(
            avg_rating=Avg('reviews__overall'),
            rev_count=Count('reviews')
        ).order_by('-avg_rating', '-rev_count')[:6]
        reviews = Review.objects.filter(is_anonymous=False).order_by('-created_at')
    
    # Add best review for each doctor
    for doctor in top_doctors:
        if status_supported:
            doctor.best_review = Review.objects.filter(doctor=doctor, status='approved').order_by('-overall').first()
        else:
            doctor.best_review = Review.objects.filter(doctor=doctor).order_by('-overall').first()
    
    # If no reviews exist, create some sample testimonials for demo
    if not reviews.exists():
        # Create sample testimonials if none exist
        sample_testimonials = [
            {
                'testimonial': 'MediBook helped me find the perfect cardiologist. The reviews were honest and the booking process was seamless.',
                'patient_name': 'Sarah Johnson',
                'doctor_name': 'Dr. Michael Chen'
            },
            {
                'testimonial': 'I was able to compare doctors easily and found one that matched my needs perfectly. Highly recommended!',
                'patient_name': 'John Smith',
                'doctor_name': 'Dr. Emily Rodriguez'
            },
            {
                'testimonial': 'The platform made it so easy to find a specialist in my area. The reviews helped me make an informed decision.',
                'patient_name': 'Maria Garcia',
                'doctor_name': 'Dr. David Wilson'
            }
        ]
        
        # Create mock review objects for display
        class MockReview:
            def __init__(self, testimonial, patient_name, doctor_name):
                self.testimonial = testimonial
                self.experience_text = testimonial
                self.is_anonymous = False
                self.patient = type('Patient', (), {'username': patient_name})()
                self.doctor = type('Doctor', (), {'username': doctor_name})()
        
        reviews = [MockReview(**testimonial) for testimonial in sample_testimonials]
    departments = Department.objects.all()
    specializations = Specialization.objects.all()

    # Get stats for the homepage
    total_patients = Patient.objects.count()
    total_doctors = Doctor.objects.filter(status='approved').count()
    total_clinics = Clinic.objects.count()
    total_reviews = Review.objects.count()

    # Get all approved doctors for search functionality
    if status_supported:
        all_doctors = Doctor.objects.filter(status='approved').annotate(
            avg_rating=Avg('reviews__overall', filter=Q(reviews__status='approved')),
            rev_count=Count('reviews', filter=Q(reviews__status='approved'))
        ).order_by('-avg_rating', '-rev_count')
    else:
        all_doctors = Doctor.objects.filter(status='approved').annotate(
            avg_rating=Avg('reviews__overall'),
            rev_count=Count('reviews')
        ).order_by('-avg_rating', '-rev_count')

    context = {
        'doctors': top_doctors,
        'all_doctors': all_doctors,  # All approved doctors for search
        'reviews': reviews,
        'departments': departments,
        'specializations': specializations,
        'total_patients': total_patients,
        'total_doctors': total_doctors,
        'total_clinics': total_clinics,
        'total_reviews': total_reviews,
        # Marketing data
        'marketing_settings': marketing_settings,
        'active_discount_bar': active_discount_bar,
        'active_coupons': active_coupons,
    }
    return render(request, 'index.html', context)

# ---------------------------
# SIGNUP SELECTION
# ---------------------------
def signup_selection(request):
    """Render the signup selection page"""
    return render(request, 'signup_selection.html')

# ---------------------------
# LOGIN SELECTION PAGE
# ---------------------------
def login_selection(request):
    return render(request, "login_selection.html")

def generate_user_id(phone):
    letters = ''.join(random.choices(string.ascii_uppercase, k=3))
    return f"{letters}{phone}"

# ---------------------------
# FIND DOCTORS (filters)
# ---------------------------
def find_doctors(request):
    query = request.GET.get('query', '')
    department_id = request.GET.get('department', '')
    specialization_id = request.GET.get('specialization', '')
    day = request.GET.get('day', '')
    state = request.GET.get('state', '')
    district = request.GET.get('district', '')
    user_lat = request.GET.get('lat', '')
    user_lng = request.GET.get('lng', '')
    
    

    doctors = Doctor.objects.filter(status='approved')

    if query:
        doctors = doctors.filter(
            Q(username__icontains=query) |
            Q(qualification__icontains=query) |
            Q(specialization__name__icontains=query)
        )

    if department_id:
        doctors = doctors.filter(department_id=department_id)

    if specialization_id:
        doctors = doctors.filter(specialization_id=specialization_id)

    if day:
        doctors = doctors.filter(schedules__day__iexact=day).distinct()
    
    # Remove manual state/district filtering - we'll use location-based sorting instead
    # This ensures we get all doctors and sort by clinic location, not personal address

    # Sort by distance if user location is provided
    if user_lat and user_lng:
        try:
            user_lat = float(user_lat)
            user_lng = float(user_lng)
            
            # Collect all unique clinic coordinates for batch distance calculation
            clinic_coordinates = set()
            doctor_clinic_mapping = {}
            
            for doctor in doctors:
                doctor_clinics = []
                for clinic in doctor.clinics.all():
                    if clinic.latitude and clinic.longitude:
                        coord = (clinic.latitude, clinic.longitude)
                        clinic_coordinates.add(coord)
                        doctor_clinics.append((clinic, coord))
                
                # Add doctor's personal location if no clinic coordinates
                if not doctor_clinics and doctor.latitude and doctor.longitude:
                    coord = (doctor.latitude, doctor.longitude)
                    clinic_coordinates.add(coord)
                    doctor_clinics.append((None, coord))  # None indicates doctor's personal location
                
                doctor_clinic_mapping[doctor] = doctor_clinics
            
            # Batch calculate road distances for all unique coordinates
            if clinic_coordinates:
                clinic_distances = calculate_multiple_road_distances(
                    user_lat, user_lng, list(clinic_coordinates)
                )
            else:
                clinic_distances = {}
            
            # Calculate distance for each doctor based on their nearest clinic
            doctors_with_distance = []
            for doctor in doctors:
                min_distance = float('inf')
                nearest_clinic = None
                
                # Check each clinic associated with this doctor
                for clinic, coord in doctor_clinic_mapping.get(doctor, []):
                    if coord in clinic_distances:
                        distance = clinic_distances[coord]
                        if distance < min_distance:
                            min_distance = distance
                            nearest_clinic = clinic
                
                # Add distance to doctor object for template display
                doctor.distance = min_distance if min_distance != float('inf') else None
                doctor.nearest_clinic = nearest_clinic
                
                doctors_with_distance.append((doctor, min_distance if min_distance != float('inf') else 999999))
            
            # Sort by distance (nearest first), then by rating, then by experience
            doctors_with_distance.sort(key=lambda x: (x[1], -getattr(x[0], 'average_rating', 0), -x[0].experience))
            doctors = [doctor for doctor, distance in doctors_with_distance]
            
        except (ValueError, TypeError):
            # If location parsing fails, fall back to default ordering
            doctors = doctors.order_by('-experience', 'username')
    else:
        doctors = doctors.order_by('-experience', 'username')

    departments = Department.objects.all()
    specializations = Specialization.objects.all()
    clinics = Clinic.objects.all()

    from django.conf import settings
    
    context = {
        "doctors": doctors,
        "departments": departments,
        "specializations": specializations,
        "clinics": clinics,
        "user_lat": user_lat,
        "user_lng": user_lng,
        "GOOGLE_MAPS_API_KEY": settings.GOOGLE_MAPS_API_KEY
    }
    
    return render(request, "find_doctors.html", context)

# ---------------------------
# FEEDBACK PAGE
# ---------------------------
def feedback(request):
    """Feedback page showing grouped testimonials by doctor with filters and sorting"""
    # Get filter parameters
    department_id = request.GET.get('department', '')
    clinic_id = request.GET.get('clinic', '')
    sort_by = request.GET.get('sort', 'best')  # best, worst, newest
    
    # Base queryset - only approved doctors with approved reviews
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
            status_supported = cursor.fetchone() is not None
    except Exception:
        status_supported = False
    
    # Get approved doctors with their reviews
    doctors = Doctor.objects.filter(status='approved').select_related('department', 'specialization')
    
    # Apply filters
    if department_id:
        doctors = doctors.filter(department_id=department_id)
    
    if clinic_id:
        doctors = doctors.filter(clinics__id=clinic_id)
    
    # Get reviews for each doctor and calculate averages
    doctor_data = []
    for doctor in doctors:
        if status_supported:
            doctor_reviews = Review.objects.filter(doctor=doctor, status='approved')
        else:
            doctor_reviews = Review.objects.filter(doctor=doctor)
        
        if doctor_reviews.exists():
            avg_overall = doctor_reviews.aggregate(Avg('overall'))['overall__avg'] or 0
            best_review = doctor_reviews.order_by('-overall').first()
            worst_review = doctor_reviews.order_by('overall').first()
            
            # Get the most recent review for newest sorting
            latest_review = doctor_reviews.order_by('-created_at').first()
            
            doctor_data.append({
                'doctor': doctor,
                'avg_overall': round(avg_overall, 1),
                'review_count': doctor_reviews.count(),
                'best_review': best_review,
                'worst_review': worst_review,
                'latest_review': latest_review,
            })
    
    # Apply sorting
    if sort_by == 'worst':
        doctor_data.sort(key=lambda x: x['avg_overall'])
    elif sort_by == 'newest':
        doctor_data.sort(key=lambda x: x['latest_review'].created_at if x['latest_review'] else datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    else:  # best (default)
        doctor_data.sort(key=lambda x: x['avg_overall'], reverse=True)
    
    # Get filter options
    departments = Department.objects.all()
    clinics = Clinic.objects.all()
    
    # Count doctors with reviews (not total doctors)
    unique_doctors_count = len(doctor_data)
    
    context = {
        'doctor_data': doctor_data,
        'departments': departments,
        'clinics': clinics,
        'selected_department': department_id,
        'selected_clinic': clinic_id,
        'selected_sort': sort_by,
        'unique_doctors_count': unique_doctors_count,
    }
    return render(request, 'feedback.html', context)

# ---------------------------
# LOGOUT
# ---------------------------
@never_cache
def logout_view(request):
    try:
        logout(request)
    except Exception:
        pass
    try:
        request.session.flush()
    except Exception:
        pass
    response = redirect("index")
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response

# ---------------------------
# DOCTOR PROFILE
# ---------------------------
def doctor_profile_view(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)
    # Safe filter depending on migration state
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
            status_supported = cursor.fetchone() is not None
    except Exception:
        status_supported = False
    if status_supported:
        reviews = Review.objects.filter(doctor=doctor, status='approved').order_by('-created_at')
    else:
        reviews = Review.objects.filter(doctor=doctor).order_by('-created_at')
    context = {
        'doctor': doctor,
        'reviews': reviews
    }
    return render(request, 'doctor_profile.html', context)

# ---------------------------
# SUBMIT REVIEW
# ---------------------------
@login_required(login_url='patient_login')
def submit_review_view(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)

    # Get patient
    patient = getattr(request.user, "patient_profile", None)
    if not patient:
        pid = request.session.get('user_id')
        if pid:
            try:
                patient = Patient.objects.get(id=pid)
            except Patient.DoesNotExist:
                patient = None

    if not patient:
        messages.error(request, "You must be logged in as a patient to leave a review.")
        return redirect(f"{request.build_absolute_uri('/login/').rstrip('/')}/?next={request.path}")

    # Prevent duplicate reviews (pending/approved both block when supported)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
            status_supported = cursor.fetchone() is not None
    except Exception:
        status_supported = False

    if status_supported:
        existing_review = Review.objects.filter(doctor=doctor, patient=patient).order_by('-created_at').first()
        if existing_review and existing_review.status != 'rejected':
            if existing_review.status == 'pending':
                messages.info(request, "Your previous review for this doctor is pending verification. You'll be notified once approved.")
            else:
                messages.warning(request, "You have already reviewed this doctor. You cannot submit multiple reviews.")
            return redirect('doctor_profile', doctor_id=doctor.id)
    else:
        if Review.objects.filter(doctor=doctor, patient=patient).exists():
            messages.warning(request, "You have already reviewed this doctor. You cannot submit multiple reviews.")
            return redirect('doctor_profile', doctor_id=doctor.id)

    if request.method == 'POST':
        kwargs = dict(
            doctor=doctor,
            patient=patient,
            bedside_manner=request.POST.get('bedsidemanner', 0),
            wait_time=request.POST.get('waittime', 0),
            overall=request.POST.get('overall', 0),
            experience_text=request.POST.get('experience_text', ''),
            testimonial=request.POST.get('testimonial', ''),
            prescription_proof=request.FILES.get('prescription_proof'),
            reason_text=request.POST.get('reason_text', ''),
            is_anonymous=request.POST.get('anonymous') == 'on'
        )
        if status_supported:
            kwargs['status'] = 'pending'
        Review.objects.create(**kwargs)
        messages.success(request, "Thank you! Your review has been submitted for verification.")
        return redirect('doctor_profile', doctor_id=doctor.id)

    # GET: render review form
    return render(request, 'submit_review.html', {
        'doctor': doctor,
        'doctor_id': doctor_id,
        'doctor_name': doctor.username,
        'department': doctor.department,
        'rating_categories': ["Bedside Manner", "Wait Time", "Overall"],
    })

########################
# Review Admin (moderation)
########################
def review_admin_login(request):
    if request.session.get('is_review_admin'):
        return redirect('review_admin_pending')
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # Use database-driven authentication with .env fallback
        from .admin_auth import authenticate_admin_user
        redirect_url = authenticate_admin_user(request, username, password, 'review_admin', 'review_admin_pending')
        if redirect_url:
            return redirect(redirect_url)
    return render(request, 'review_admin/login.html')

def review_admin_logout(request):
    from .admin_auth import logout_admin_user
    logout_admin_user(request, 'review_admin')
    messages.success(request, 'Logged out successfully!')
    return redirect('review_admin_login')

def review_admin_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.session.get('is_review_admin'):
            messages.error(request, 'Please login as Review Admin.')
            return redirect('review_admin_login')
        return view_func(request, *args, **kwargs)
    return wrapper

@review_admin_required
def review_admin_pending(request):
    # If status column missing, show instruction instead of error
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
            status_supported = cursor.fetchone() is not None
    except Exception:
        status_supported = False
    if not status_supported:
        messages.error(request, 'Review moderation is not enabled yet. Please run migrations to add status column.')
        return redirect('review_admin_login')
    
    # Get pending doctor reviews
    pending_doctor_reviews = Review.objects.filter(status='pending').select_related('doctor', 'patient').order_by('-created_at')
    
    # Get pending clinic reviews
    from clinic_app.models import ClinicReview
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `clinic_app_clinicreview` LIKE 'status'")
            clinic_status_supported = cursor.fetchone() is not None
    except Exception:
        clinic_status_supported = False
    
    pending_clinic_reviews = []
    if clinic_status_supported:
        pending_clinic_reviews = ClinicReview.objects.filter(status='pending').select_related('clinic', 'patient').order_by('-created_at')
    
    return render(request, 'review_admin/pending.html', { 
        'doctor_reviews': pending_doctor_reviews,
        'clinic_reviews': pending_clinic_reviews,
        'clinic_status_supported': clinic_status_supported
    })

@review_admin_required
def review_admin_approve(request, review_id):
    # Guard if migrations not applied
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
            status_supported = cursor.fetchone() is not None
    except Exception:
        status_supported = False
    if not status_supported:
        messages.error(request, 'Review moderation is not enabled yet. Please run migrations to add status column.')
        return redirect('review_admin_login')
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        review.status = 'approved'
        review.save()
        messages.success(request, 'Review approved.')
    return redirect('review_admin_pending')

@review_admin_required
def review_admin_reject(request, review_id):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
            status_supported = cursor.fetchone() is not None
    except Exception:
        status_supported = False
    if not status_supported:
        messages.error(request, 'Review moderation is not enabled yet. Please run migrations to add status column.')
        return redirect('review_admin_login')
    if request.method == 'POST':
        review = get_object_or_404(Review, id=review_id)
        review.status = 'rejected'
        review.save()
        messages.success(request, 'Review rejected.')
    return redirect('review_admin_pending')

@review_admin_required
def clinic_review_admin_approve(request, review_id):
    """Approve a clinic review"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `clinic_app_clinicreview` LIKE 'status'")
            clinic_status_supported = cursor.fetchone() is not None
    except Exception:
        clinic_status_supported = False
    
    if not clinic_status_supported:
        messages.error(request, 'Clinic review moderation is not enabled yet. Please run migrations to add status column.')
        return redirect('review_admin_pending')
    
    if request.method == 'POST':
        from clinic_app.models import ClinicReview
        review = get_object_or_404(ClinicReview, id=review_id)
        review.status = 'approved'
        review.save()
        messages.success(request, 'Clinic review approved.')
    return redirect('review_admin_pending')

@review_admin_required
def clinic_review_admin_reject(request, review_id):
    """Reject a clinic review"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `clinic_app_clinicreview` LIKE 'status'")
            clinic_status_supported = cursor.fetchone() is not None
    except Exception:
        clinic_status_supported = False
    
    if not clinic_status_supported:
        messages.error(request, 'Clinic review moderation is not enabled yet. Please run migrations to add status column.')
        return redirect('review_admin_pending')
    
    if request.method == 'POST':
        from clinic_app.models import ClinicReview
        review = get_object_or_404(ClinicReview, id=review_id)
        review.status = 'rejected'
        review.save()
        messages.success(request, 'Clinic review rejected.')
    return redirect('review_admin_pending')

    return render(request, 'submit_review.html', {
        'doctor': doctor,
        'doctor_id': doctor_id,
        'doctor_name': doctor.username,
        'department': doctor.department,
        'rating_categories': ["Bedside Manner", "Wait Time", "Overall"],
    })

# ---------------------------
# DOCTOR DASHBOARD
# ---------------------------
@never_cache
@login_required(login_url='doctor_login')
def doctor_dashboard(request):
    # Ensure the logged in user is a doctor
    doctor = getattr(request.user, "doctor_profile", None)

    # fallback from session
    if not doctor:
        did = request.session.get("user_id")
        if did:
            try:
                doctor = Doctor.objects.get(id=did)
            except Doctor.DoesNotExist:
                doctor = None

    if not doctor:
        messages.error(request, "You must be logged in as a doctor to access dashboard.")
        return redirect('login_selection')

    # Get today's schedule
    today_schedule = Schedule.objects.filter(
        doctor=doctor,
        day=datetime.today().strftime("%A")
    )

    # Get appointments for this doctor
    appointments = Appointment.objects.filter(doctor=doctor)
    patients = Patient.objects.filter(appointment__doctor=doctor).distinct()
    reviews = Review.objects.filter(doctor=doctor)
    clinics = doctor.clinics.all()

    context = {
        "doctor": doctor,
        "today_schedule": today_schedule,
        "appointments": appointments,
        "patients": patients,
        "reviews": reviews,
        "clinics": clinics,
    }
    return render(request, "admin_doctor/doctor_dashboard.html", context)

# ---------------------------
# BOOKING VIEWS
# ---------------------------
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.db import transaction
import json
from datetime import datetime, timedelta
from io import BytesIO
import os
from django.conf import settings

# PDF Generation Imports
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors

@login_required(login_url='patient_login')
def book_appointment(request, doctor_id):
    """Main booking view"""
    doctor = get_object_or_404(Doctor, id=doctor_id)
    patient = getattr(request.user, "patient_profile", None)
    
    if not patient:
        messages.error(request, "You need to be logged in as a patient to book an appointment.")
        return redirect('login_selection')
    
    context = {
        'doctor': doctor,
        'patient': patient,
    }
    return render(request, 'booking/booking_page.html', context)

def get_available_dates(request, doctor_id):
    """Get all available dates for a doctor across all clinics"""
    try:
        doctor = get_object_or_404(Doctor, id=doctor_id)
        
        # Get all schedules for this doctor
        schedules = Schedule.objects.filter(doctor=doctor)
        
        if not schedules.exists():
            return JsonResponse({'success': False, 'error': 'No schedules found for this doctor'})
        
        # Generate available dates for next 30 days
        available_dates = []
        today = timezone.now().date()
        
        for i in range(1, 31):
            current_date = today + timedelta(days=i)
            day_name = current_date.strftime('%A')
            
            # Check if doctor has any schedule for this day
            day_schedules = schedules.filter(day=day_name)
            if day_schedules.exists():
                available_dates.append(current_date.isoformat())
        
        return JsonResponse({'success': True, 'available_dates': available_dates})
    
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

def get_available_clinics_times(request, doctor_id, selected_date):
    """Get available clinics and their time slots for a specific date"""
    try:
        doctor = get_object_or_404(Doctor, id=doctor_id)
        appointment_date = datetime.strptime(selected_date, '%Y-%m-%d').date()
        day_name = appointment_date.strftime('%A')
        
        # Get schedules for this day
        schedules = Schedule.objects.filter(doctor=doctor, day=day_name)
        
        clinics_data = []
        for schedule in schedules:
            clinic = schedule.clinic
            
            # Generate available time slots for this clinic based on doctor's schedule
            available_times = []
            start_time = schedule.start_time
            end_time = schedule.end_time
            slot_duration = schedule.slot_duration
            
            # Create time slots based on doctor's actual schedule
            current_time = datetime.combine(appointment_date, start_time)
            end_datetime = datetime.combine(appointment_date, end_time)
            
            while current_time + timedelta(minutes=slot_duration) <= end_datetime:
                time_slot = current_time.time()
                time_slot_str = time_slot.strftime('%H:%M')
                
                # Check if slot is available (not booked)
                existing_appointment = Appointment.objects.filter(
                    doctor=doctor,
                    clinic=clinic,
                    appointment_date=appointment_date,
                    appointment_time=time_slot_str,
                    status__in=['pending', 'confirmed']
                ).exists()
                
                if not existing_appointment:
                    available_times.append(time_slot_str)
                
                current_time += timedelta(minutes=slot_duration)
            
            # Only include clinic if it has available time slots
            if available_times:
                clinics_data.append({
                    'clinic_id': clinic.id,
                    'clinic_name': clinic.name,
                    'clinic_address': clinic.address,
                    'start_time': schedule.start_time.strftime('%H:%M'),
                    'end_time': schedule.end_time.strftime('%H:%M'),
                    'slot_duration': schedule.slot_duration,
                    'available_times': available_times
                })
        
        return JsonResponse({'success': True, 'clinics': clinics_data})
    
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required(login_url='patient_login')
@transaction.atomic
def confirm_booking(request):
    """Confirm and create appointment"""
    if request.method == 'POST':
        try:
            patient = getattr(request.user, "patient_profile", None)
            if not patient:
                return JsonResponse({'success': False, 'error': 'Patient not found'})
            
            data = json.loads(request.body)
            
            doctor_id = data.get('doctor_id')
            clinic_id = data.get('clinic_id')
            appointment_date = data.get('appointment_date')
            appointment_time = data.get('appointment_time')
            symptoms = data.get('symptoms', '')
            notes = data.get('notes', '')
            payment_method = data.get('payment_method', 'cash')
            discount_id = data.get('discount_id')
            coupon_id = data.get('coupon_id')
            
            doctor = get_object_or_404(Doctor, id=doctor_id)
            clinic = get_object_or_404(Clinic, id=clinic_id)
            
            # Parse dates and times
            date_obj = datetime.strptime(appointment_date, '%Y-%m-%d').date()
            time_obj = datetime.strptime(appointment_time, '%H:%M').time()
            
            # Get the schedule for validation
            day_name = date_obj.strftime('%A')
            schedule = Schedule.objects.filter(
                doctor=doctor,
                clinic=clinic,
                day=day_name
            ).first()
            
            if not schedule:
                return JsonResponse({'success': False, 'error': 'Doctor is not available at this clinic on the selected date'})
            
            # Validate if the selected time is within doctor's schedule
            if time_obj < schedule.start_time or time_obj >= schedule.end_time:
                return JsonResponse({'success': False, 'error': 'Selected time is outside doctor\'s visiting hours'})
            
            # Check if slot is still available
            existing_appointment = Appointment.objects.filter(
                doctor=doctor,
                clinic=clinic,
                appointment_date=date_obj,
                appointment_time=appointment_time,
                status__in=['pending', 'confirmed']
            ).exists()
            
            if existing_appointment:
                return JsonResponse({'success': False, 'error': 'This time slot is no longer available'})
            
            # Get discount and coupon objects if provided
            discount_applied = None
            coupon_applied = None
            
            if discount_id:
                try:
                    discount_applied = DiscountBar.objects.get(id=discount_id, is_active=True)
                except DiscountBar.DoesNotExist:
                    pass
            
            if coupon_id:
                try:
                    coupon_applied = Coupon.objects.get(id=coupon_id, is_active=True)
                except Coupon.DoesNotExist:
                    pass
            
            # Create appointment
            appointment = Appointment.objects.create(
                patient=patient,
                doctor=doctor,
                clinic=clinic,
                appointment_date=date_obj,
                appointment_time=appointment_time,
                symptoms=symptoms,
                notes=notes,
                consultation_fee=doctor.fees,
                payment_method=payment_method,
                status='confirmed' if payment_method == 'cash' else 'pending',
                payment_status='paid' if payment_method != 'cash' else 'pending',
                discount_applied=discount_applied,
                coupon_applied=coupon_applied
            )
            
            return JsonResponse({
                'success': True, 
                'appointment_id': appointment.id,
                'message': 'Appointment booked successfully!'
            })
            
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})

@login_required(login_url='patient_login')
def booking_success(request, appointment_id):
    """Show booking success page"""
    appointment = get_object_or_404(Appointment, id=appointment_id)
    
    # Verify that the current user owns this appointment
    if (not hasattr(request.user, 'patient_profile') or 
        request.user.patient_profile != appointment.patient):
        messages.error(request, "You don't have permission to view this appointment.")
        return redirect('index')
    
    context = {
        'appointment': appointment,
    }
    return render(request, 'booking/booking_success.html', context)

@login_required(login_url='patient_login')
def generate_appointment_pdf(request, appointment_id):
    """Generate a professional Booking Confirmation Slip with MediBook theme"""
    try:
        # Handle string appointment IDs like "APT-25-000001"
        try:
            appointment = Appointment.objects.get(id=appointment_id)
        except Appointment.DoesNotExist:
            # If string ID contains hyphens, try to find by the numeric part
            if isinstance(appointment_id, str) and '-' in appointment_id:
                # Extract numeric part (last part after hyphens)
                numeric_part = appointment_id.split('-')[-1]
                appointment = Appointment.objects.get(id=numeric_part)
            else:
                raise Appointment.DoesNotExist
        
        # Verify that the current user owns this appointment
        patient = getattr(request.user, "patient_profile", None)
        if (not patient or patient != appointment.patient):
            messages.error(request, "You don't have permission to view this appointment.")
            return redirect('index')
        
        # Create a file-like buffer to receive PDF data
        buffer = BytesIO()
        
        # Create the PDF object with proper margins
        doc = SimpleDocTemplate(buffer, pagesize=A4, 
                              topMargin=0.4*inch, bottomMargin=0.4*inch,
                              leftMargin=0.5*inch, rightMargin=0.5*inch)
        
        # Container for elements
        elements = []
        
        # MediBook Professional Styles
        styles = getSampleStyleSheet()
        
        # Main Title Style
        title_style = ParagraphStyle(
            'MediBookTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1E40AF'),
            spaceAfter=20,
            alignment=1,
            fontName='Helvetica-Bold'
        )
        
        # Subtitle Style
        subtitle_style = ParagraphStyle(
            'MediBookSubtitle',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=colors.HexColor('#64748B'),
            spaceAfter=25,
            alignment=1,
            fontName='Helvetica'
        )
        
        # Section Header Style
        section_style = ParagraphStyle(
            'MediBookSection',
            parent=styles['Heading3'],
            fontSize=14,
            textColor=colors.HexColor('#1E293B'),
            spaceAfter=10,
            spaceBefore=15,
            fontName='Helvetica-Bold'
        )
        
        # Data Label Style
        label_style = ParagraphStyle(
            'MediBookLabel',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#475569'),
            fontName='Helvetica-Bold'
        )
        
        # Data Value Style
        value_style = ParagraphStyle(
            'MediBookValue',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#1E293B'),
            fontName='Helvetica'
        )
        
        # Small Text Style
        small_style = ParagraphStyle(
            'MediBookSmall',
            parent=styles['Normal'],
            fontSize=8,
            textColor=colors.HexColor('#64748B'),
            fontName='Helvetica'
        )
        
        # Header Section with MediBook Branding
        header_data = [
            [Paragraph("MEDIBOOK", title_style), ""],
            [Paragraph("Booking Confirmation Slip", subtitle_style), ""]
        ]
        
        header_table = Table(header_data, colWidths=[6*inch, 0*inch])
        header_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), colors.HexColor('#EFF6FF')),
            ('BACKGROUND', (1, 0), (1, 0), colors.HexColor('#EFF6FF')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E40AF')),
            ('ALIGN', (0, 0), (0, 0), 'CENTER'),
            ('ALIGN', (1, 0), (1, 0), 'CENTER'),
            ('FONTSIZE', (0, 0), (-1, -1), 24),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0, colors.white)
        ]))
        
        elements.append(header_table)
        elements.append(Spacer(1, 15))
        
        # Booking Reference and QR Code
        booking_ref_data = [
            [Paragraph("Booking Reference", label_style), 
             Paragraph(f"MB-{appointment.id}", value_style),
             Paragraph("Generated", label_style),
             Paragraph(datetime.now().strftime("%B %d, %Y at %I:%M %p"), value_style)]
        ]
        
        booking_ref_table = Table(booking_ref_data, colWidths=[1.2*inch, 1.8*inch, 1*inch, 1.5*inch])
        booking_ref_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F8FAFC')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#F8FAFC')),
            ('BACKGROUND', (3, 0), (3, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('ALIGN', (2, 0), (2, -1), 'LEFT'),
            ('ALIGN', (3, 0), (3, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
            ('FONTNAME', (3, 0), (3, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(booking_ref_table)
        elements.append(Spacer(1, 20))
        
        # Patient and Appointment Details
        patient_header = Paragraph("PATIENT & APPOINTMENT DETAILS", section_style)
        elements.append(patient_header)
        
        patient_data = [
            [Paragraph("Patient Name", label_style), Paragraph(appointment.patient.username, value_style)],
            [Paragraph("Appointment Date", label_style), Paragraph(appointment.appointment_date.strftime("%B %d, %Y"), value_style)],
            [Paragraph("Appointment Time", label_style), Paragraph(str(appointment.appointment_time), value_style)],
            [Paragraph("Status", label_style), Paragraph(appointment.status.title(), value_style)]
        ]
        
        patient_table = Table(patient_data, colWidths=[2*inch, 4*inch])
        patient_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#EFF6FF')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(patient_table)
        elements.append(Spacer(1, 15))
        
        # Doctor Information
        doctor_header = Paragraph("DOCTOR INFORMATION", section_style)
        elements.append(doctor_header)
        
        doctor_data = [
            [Paragraph("Doctor Name", label_style), Paragraph(f'Dr. {appointment.doctor.username}', value_style)],
            [Paragraph("Specialization", label_style), Paragraph(appointment.doctor.specialization.name, value_style)],
            [Paragraph("Department", label_style), Paragraph(appointment.doctor.department.name, value_style)],
            [Paragraph("Qualification", label_style), Paragraph(appointment.doctor.qualification, value_style)],
            [Paragraph("Experience", label_style), Paragraph(f'{appointment.doctor.experience} years', value_style)],
            [Paragraph("Contact", label_style), Paragraph(appointment.doctor.phone, value_style)]
        ]
        
        doctor_table = Table(doctor_data, colWidths=[2*inch, 4*inch])
        doctor_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F0FDF4')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(doctor_table)
        elements.append(Spacer(1, 15))
        
        # Clinic Information
        clinic_header = Paragraph("CLINIC INFORMATION", section_style)
        elements.append(clinic_header)
        
        clinic_data = [
            [Paragraph("Clinic Name", label_style), Paragraph(appointment.clinic.name, value_style)],
            [Paragraph("Address", label_style), Paragraph(appointment.clinic.address, value_style)],
            [Paragraph("Contact", label_style), Paragraph(appointment.clinic.contact_number, value_style)]
        ]
        
        clinic_table = Table(clinic_data, colWidths=[2*inch, 4*inch])
        clinic_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#FEF3C7')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(clinic_table)
        elements.append(Spacer(1, 15))
        
        # Payment Information
        payment_header = Paragraph("PAYMENT INFORMATION", section_style)
        elements.append(payment_header)
        
        payment_data = [
            [Paragraph("Consultation Fee", label_style), Paragraph(f'₹{appointment.consultation_fee}', value_style)],
            [Paragraph("Booking Fee", label_style), Paragraph(f'₹{appointment.booking_fee}', value_style)],
            [Paragraph("Total Amount", label_style), Paragraph(f'₹{appointment.total_amount}', value_style)]
        ]
        
        # Add discount information if applicable
        if appointment.discount_applied:
            payment_data.append([Paragraph("Discount Applied", label_style), Paragraph(appointment.discount_applied.display_text, value_style)])
        if appointment.coupon_applied:
            payment_data.append([Paragraph("Coupon Applied", label_style), Paragraph(f"{appointment.coupon_applied.title} - {appointment.coupon_applied.display_discount}", value_style)])
        if appointment.discount_amount > 0:
            payment_data.append([Paragraph("Discount Amount", label_style), Paragraph(f'₹{appointment.discount_amount}', value_style)])
            payment_data.append([Paragraph("Final Amount", label_style), Paragraph(f'₹{appointment.final_amount}', value_style)])
        else:
            payment_data.append([Paragraph("Final Amount", label_style), Paragraph(f'₹{appointment.total_amount}', value_style)])
        
        payment_data.extend([
            [Paragraph("Payment Method", label_style), Paragraph(appointment.payment_method.title() if appointment.payment_method else 'Not specified', value_style)],
            [Paragraph("Payment Status", label_style), Paragraph(appointment.payment_status.title(), value_style)]
        ])
        
        payment_table = Table(payment_data, colWidths=[2*inch, 4*inch])
        payment_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#FEF2F2')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(payment_table)
        elements.append(Spacer(1, 20))
        
        # QR Code Section
        qr_section_data = [
            [Paragraph("Booking QR Code", section_style), ""],
            ["", ""]
        ]
        
        # Create QR Code with booking details including discount/coupon info
        qr_data = f"MediBook Booking\nID: MB-{appointment.id}\nPatient: {appointment.patient.username}\nDoctor: Dr. {appointment.doctor.username}\nDate: {appointment.appointment_date}\nTime: {appointment.appointment_time}\nClinic: {appointment.clinic.name}"
        
        # Add discount/coupon information to QR code
        if appointment.discount_applied:
            qr_data += f"\nDiscount: {appointment.discount_applied.display_text}"
        if appointment.coupon_applied:
            qr_data += f"\nCoupon: {appointment.coupon_applied.title} - {appointment.coupon_applied.display_discount}"
        if appointment.discount_amount > 0:
            qr_data += f"\nDiscount Amount: ₹{appointment.discount_amount}\nFinal Amount: ₹{appointment.final_amount}"
        
        qr_widget = QrCodeWidget(qr_data)
        qr_drawing = Drawing(1.5*inch, 1.5*inch)
        qr_drawing.add(qr_widget)
        
        # Add QR code to the table
        qr_table = Table([
            [Paragraph("Scan this QR code for booking details", small_style), qr_drawing]
        ], colWidths=[3*inch, 1.5*inch])
        
        qr_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (0, 0), 'LEFT'),
            ('ALIGN', (1, 0), (1, 0), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0, colors.white)
        ]))
        
        elements.append(qr_table)
        elements.append(Spacer(1, 20))
        
        # Important Instructions
        instructions_header = Paragraph("IMPORTANT INSTRUCTIONS", section_style)
        elements.append(instructions_header)
        
        instructions = [
            "• Please arrive 15 minutes before your scheduled appointment time",
            "• Carry a valid ID proof and any previous medical reports",
            "• Bring this confirmation slip or show the QR code at the clinic"
        ]
        
        if appointment.discount_amount > 0:
            instructions.append("• Show this slip at the clinic to avail your discount")
        
        instructions.extend([
            "• For cancellations, inform at least 24 hours in advance",
            "• Contact the clinic directly for rescheduling requests",
            "• Emergency contact: +91-9954325639"
        ])
        
        for instruction in instructions:
            elements.append(Paragraph(instruction, small_style))
            elements.append(Spacer(1, 3))
        
        elements.append(Spacer(1, 15))
        
        # Footer
        footer_text = "This is an official document issued by MediBook. No signature required."
        footer = Paragraph(footer_text, ParagraphStyle(
            'MediBookFooter',
            parent=styles['Normal'],
            fontSize=8,
            textColor=colors.HexColor('#64748B'),
            alignment=1,
            fontName='Helvetica'
        ))
        elements.append(footer)
        
        # Build PDF
        doc.build(elements)
        
        # File response
        buffer.seek(0)
        response = HttpResponse(buffer, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="MediBook_Confirmation_MB-{appointment.id}.pdf"'
        
        return response
        
    except Appointment.DoesNotExist:
        messages.error(request, "Appointment not found.")
        return redirect('patient_dashboard')
    except Exception as e:
        messages.error(request, f"Error generating PDF: {str(e)}")
        return redirect('patient_dashboard')

@login_required(login_url='patient_login')
def generate_clinic_verification_pdf(request, appointment_id):
    """Generate a professional Clinic Verification Slip with MediBook theme"""
    try:
        # Handle string appointment IDs like "APT-25-000001"
        try:
            appointment = Appointment.objects.get(id=appointment_id)
        except Appointment.DoesNotExist:
            # If string ID contains hyphens, try to find by the numeric part
            if isinstance(appointment_id, str) and '-' in appointment_id:
                # Extract numeric part (last part after hyphens)
                numeric_part = appointment_id.split('-')[-1]
                appointment = Appointment.objects.get(id=numeric_part)
            else:
                raise Appointment.DoesNotExist
        
        # Verify that the current user owns this appointment
        patient = getattr(request.user, "patient_profile", None)
        if (not patient or patient != appointment.patient):
            messages.error(request, "You don't have permission to view this appointment.")
            return redirect('index')
        
        # Create a file-like buffer to receive PDF data
        buffer = BytesIO()
        
        # Create the PDF object with proper margins
        doc = SimpleDocTemplate(buffer, pagesize=A4, 
                              topMargin=0.4*inch, bottomMargin=0.4*inch,
                              leftMargin=0.5*inch, rightMargin=0.5*inch)
        
        # Container for elements
        elements = []
        
        # MediBook Professional Styles
        styles = getSampleStyleSheet()
        
        # Main Title Style
        title_style = ParagraphStyle(
            'MediBookTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1E40AF'),
            spaceAfter=20,
            alignment=1,
            fontName='Helvetica-Bold'
        )
        
        # Subtitle Style
        subtitle_style = ParagraphStyle(
            'MediBookSubtitle',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=colors.HexColor('#64748B'),
            spaceAfter=25,
            alignment=1,
            fontName='Helvetica'
        )
        
        # Section Header Style
        section_style = ParagraphStyle(
            'MediBookSection',
            parent=styles['Heading3'],
            fontSize=14,
            textColor=colors.HexColor('#1E293B'),
            spaceAfter=10,
            spaceBefore=15,
            fontName='Helvetica-Bold'
        )
        
        # Data Label Style
        label_style = ParagraphStyle(
            'MediBookLabel',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#475569'),
            fontName='Helvetica-Bold'
        )
        
        # Data Value Style
        value_style = ParagraphStyle(
            'MediBookValue',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#1E293B'),
            fontName='Helvetica'
        )
        
        # Small Text Style
        small_style = ParagraphStyle(
            'MediBookSmall',
            parent=styles['Normal'],
            fontSize=8,
            textColor=colors.HexColor('#64748B'),
            fontName='Helvetica'
        )
        
        # Header Section with MediBook Branding
        header_data = [
            [Paragraph("MEDIBOOK", title_style), ""],
            [Paragraph("Clinic Verification Slip", subtitle_style), ""]
        ]
        
        header_table = Table(header_data, colWidths=[6*inch, 0*inch])
        header_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), colors.HexColor('#EFF6FF')),
            ('BACKGROUND', (1, 0), (1, 0), colors.HexColor('#EFF6FF')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E40AF')),
            ('ALIGN', (0, 0), (0, 0), 'CENTER'),
            ('ALIGN', (1, 0), (1, 0), 'CENTER'),
            ('FONTSIZE', (0, 0), (-1, -1), 24),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0, colors.white)
        ]))
        
        elements.append(header_table)
        elements.append(Spacer(1, 15))
        
        # Booking Reference and Generation Info
        booking_ref_data = [
            [Paragraph("Booking ID", label_style), 
             Paragraph(f"MB-{appointment.id}", value_style),
             Paragraph("Generated", label_style),
             Paragraph(datetime.now().strftime("%B %d, %Y at %I:%M %p"), value_style)]
        ]
        
        booking_ref_table = Table(booking_ref_data, colWidths=[1.2*inch, 1.8*inch, 1*inch, 1.5*inch])
        booking_ref_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F8FAFC')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#F8FAFC')),
            ('BACKGROUND', (3, 0), (3, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('ALIGN', (2, 0), (2, -1), 'LEFT'),
            ('ALIGN', (3, 0), (3, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
            ('FONTNAME', (3, 0), (3, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(booking_ref_table)
        elements.append(Spacer(1, 20))
        
        # Patient Details
        patient_header = Paragraph("PATIENT DETAILS", section_style)
        elements.append(patient_header)
        
        patient_data = [
            [Paragraph("Full Name", label_style), Paragraph(appointment.patient.username, value_style)],
            [Paragraph("Appointment Date", label_style), Paragraph(appointment.appointment_date.strftime("%B %d, %Y"), value_style)],
            [Paragraph("Appointment Time", label_style), Paragraph(str(appointment.appointment_time), value_style)],
            [Paragraph("Booking Status", label_style), Paragraph(appointment.status.title(), value_style)]
        ]
        
        patient_table = Table(patient_data, colWidths=[2*inch, 4*inch])
        patient_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#EFF6FF')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(patient_table)
        elements.append(Spacer(1, 15))
        
        # Doctor Information
        doctor_header = Paragraph("DOCTOR INFORMATION", section_style)
        elements.append(doctor_header)
        
        doctor_data = [
            [Paragraph("Doctor Name", label_style), Paragraph(f'Dr. {appointment.doctor.username}', value_style)],
            [Paragraph("Specialization", label_style), Paragraph(appointment.doctor.specialization.name, value_style)],
            [Paragraph("Department", label_style), Paragraph(appointment.doctor.department.name, value_style)],
            [Paragraph("Qualification", label_style), Paragraph(appointment.doctor.qualification, value_style)],
            [Paragraph("Experience", label_style), Paragraph(f'{appointment.doctor.experience} years', value_style)],
            [Paragraph("Contact", label_style), Paragraph(appointment.doctor.phone, value_style)]
        ]
        
        doctor_table = Table(doctor_data, colWidths=[2*inch, 4*inch])
        doctor_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F0FDF4')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(doctor_table)
        elements.append(Spacer(1, 15))
        
        # Clinic Information with Location
        clinic_header = Paragraph("CLINIC INFORMATION & LOCATION", section_style)
        elements.append(clinic_header)
        
        # Generate Google Maps link if coordinates are available
        maps_link = ""
        if appointment.clinic.latitude and appointment.clinic.longitude:
            maps_link = f"https://maps.google.com/?q={appointment.clinic.latitude},{appointment.clinic.longitude}"
        else:
            # Fallback to address-based search
            address_encoded = appointment.clinic.address.replace(' ', '+')
            maps_link = f"https://maps.google.com/?q={address_encoded}"
        
        clinic_data = [
            [Paragraph("Clinic Name", label_style), Paragraph(appointment.clinic.name, value_style)],
            [Paragraph("Address", label_style), Paragraph(appointment.clinic.address, value_style)],
            [Paragraph("Contact", label_style), Paragraph(appointment.clinic.contact_number, value_style)],
            [Paragraph("Location", label_style), Paragraph("See QR Code for Directions", value_style)]
        ]
        
        clinic_table = Table(clinic_data, colWidths=[2*inch, 4*inch])
        clinic_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#FEF3C7')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(clinic_table)
        elements.append(Spacer(1, 20))
        
        # QR Codes Section
        qr_header = Paragraph("VERIFICATION QR CODES", section_style)
        elements.append(qr_header)
        
        # Create QR Code 1: Booking Details with discount/coupon info
        qr_data_booking = f"MediBook Verification\nBooking ID: MB-{appointment.id}\nPatient: {appointment.patient.username}\nDoctor: Dr. {appointment.doctor.username}\nDate: {appointment.appointment_date}\nTime: {appointment.appointment_time}\nClinic: {appointment.clinic.name}\nStatus: {appointment.status.title()}"
        
        # Add discount/coupon information to QR code
        if appointment.discount_applied:
            qr_data_booking += f"\nDiscount: {appointment.discount_applied.display_text}"
        if appointment.coupon_applied:
            qr_data_booking += f"\nCoupon: {appointment.coupon_applied.title} - {appointment.coupon_applied.display_discount}"
        if appointment.discount_amount > 0:
            qr_data_booking += f"\nDiscount Amount: ₹{appointment.discount_amount}\nFinal Amount: ₹{appointment.final_amount}"
        
        qr_widget_booking = QrCodeWidget(qr_data_booking)
        qr_drawing_booking = Drawing(1.2*inch, 1.2*inch)
        qr_drawing_booking.add(qr_widget_booking)
        
        # Create QR Code 2: Google Maps Location
        qr_widget_maps = QrCodeWidget(maps_link)
        qr_drawing_maps = Drawing(1.2*inch, 1.2*inch)
        qr_drawing_maps.add(qr_widget_maps)
        
        # QR Codes Table
        qr_table = Table([
            [Paragraph("Booking Verification", small_style), qr_drawing_booking, 
             Paragraph("Clinic Location", small_style), qr_drawing_maps]
        ], colWidths=[1.5*inch, 1.2*inch, 1.5*inch, 1.2*inch])
        
        qr_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (0, 0), 'CENTER'),
            ('ALIGN', (1, 0), (1, 0), 'CENTER'),
            ('ALIGN', (2, 0), (2, 0), 'CENTER'),
            ('ALIGN', (3, 0), (3, 0), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0, colors.white)
        ]))
        
        elements.append(qr_table)
        elements.append(Spacer(1, 15))
        
        # Map Information
        map_info_header = Paragraph("LOCATION INFORMATION", section_style)
        elements.append(map_info_header)
        
        map_info_data = [
            [Paragraph("Clinic Address", label_style), Paragraph(appointment.clinic.address, value_style)],
            [Paragraph("Coordinates", label_style), 
             Paragraph(f"Lat: {appointment.clinic.latitude}, Lng: {appointment.clinic.longitude}" if appointment.clinic.latitude else "Not available", value_style)],
            [Paragraph("Directions", label_style), Paragraph("Scan the location QR code above for Google Maps directions", value_style)]
        ]
        
        map_info_table = Table(map_info_data, colWidths=[2*inch, 4*inch])
        map_info_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F0F9FF')),
            ('BACKGROUND', (1, 0), (1, -1), colors.white),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0'))
        ]))
        
        elements.append(map_info_table)
        elements.append(Spacer(1, 20))
        
        # Verification Instructions
        instructions_header = Paragraph("CLINIC VERIFICATION INSTRUCTIONS", section_style)
        elements.append(instructions_header)
        
        instructions = [
            "• Present this slip to clinic staff for verification",
            "• Clinic staff will scan the booking QR code to verify your appointment",
            "• Use the location QR code to navigate to the clinic",
            "• Arrive 15 minutes before your scheduled appointment time",
            "• Carry a valid ID proof for verification",
            "• Contact clinic directly for any queries: " + appointment.clinic.contact_number
        ]
        
        for instruction in instructions:
            elements.append(Paragraph(instruction, small_style))
            elements.append(Spacer(1, 3))
        
        elements.append(Spacer(1, 15))
        
        # Footer
        footer_text = "This is an official verification document issued by MediBook for clinic use."
        footer = Paragraph(footer_text, ParagraphStyle(
            'MediBookFooter',
            parent=styles['Normal'],
            fontSize=8,
            textColor=colors.HexColor('#64748B'),
            alignment=1,
            fontName='Helvetica'
        ))
        elements.append(footer)
        
        # Build PDF
        doc.build(elements)
        
        # File response
        buffer.seek(0)
        response = HttpResponse(buffer, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="MediBook_Verification_MB-{appointment.id}.pdf"'
        
        return response
        
    except Appointment.DoesNotExist:
        messages.error(request, "Appointment not found.")
        return redirect('patient_dashboard')
    except Exception as e:
        messages.error(request, f"Error generating PDF: {str(e)}")
        return redirect('patient_dashboard')
    
def manager_login(request):
    """Manager login view"""
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # Use database-driven authentication with .env fallback
        from .admin_auth import authenticate_admin_user
        redirect_url = authenticate_admin_user(request, username, password, 'manager', 'manager_dashboard')
        if redirect_url:
            return redirect(redirect_url)
    
    return render(request, 'manager_login.html')

@login_required(login_url='manager_login')
def manager_dashboard(request):
    """Manager dashboard"""
    from .admin_auth import check_admin_permission
    if not check_admin_permission(request, 'manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    
    # Get basic stats
    total_doctors = Doctor.objects.count()
    total_patients = Patient.objects.count()
    total_appointments = Appointment.objects.count()
    pending_doctors = Doctor.objects.filter(status='pending').count()
    
    context = {
        'total_doctors': total_doctors,
        'total_patients': total_patients,
        'total_appointments': total_appointments,
        'pending_doctors': pending_doctors,
    }
    return render(request, 'manager_dashboard.html', context)

@login_required(login_url='manager_login')
def manager_pending_doctors(request):
    """List pending doctors with approve/reject actions"""
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    doctors = Doctor.objects.filter(status='pending').order_by('username')
    return render(request, 'manager_pending_doctors.html', { 'doctors': doctors })

@login_required(login_url='manager_login')
def manager_approve_doctor(request, doctor_id):
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    if request.method == 'POST':
        try:
            doctor = Doctor.objects.get(id=doctor_id)
            doctor.status = 'approved'
            doctor.save()
            try:
                send_mail(
                    subject='Your MediBook doctor account is approved',
                    message=f'Congratulations Dr. {doctor.username}! Your account has been approved. You can now log in with {doctor.email}.',
                    from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@medibook.local'),
                    recipient_list=[doctor.email],
                    fail_silently=True,
                )
            except Exception:
                pass
            messages.success(request, f"Doctor {doctor.username} approved and notified via email.")
        except Doctor.DoesNotExist:
            messages.error(request, "Doctor not found.")
    return redirect('manager_pending_doctors')

@login_required(login_url='manager_login')
def manager_reject_doctor(request, doctor_id):
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    if request.method == 'POST':
        try:
            doctor = Doctor.objects.get(id=doctor_id)
            doctor.status = 'rejected'
            doctor.save()
            messages.success(request, f"Doctor {doctor.username} rejected.")
        except Doctor.DoesNotExist:
            messages.error(request, "Doctor not found.")
    return redirect('manager_pending_doctors')

@login_required(login_url='manager_login')
def manager_analytics(request):
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    context = {
        'total_doctors': Doctor.objects.count(),
        'approved_doctors': Doctor.objects.filter(status='approved').count(),
        'pending_doctors': Doctor.objects.filter(status='pending').count(),
        'total_appointments': Appointment.objects.count(),
    }
    return render(request, 'manager_analytics.html', context)

@login_required(login_url='manager_login')
def manager_settings(request):
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    if request.method == 'POST':
        messages.success(request, 'Settings saved.')
        return redirect('manager_settings')
    return render(request, 'manager_settings.html')

@login_required(login_url='manager_login')
def manager_doctors_list(request):
    """Display all doctors in a table format"""
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    
    doctors = Doctor.objects.all().order_by('-created_at') if hasattr(Doctor, 'created_at') else Doctor.objects.all().order_by('username')
    
    context = {
        'doctors': doctors,
    }
    return render(request, 'manager_doctors_list.html', context)

@login_required(login_url='manager_login')
def manager_delete_doctor(request, doctor_id):
    """Delete a doctor"""
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    
    try:
        doctor = Doctor.objects.get(id=doctor_id)
        doctor_name = doctor.username
        
        # Also delete associated user if exists
        if hasattr(doctor, 'user') and doctor.user:
            doctor.user.delete()
        
        doctor.delete()
        messages.success(request, f"Doctor {doctor_name} has been deleted successfully!")
    except Doctor.DoesNotExist:
        messages.error(request, "Doctor not found!")
    
    return redirect('manager_doctors_list')

def manager_logout(request):
    """Manager logout"""
    from .admin_auth import logout_admin_user
    logout_admin_user(request, 'manager')
    logout(request)
    messages.success(request, "Manager logged out successfully!")
    return redirect('manager_login')
# Add these manager doctor views to main/views.py

@login_required(login_url='manager_login')
def manager_doctor_details(request, doctor_id):
    """View detailed doctor information for manager"""
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    
    try:
        doctor = Doctor.objects.get(id=doctor_id)
        schedules = Schedule.objects.filter(doctor=doctor)
        reviews = Review.objects.filter(doctor=doctor).order_by('-created_at')[:5]
        
        context = {
            'doctor': doctor,
            'schedules': schedules,
            'reviews': reviews,
            # Removed appointments per requirements
        }
        return render(request, 'manager_doctor_details.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, "Doctor not found!")
        return redirect('manager_doctors_list')

@login_required(login_url='manager_login')
def manager_edit_doctor(request, doctor_id):
    """Edit doctor details as manager"""
    if not request.session.get('is_manager'):
        messages.error(request, "Access denied. Manager login required.")
        return redirect('manager_login')
    
    try:
        doctor = Doctor.objects.get(id=doctor_id)
        departments = Department.objects.all()
        specializations = Specialization.objects.all()
        clinics = Clinic.objects.all()
        
        if request.method == 'POST':
            try:
                # Update basic information
                doctor.username = request.POST.get('username', doctor.username)
                doctor.phone = request.POST.get('phone', doctor.phone)
                doctor.email = request.POST.get('email', doctor.email)
                doctor.address = request.POST.get('address', doctor.address)
                doctor.qualification = request.POST.get('qualification', doctor.qualification)
                doctor.experience = request.POST.get('experience', doctor.experience)
                doctor.fees = request.POST.get('fees', doctor.fees)
                doctor.visiting_days = request.POST.get('visiting_days', doctor.visiting_days)
                doctor.status = request.POST.get('status', doctor.status)
                # Update location fields
                doctor.state = request.POST.get('state', doctor.state)
                doctor.district = request.POST.get('district', doctor.district)
                doctor.latitude = request.POST.get('latitude') or doctor.latitude
                doctor.longitude = request.POST.get('longitude') or doctor.longitude
                
                # Update foreign keys
                dept_id = request.POST.get('department')
                spec_id = request.POST.get('specialization')
                
                if dept_id:
                    doctor.department = Department.objects.get(id=dept_id)
                if spec_id:
                    doctor.specialization = Specialization.objects.get(id=spec_id)
                
                # Update files if provided
                if 'photo' in request.FILES:
                    doctor.photo = request.FILES['photo']
                if 'degree_proof' in request.FILES:
                    doctor.degree_proof = request.FILES['degree_proof']
                
                doctor.save()
                
                # Update password if provided
                new_password = request.POST.get('password')
                if new_password and doctor.user:
                    doctor.user.set_password(new_password)
                    doctor.user.save()
                
                messages.success(request, f"Doctor {doctor.username} updated successfully!")
                return redirect('manager_doctor_details', doctor_id=doctor.id)
                
            except Exception as e:
                messages.error(request, f"Error updating doctor: {str(e)}")
        
        context = {
            'doctor': doctor,
            'departments': departments,
            'specializations': specializations,
            'clinics': clinics,
            'GOOGLE_MAPS_API_KEY': settings.GOOGLE_MAPS_API_KEY,
            'DEFAULT_LATITUDE': settings.DEFAULT_LATITUDE,
            'DEFAULT_LONGITUDE': settings.DEFAULT_LONGITUDE
        }
        return render(request, 'manager_edit_doctor.html', context)
        
    except Doctor.DoesNotExist:
        messages.error(request, "Doctor not found!")
        return redirect('manager_doctors_list')
# NEW VIEWS FOR DOCTOR COMPARISON
def compare_doctors(request):
    """Doctor comparison page - Fixed version"""
    selected_doctors = request.GET.get('doctors', '')
    sort_by = request.GET.get('sort_by', 'rating')  # rating or price
    auto_compare = request.GET.get('auto_compare')
    department_id = request.GET.get('department_id')

    doctors = []
    if selected_doctors:
        # Parse comma-separated doctor IDs
        doctor_ids = selected_doctors.split(',')
        doctors = []
        for doc_id in doctor_ids:
            if doc_id.strip():
                try:
                    doctor = Doctor.objects.get(id=doc_id)
                    doctors.append(doctor)
                except Doctor.DoesNotExist:
                    doctors.append(None)
            else:
                doctors.append(None)
        
    else:
        # If no doctors selected, show empty comparison
        doctors = [None, None, None, None]
    
    # If auto_compare is requested and we have a department, auto-select 3 more doctors (total 4)
    if auto_compare and department_id:
        valid_doctors = [d for d in doctors if d is not None]
        
        # Only auto-fill if we have exactly 1 doctor to compare with
        if len(valid_doctors) == 1:
            # Ensure we have 4 slots before assigning
            while len(doctors) < 4:
                doctors.append(None)
            
            # Get 3 more best rated doctors from the same department, excluding the current one
            additional_doctors = list(Doctor.objects.filter(
                department_id=department_id,
                status='approved'
            ).exclude(
                id__in=[d.id for d in valid_doctors]
            ).annotate(
                avg_rating=Avg('reviews__overall')
            ).order_by('-avg_rating')[:3])
            
            # Fill positions 1, 2, and 3 with additional doctors (total 4 doctors)
            # Ensure we maintain the original doctor in position 0
            for i, additional_doctor in enumerate(additional_doctors):
                if i < 3:  # Only 3 additional doctors
                    doctors[i + 1] = additional_doctor
    
    # Add best and worst reviews for each doctor
    for doctor in doctors:
        if doctor is not None:
            reviews = doctor.reviews.all()
            if reviews.exists():
                doctor.best_review = reviews.order_by('-overall').first()
                doctor.worst_review = reviews.order_by('overall').first()
            else:
                doctor.best_review = None
                doctor.worst_review = None
    
    # Calculate best rating and price badges
    valid_doctors = [d for d in doctors if d is not None]
    if valid_doctors:
        # Find best rating
        best_rating = max(valid_doctors, key=lambda d: d.average_rating or 0)
        for doctor in doctors:
            if doctor is not None:
                doctor.is_best_rating = (doctor == best_rating and doctor.average_rating > 0)
                doctor.is_best_price = False
        
        # Find best price (lowest fee)
        best_price = min(valid_doctors, key=lambda d: d.fees or float('inf'))
        for doctor in doctors:
            if doctor is not None:
                doctor.is_best_price = (doctor == best_price)
    
    # If no doctors selected and no auto_compare, show empty comparison
    if not doctors:
        doctors = [None, None, None, None]  # 4 empty slots
    
    # Ensure we always have exactly 4 slots
    while len(doctors) < 4:
        doctors.append(None)
    if len(doctors) > 4:
        doctors = doctors[:4]
    
    # Get department from first valid doctor for modal
    department_id_from_doctor = None
    valid_doctors = [d for d in doctors if d is not None]
    if valid_doctors:
        department_id_from_doctor = valid_doctors[0].department.id if valid_doctors[0].department else None
    
    # Use the provided department_id or fall back to the one from doctors
    final_department_id = department_id or department_id_from_doctor
    
    # If we still don't have a department_id, try to get it from the URL parameters
    if not final_department_id:
        final_department_id = request.GET.get('department_id')
    
    # Ensure we always have exactly 4 slots for display
    while len(doctors) < 4:
        doctors.append(None)
    if len(doctors) > 4:
        doctors = doctors[:4]
    
    # Calculate highlights
    highest_rating = 0
    lowest_fee = float('inf')
    lowest_rating = 5

    for doctor in valid_doctors:
        if doctor.average_rating and doctor.average_rating > highest_rating:
            highest_rating = doctor.average_rating
        if doctor.fees and doctor.fees < lowest_fee:
            lowest_fee = doctor.fees
        if doctor.average_rating and doctor.average_rating < lowest_rating:
            lowest_rating = doctor.average_rating

    # Create a list of doctor IDs for frontend JavaScript
    doctor_ids_for_js = []
    for doctor in doctors:
        if doctor is not None:
            doctor_ids_for_js.append(doctor.id)
        else:
            doctor_ids_for_js.append('')
    
    # Handle back navigation
    referrer = request.META.get('HTTP_REFERER', '')
    back_url = None
    back_text = "Back to Find Doctors"
    
    if 'find-doctors' in referrer or 'find_doctors' in referrer:
        back_url = '/find-doctors/'
        back_text = "Back to Find Doctors"
    elif 'doctor' in referrer and any(d.id in referrer for d in valid_doctors if d is not None):
        # Extract doctor ID from referrer
        for doctor in valid_doctors:
            if doctor and str(doctor.id) in referrer:
                back_url = f'/doctor/{doctor.id}/'
                back_text = "Back to Doctor Profile"
                break
    else:
        back_url = '/find-doctors/'
        back_text = "Back to Find Doctors"
    
    context = {
        'doctors': doctors,
        'selected_doctors_ids': [d.id for d in doctors if d is not None],
        'doctor_ids_for_js': doctor_ids_for_js,  # Pass complete doctor list to frontend
        'highest_rating': highest_rating,
        'lowest_fee': lowest_fee,
        'lowest_rating': lowest_rating,
        'sort_by': sort_by,
        'department_id': final_department_id,
        'back_url': back_url,
        'back_text': back_text,
    }
    return render(request, 'compare_doctors.html', context)


def update_compare_doctor(request):
    """API endpoint to update a doctor in comparison"""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            position = data.get('position')
            doctor_id = data.get('doctor_id')
            action = data.get('action')  # 'add', 'remove', 'change'
            
            comparison_data = request.session.get('compare_doctors', {})
            if not comparison_data:
                comparison_data = {'doctors': {}, 'department_id': None, 'positions': []}
            
            if action == 'remove':
                # Remove doctor from position
                if str(position) in comparison_data['doctors']:
                    del comparison_data['doctors'][str(position)]
                    if position in comparison_data['positions']:
                        comparison_data['positions'].remove(position)
            elif action == 'add' or action == 'change':
                # Add or change doctor at position
                comparison_data['doctors'][str(position)] = doctor_id
                if position not in comparison_data['positions']:
                    comparison_data['positions'].append(position)
            
            # Store updated data
            request.session['compare_doctors'] = comparison_data
            
            return JsonResponse({'success': True, 'data': comparison_data})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})


def get_available_doctors(request):
    """API endpoint to get available doctors for comparison"""
    if request.method == 'GET':
        try:
            department_id = request.GET.get('department_id')
            if not department_id:
                return JsonResponse({'success': False, 'error': 'Department ID required'})
            
            # Get current comparison data
            comparison_data = request.session.get('compare_doctors', {})
            current_doctor_ids = list(comparison_data.get('doctors', {}).values())
            
            # Get doctors from same department, excluding current ones
            doctors = Doctor.objects.filter(department_id=department_id, status='approved').exclude(
                id__in=current_doctor_ids
            ).values(
                'id', 'username', 'fees', 'experience', 'photo', 'qualification', 
                'specialization__name', 'department__name'
            )
            
            # Add rating info for each doctor
            doctors_list = []
            for doctor in doctors:
                doctor_data = dict(doctor)
                
                # Convert photo to full URL if it exists
                if doctor_data['photo']:
                    try:
                        doctor_data['photo_url'] = request.build_absolute_uri(doctor_data['photo'])
                    except Exception:
                        doctor_data['photo_url'] = doctor_data['photo']
                else:
                    doctor_data['photo_url'] = None
                
                # Get average rating
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
                        status_supported = cursor.fetchone() is not None
                except Exception:
                    status_supported = False
                
                if status_supported:
                    avg_rating = Review.objects.filter(doctor_id=doctor['id'], status='approved').aggregate(
                        avg_rating=Avg('overall')
                    )['avg_rating'] or 0
                else:
                    avg_rating = Review.objects.filter(doctor_id=doctor['id']).aggregate(
                        avg_rating=Avg('overall')
                    )['avg_rating'] or 0
                
                doctor_data['avg_rating'] = round(avg_rating, 1)
                doctor_data['rating_int'] = int(round(avg_rating))
                doctor_data['review_count'] = Review.objects.filter(doctor_id=doctor['id']).count()
                
                doctors_list.append(doctor_data)
            
            return JsonResponse({'success': True, 'doctors': doctors_list})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})


def get_comparison_data(request):
    """API endpoint to get current comparison data"""
    if request.method == 'GET':
        try:
            comparison_data = request.session.get('compare_doctors', {})
            return JsonResponse({'success': True, 'data': comparison_data})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})



def get_doctors_by_department(request, department_id):
    """API endpoint to get doctors by department"""
    try:
        print(f"API called with department_id: {department_id}")  # Debug log
        
        # Get currently selected doctor IDs from the request
        selected_doctors = request.GET.get('selected_doctors', '')
        print(f"Selected doctors param: '{selected_doctors}'")  # Debug log
        
        exclude_ids = []
        if selected_doctors:
            # Handle both string IDs (like DOC-25-000010) and integer IDs
            for id_str in selected_doctors.split(','):
                id_str = id_str.strip()
                if id_str:
                    try:
                        # Try to convert to int first (for numeric IDs)
                        exclude_ids.append(int(id_str))
                    except ValueError:
                        # If it's not a number, use the string ID directly
                        exclude_ids.append(id_str)
        
        print(f"Exclude IDs: {exclude_ids}")  # Debug log
        
        doctors = Doctor.objects.filter(department_id=department_id, status='approved').exclude(
            id__in=exclude_ids
        ).values(
            'id', 'username', 'fees', 'experience', 'photo', 'qualification', 
            'specialization__name', 'department__name'
        )
        
        print(f"Found {doctors.count()} doctors after filtering")  # Debug log
        
        # Add rating info for each doctor
        doctors_list = []
        for doctor in doctors:
            doctor_data = dict(doctor)
            # Convert photo to full URL if it exists
            if doctor_data['photo']:
                # Build absolute URL for the photo
                try:
                    doctor_data['photo_url'] = request.build_absolute_uri(doctor_data['photo'])
                    print(f"Photo URL for {doctor_data['username']}: {doctor_data['photo_url']}")  # Debug log
                except Exception as e:
                    # Fallback if build_absolute_uri fails
                    print(f"Error building photo URL for {doctor_data['username']}: {e}")  # Debug log
                    doctor_data['photo_url'] = doctor_data['photo']
            else:
                doctor_data['photo_url'] = None
                print(f"No photo for {doctor_data['username']}")  # Debug log
            # Get average rating
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SHOW COLUMNS FROM `main_review` LIKE 'status'")
                    status_supported = cursor.fetchone() is not None
            except Exception:
                status_supported = False
            if status_supported:
                avg_rating = Review.objects.filter(doctor_id=doctor['id'], status='approved').aggregate(
                avg_rating=Avg('overall')
                )['avg_rating'] or 0
            else:
                avg_rating = Review.objects.filter(doctor_id=doctor['id']).aggregate(
                    avg_rating=Avg('overall')
                )['avg_rating'] or 0
            
            # Get best and worst ratings
            if status_supported:
                best_review = Review.objects.filter(doctor_id=doctor['id'], status='approved').order_by('-overall').first()
                worst_review = Review.objects.filter(doctor_id=doctor['id'], status='approved').order_by('overall').first()
            else:
                best_review = Review.objects.filter(doctor_id=doctor['id']).order_by('-overall').first()
                worst_review = Review.objects.filter(doctor_id=doctor['id']).order_by('overall').first()
            
            doctor_data['avg_rating'] = round(avg_rating, 1)
            doctor_data['rating_int'] = int(round(avg_rating))
            doctor_data['review_count'] = Review.objects.filter(doctor_id=doctor['id'], status='approved').count() if status_supported else Review.objects.filter(doctor_id=doctor['id']).count()
            doctor_data['best_rating'] = best_review.overall if best_review else 0
            doctor_data['worst_rating'] = worst_review.overall if worst_review else 0
            doctor_data['best_experience'] = best_review.experience_text[:100] + "..." if best_review and best_review.experience_text else "No reviews yet"
            doctor_data['worst_experience'] = worst_review.experience_text[:100] + "..." if worst_review and worst_review.experience_text else "No reviews yet"
            
            doctors_list.append(doctor_data)
        
        return JsonResponse({'doctors': list(doctors_list)})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


# ---------------------------
# MARKETING ADMIN VIEWS
# ---------------------------

def marketing_admin_login(request):
    """Marketing admin login view"""
    if request.user.is_authenticated and request.session.get('is_marketing_admin'):
        return redirect('marketing_admin_dashboard')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # Use database-driven authentication with .env fallback
        from .admin_auth import authenticate_admin_user
        redirect_url = authenticate_admin_user(request, username, password, 'marketing_admin', 'marketing_admin_dashboard')
        if redirect_url:
            return redirect(redirect_url)
    
    return render(request, 'admin/marketing_admin_login.html')

@login_required
def marketing_admin_logout(request):
    """Marketing admin logout"""
    from .admin_auth import logout_admin_user
    logout_admin_user(request, 'marketing_admin')
    logout(request)
    messages.success(request, "Marketing Admin logged out successfully!")
    return redirect('login_selection')

@login_required
def marketing_admin_dashboard(request):
    """Marketing admin dashboard"""
    if not request.session.get('is_marketing_admin'):
        messages.error(request, "You must be logged in as Marketing Admin to access this page.")
        return redirect('login_selection')
    
    # Get marketing settings
    settings = MarketingSettings.get_settings()
    
    # Get active discount bars
    discount_bars = DiscountBar.objects.filter(is_active=True).order_by('-created_at')
    
    # Get active coupons
    coupons = Coupon.objects.filter(is_active=True).order_by('-created_at')
    
    context = {
        'settings': settings,
        'discount_bars': discount_bars,
        'coupons': coupons,
    }
    
    return render(request, 'admin/marketing_dashboard.html', context)

@login_required
def toggle_discount_bar(request):
    """Toggle discount bar on/off"""
    if not request.session.get('is_marketing_admin'):
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    
    if request.method == 'POST':
        settings = MarketingSettings.get_settings()
        settings.discount_bar_enabled = not settings.discount_bar_enabled
        settings.save()
        
        return JsonResponse({
            'success': True, 
            'enabled': settings.discount_bar_enabled
        })
    
    return JsonResponse({'success': False, 'error': 'Invalid request'})

@login_required
def toggle_coupon_slider(request):
    """Toggle coupon slider on/off"""
    if not request.session.get('is_marketing_admin'):
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    
    if request.method == 'POST':
        settings = MarketingSettings.get_settings()
        settings.coupon_slider_enabled = not settings.coupon_slider_enabled
        settings.save()
        
        return JsonResponse({
            'success': True, 
            'enabled': settings.coupon_slider_enabled
        })
    
    return JsonResponse({'success': False, 'error': 'Invalid request'})

@login_required
def add_discount_bar(request):
    """Add new discount bar"""
    if not request.session.get('is_marketing_admin'):
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    
    if request.method == 'POST':
        try:
            title = request.POST.get('title')
            discount_type = request.POST.get('discount_type')
            discount_value = request.POST.get('discount_value')
            
            # Deactivate existing discount bars
            DiscountBar.objects.filter(is_active=True).update(is_active=False)
            
            # Create new discount bar
            discount_bar = DiscountBar.objects.create(
                title=title,
                discount_type=discount_type,
                discount_value=discount_value,
                is_active=True
            )
            
            return JsonResponse({
                'success': True,
                'message': 'Discount bar added successfully!',
                'discount_bar': {
                    'id': discount_bar.id,
                    'title': discount_bar.title,
                    'display_text': discount_bar.display_text
                }
            })
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request'})

@login_required
def add_coupon(request):
    """Add new coupon"""
    if not request.session.get('is_marketing_admin'):
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    
    if request.method == 'POST':
        try:
            title = request.POST.get('title')
            discount_type = request.POST.get('discount_type')
            discount_value = request.POST.get('discount_value')
            description = request.POST.get('description')
            
            coupon = Coupon.objects.create(
                title=title,
                discount_type=discount_type,
                discount_value=discount_value,
                description=description,
                is_active=True
            )
            
            return JsonResponse({
                'success': True,
                'message': 'Coupon added successfully!',
                'coupon': {
                    'id': coupon.id,
                    'title': coupon.title,
                    'display_discount': coupon.display_discount,
                    'description': coupon.description
                }
            })
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request'})

@login_required
def toggle_coupon_status(request, coupon_id):
    """Toggle coupon active status"""
    if not request.session.get('is_marketing_admin'):
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    
    try:
        coupon = Coupon.objects.get(id=coupon_id)
        coupon.is_active = not coupon.is_active
        coupon.save()
        
        return JsonResponse({
            'success': True,
            'active': coupon.is_active,
            'message': f'Coupon {"activated" if coupon.is_active else "deactivated"} successfully!'
        })
    except Coupon.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Coupon not found'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required
def delete_coupon(request, coupon_id):
    """Delete coupon"""
    if not request.session.get('is_marketing_admin'):
        return JsonResponse({'success': False, 'error': 'Unauthorized'})
    
    try:
        coupon = Coupon.objects.get(id=coupon_id)
        coupon.delete()
        
        return JsonResponse({
            'success': True,
            'message': 'Coupon deleted successfully!'
        })
    except Coupon.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Coupon not found'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

def get_available_offers(request):
    """Get available discounts and coupons for booking"""
    try:
        marketing_settings = MarketingSettings.get_settings()
        offers = {
            'discount_bar': None,
            'coupons': []
        }
        
        if marketing_settings.discount_bar_enabled:
            active_discount = DiscountBar.objects.filter(is_active=True).first()
            if active_discount:
                offers['discount_bar'] = {
                    'id': active_discount.id,
                    'title': active_discount.title,
                    'display_text': active_discount.display_text,
                    'is_active': active_discount.is_active
                }
        
        if marketing_settings.coupon_slider_enabled:
            active_coupons = Coupon.objects.filter(is_active=True).order_by('-created_at')[:5]
            offers['coupons'] = [
                {
                    'id': coupon.id,
                    'title': coupon.title,
                    'description': coupon.description,
                    'display_discount': coupon.display_discount,
                    'discount_type': coupon.discount_type,
                    'discount_value': float(coupon.discount_value)
                }
                for coupon in active_coupons
            ]
        
        return JsonResponse({
            'success': True,
            'offers': offers
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})