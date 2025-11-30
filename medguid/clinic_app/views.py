import json
import os
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db import transaction, connection
from django.db.models import Q, Avg
from django.conf import settings
from decouple import config
from .models import Clinic, ClinicDepartment, ClinicSurgery, ClinicImplant, ClinicReview
from global_app.models import Department, Surgery, Implant
from main.utils import sort_by_distance, get_clinic_stats, calculate_distance, calculate_road_distance, calculate_multiple_road_distances

# Clinic Admin credentials now managed through database-driven authentication system
# All admin credentials are stored securely in the database

def clinic_admin_login(request):
    """Clinic admin login view"""
    # If already logged in as clinic admin, redirect to clinic list
    if request.session.get('clinic_admin_logged_in'):
        return redirect('clinic_list')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # Use database-driven authentication with .env fallback
        from main.admin_auth import authenticate_admin_user
        redirect_url = authenticate_admin_user(request, username, password, 'clinic_admin', 'clinic_list')
        if redirect_url:
            # Set clinic-specific session flag
            request.session['clinic_admin_logged_in'] = True
            return redirect(redirect_url)
    
    return render(request, 'clinic_app/clinic_admin_login.html')

def clinic_admin_logout(request):
    """Clinic admin logout view"""
    request.session.flush()
    messages.success(request, 'Logged out successfully!')
    return redirect('clinic_admin_login')

def clinic_admin_required(view_func):
    """Decorator to check if user is logged in as clinic admin"""
    def wrapper(request, *args, **kwargs):
        if not request.session.get('clinic_admin_logged_in'):
            messages.error(request, 'Please login as clinic admin to access this page.')
            return redirect('clinic_admin_login')
        return view_func(request, *args, **kwargs)
    return wrapper

# Apply clinic_admin_required decorator to all clinic management views
@clinic_admin_required
def clinic_list(request):
    """Display all clinics with search functionality"""
    query = request.GET.get('q', '')
    clinics = Clinic.objects.all()
    
    if query:
        clinics = clinics.filter(
            Q(name__icontains=query) |
            Q(address__icontains=query) |
            Q(email__icontains=query) |
            Q(contact_number__icontains=query)
        )

    # Pre-compute stats per clinic for template (attach to instances)
    for clinic in clinics:
        clinic.dept_count = ClinicDepartment.objects.filter(clinic=clinic).count()
        clinic.surgery_count = ClinicSurgery.objects.filter(clinic_department__clinic=clinic).count()
        clinic.implant_count = ClinicImplant.objects.filter(clinic_department__clinic=clinic).count()

    return render(request, 'clinic_app/clinic_list.html', {
        'clinics': clinics,
        'search_query': query,
        'clinic_admin_username': request.session.get('clinic_admin_username')
    })

@clinic_admin_required
def clinic_search_suggestions(request):
    """Return JSON suggestions for clinic search (name, email, address)."""
    query = request.GET.get('q', '').strip()
    results = []
    if query:
        qs = Clinic.objects.filter(
            Q(name__icontains=query) |
            Q(address__icontains=query) |
            Q(email__icontains=query) |
            Q(contact_number__icontains=query)
        ).order_by('name')[:10]
        results = [
            {
                'id': c.id,
                'name': c.name,
                'email': c.email,
                'address': c.address,
            }
            for c in qs
        ]
    return JsonResponse({'success': True, 'results': results})

@clinic_admin_required
def clinic_detail(request, clinic_id):
    """View detailed information about a specific clinic"""
    clinic = get_object_or_404(Clinic, id=clinic_id)
    clinic_departments = ClinicDepartment.objects.filter(clinic=clinic)
    
    # Get all surgeries and implants for this clinic
    clinic_surgeries = []
    clinic_implants = []
    
    for dept in clinic_departments:
        surgeries = ClinicSurgery.objects.filter(clinic_department=dept)
        implants = ClinicImplant.objects.filter(clinic_department=dept)
        
        for surgery in surgeries:
            clinic_surgeries.append({
                'department': dept.department.name,
                'name': surgery.surgery.name,
                'price': surgery.price
            })
        
        for implant in implants:
            clinic_implants.append({
                'department': dept.department.name,
                'name': implant.implant.name,
                'price': implant.price
            })
    
    return render(request, 'clinic_app/clinic_detail.html', {
        'clinic': clinic,
        'clinic_departments': clinic_departments,
        'clinic_surgeries': clinic_surgeries,
        'clinic_implants': clinic_implants,
        'clinic_admin_username': request.session.get('clinic_admin_username')
    })

# Public clinic profile view (no login required)
def clinic_profile(request, clinic_id):
    """Public clinic profile page with doctors, surgeries, and implants"""
    from main.models import Doctor
    
    clinic = get_object_or_404(Clinic, id=clinic_id)
    clinic_departments = ClinicDepartment.objects.filter(clinic=clinic)
    
    # Get doctors associated with this clinic
    doctors = Doctor.objects.filter(clinics=clinic, status='approved').select_related('department', 'specialization')
    
    # Get all surgeries and implants for this clinic
    clinic_surgeries = []
    clinic_implants = []
    
    for dept in clinic_departments:
        surgeries = ClinicSurgery.objects.filter(clinic_department=dept)
        implants = ClinicImplant.objects.filter(clinic_department=dept)
        
        for surgery in surgeries:
            clinic_surgeries.append({
                'department': dept.department.name,
                'name': surgery.surgery.name,
                'price': surgery.price
            })
        
        for implant in implants:
            clinic_implants.append({
                'department': dept.department.name,
                'name': implant.implant.name,
                'price': implant.price
            })
    
    # Get unique departments for filtering
    departments = [dept.department for dept in clinic_departments]
    
    return render(request, 'clinic_app/clinic_profile.html', {
        'clinic': clinic,
        'doctors': doctors,
        'clinic_departments': clinic_departments,
        'clinic_surgeries': clinic_surgeries,
        'clinic_implants': clinic_implants,
        'departments': departments,
    })

@clinic_admin_required
def edit_clinic(request, clinic_id):
    """Edit an existing clinic"""
    clinic = get_object_or_404(Clinic, id=clinic_id)
    departments = Department.objects.all()
    
    # Get existing clinic departments, surgeries, and implants
    existing_departments = ClinicDepartment.objects.filter(clinic=clinic)
    existing_surgeries = ClinicSurgery.objects.filter(clinic_department__in=existing_departments)
    existing_implants = ClinicImplant.objects.filter(clinic_department__in=existing_departments)
    
    if request.method == "POST":
        try:
            with transaction.atomic():
                # Update basic clinic info
                clinic.name = request.POST.get('clinic_name')
                clinic.contact_number = request.POST.get('clinic_phone')
                clinic.email = request.POST.get('clinic_email')
                clinic.address = request.POST.get('clinic_location')
                # Update location fields
                clinic.state = request.POST.get('clinic_state', '')
                clinic.district = request.POST.get('clinic_district', '')
                clinic.latitude = request.POST.get('clinic_latitude') or None
                clinic.longitude = request.POST.get('clinic_longitude') or None
                
                # Handle photo update
                if 'clinic_photo' in request.FILES:
                    clinic.photo = request.FILES['clinic_photo']
                
                clinic.save()

                # Get selected departments
                selected_departments = request.POST.getlist('departments')
                
                # Delete existing departments not in new selection
                existing_departments.exclude(department_id__in=selected_departments).delete()
                
                # Process each selected department
                for dept_id in selected_departments:
                    dept = Department.objects.get(id=dept_id)
                    clinic_department, created = ClinicDepartment.objects.get_or_create(
                        clinic=clinic, 
                        department=dept
                    )

                    # Process surgeries for this department
                    surgery_ids = request.POST.getlist(f'surgeries_{dept_id}')
                    surgery_prices = request.POST.getlist(f'surgery_prices_{dept_id}')
                    
                    # Delete existing surgeries for this department
                    ClinicSurgery.objects.filter(clinic_department=clinic_department).delete()
                    
                    for i, surgery_id in enumerate(surgery_ids):
                        if surgery_id and i < len(surgery_prices) and surgery_prices[i]:
                            try:
                                surgery = Surgery.objects.get(id=surgery_id)
                                if surgery.department == dept:
                                    ClinicSurgery.objects.create(
                                        clinic_department=clinic_department,
                                        surgery=surgery,
                                        price=float(surgery_prices[i])
                                    )
                            except (Surgery.DoesNotExist, ValueError):
                                continue

                    # Process implants for this department
                    implant_ids = request.POST.getlist(f'implants_{dept_id}')
                    implant_prices = request.POST.getlist(f'implant_prices_{dept_id}')
                    
                    # Delete existing implants for this department
                    ClinicImplant.objects.filter(clinic_department=clinic_department).delete()
                    
                    for i, implant_id in enumerate(implant_ids):
                        if implant_id and i < len(implant_prices) and implant_prices[i]:
                            try:
                                implant = Implant.objects.get(id=implant_id)
                                if implant.department == dept:
                                    ClinicImplant.objects.create(
                                        clinic_department=clinic_department,
                                        implant=implant,
                                        price=float(implant_prices[i])
                                    )
                            except (Implant.DoesNotExist, ValueError):
                                continue

                messages.success(request, 'Clinic updated successfully!')
                return redirect('clinic_list')
                
        except Exception as e:
            messages.error(request, f'Error updating clinic: {str(e)}')
    
    # Prepare existing data for template
    selected_department_ids = [dept.department.id for dept in existing_departments]
    existing_data = {
        'selected_departments': selected_department_ids,
        'existing_prices': {}
    }
    
    # Prepare existing prices
    for surgery in existing_surgeries:
        key = f"surgery_{surgery.clinic_department.department.id}_{surgery.surgery.id}"
        existing_data['existing_prices'][key] = float(surgery.price)
    
    for implant in existing_implants:
        key = f"implant_{implant.clinic_department.department.id}_{implant.implant.id}"
        existing_data['existing_prices'][key] = float(implant.price)
    
    # Ensure the data is properly formatted
    try:
        json.dumps(existing_data)  # Test if it's valid JSON
    except Exception as e:
        print(f"Error creating existing_data JSON: {e}")
        existing_data = {'selected_departments': [], 'existing_prices': {}}
    
    context = {
        'departments': departments,
        'clinic': clinic,
        'existing_data': json.dumps(existing_data),
        'selected_department_ids': selected_department_ids,
        'clinic_admin_username': request.session.get('clinic_admin_username'),
        'GOOGLE_MAPS_API_KEY': settings.GOOGLE_MAPS_API_KEY,
        'DEFAULT_LATITUDE': settings.DEFAULT_LATITUDE,
        'DEFAULT_LONGITUDE': settings.DEFAULT_LONGITUDE
    }
    return render(request, "clinic_app/edit_clinic.html", context)

@clinic_admin_required
def add_clinic_view(request):
    """Add new clinic view"""
    departments = Department.objects.all()
    
    if request.method == "POST":
        try:
            with transaction.atomic():
                # Get basic clinic info
                clinic_name = request.POST.get('clinic_name')
                clinic_phone = request.POST.get('clinic_phone')
                clinic_email = request.POST.get('clinic_email')
                clinic_location = request.POST.get('clinic_location')
                selected_departments = request.POST.getlist('departments')
                
                # Validate required fields
                if not all([clinic_name, clinic_phone, clinic_email, clinic_location]):
                    messages.error(request, 'Please fill all required fields.')
                    return render(request, "clinic_app/add_clinic.html", {
                        'departments': departments
                    })
                
                # Validate location fields
                clinic_state = request.POST.get('clinic_state', '')
                clinic_district = request.POST.get('clinic_district', '')
                clinic_latitude = request.POST.get('clinic_latitude')
                clinic_longitude = request.POST.get('clinic_longitude')
                
                if not clinic_state or not clinic_district:
                    messages.error(request, 'Please select your state and district.')
                    return render(request, "clinic_app/add_clinic.html", {
                        'departments': departments
                    })
                
                if not clinic_latitude or not clinic_longitude:
                    messages.error(request, 'Please select your location on the map.')
                    return render(request, "clinic_app/add_clinic.html", {
                        'departments': departments
                    })
                
                # Create clinic
                clinic = Clinic.objects.create(
                    name=clinic_name,
                    contact_number=clinic_phone,
                    email=clinic_email,
                    address=clinic_location,
                    # New location fields
                    state=clinic_state,
                    district=clinic_district,
                    latitude=float(clinic_latitude) if clinic_latitude else None,
                    longitude=float(clinic_longitude) if clinic_longitude else None
                )
                
                # Handle photo upload
                if 'clinic_photo' in request.FILES:
                    clinic.photo = request.FILES['clinic_photo']
                    clinic.save()

                # Process each selected department
                for dept_id in selected_departments:
                    try:
                        dept = Department.objects.get(id=dept_id)
                        clinic_department = ClinicDepartment.objects.create(
                            clinic=clinic, 
                            department=dept
                        )

                        # Process surgeries for this department
                        surgery_ids = request.POST.getlist(f'surgeries_{dept_id}')
                        surgery_prices = request.POST.getlist(f'surgery_prices_{dept_id}')
                        
                        for i, surgery_id in enumerate(surgery_ids):
                            if surgery_id and i < len(surgery_prices) and surgery_prices[i]:
                                try:
                                    surgery = Surgery.objects.get(id=surgery_id)
                                    if surgery.department == dept:
                                        ClinicSurgery.objects.create(
                                            clinic_department=clinic_department,
                                            surgery=surgery,
                                            price=float(surgery_prices[i])
                                        )
                                except (Surgery.DoesNotExist, ValueError):
                                    continue

                        # Process implants for this department
                        implant_ids = request.POST.getlist(f'implants_{dept_id}')
                        implant_prices = request.POST.getlist(f'implant_prices_{dept_id}')
                        
                        for i, implant_id in enumerate(implant_ids):
                            if implant_id and i < len(implant_prices) and implant_prices[i]:
                                try:
                                    implant = Implant.objects.get(id=implant_id)
                                    if implant.department == dept:
                                        ClinicImplant.objects.create(
                                            clinic_department=clinic_department,
                                            implant=implant,
                                            price=float(implant_prices[i])
                                        )
                                except (Implant.DoesNotExist, ValueError):
                                    continue

                    except Department.DoesNotExist:
                        continue

                messages.success(request, 'Clinic added successfully!')
                return redirect('clinic_list')
                
        except Exception as e:
            messages.error(request, f'Error adding clinic: {str(e)}')
            context = {
                'departments': departments
            }
            return render(request, "clinic_app/add_clinic.html", context)

    context = {
        'departments': departments,
        'clinic_admin_username': request.session.get('clinic_admin_username'),
        'GOOGLE_MAPS_API_KEY': settings.GOOGLE_MAPS_API_KEY,
        'DEFAULT_LATITUDE': settings.DEFAULT_LATITUDE,
        'DEFAULT_LONGITUDE': settings.DEFAULT_LONGITUDE
    }
    return render(request, "clinic_app/add_clinic.html", context)

@clinic_admin_required
def get_department_services(request, department_id):
    """AJAX view to get surgeries and implants for a department"""
    try:
        department = Department.objects.get(id=department_id)
        surgeries = list(Surgery.objects.filter(department=department).values('id', 'name'))
        implants = list(Implant.objects.filter(department=department).values('id', 'name'))
        
        return JsonResponse({
            'success': True,
            'surgeries': surgeries,
            'implants': implants
        })
    except Department.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Department not found'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@clinic_admin_required
def delete_clinic(request, clinic_id):
    """Delete a clinic"""
    if request.method == "POST":
        clinic = get_object_or_404(Clinic, id=clinic_id)
        clinic_name = clinic.name
        clinic.delete()
        messages.success(request, f'Clinic "{clinic_name}" deleted successfully!')
        return redirect('clinic_list')
    
    return redirect('clinic_list')

# Public views (no login required) - KEEP ONLY CLINIC-RELATED
def find_clinics(request):
    """Find clinics page with search and filtering"""
    from main.models import Doctor
    from global_app.models import Department
    
    # Get search parameters
    search_query = request.GET.get('q', '')
    department_filter = request.GET.get('department', '')
    state = request.GET.get('state', '')
    district = request.GET.get('district', '')
    user_lat = request.GET.get('lat', '')
    user_lng = request.GET.get('lng', '')
    
    # Start with all clinics
    clinics = Clinic.objects.all()
    
    # Apply search filter
    if search_query:
        clinics = clinics.filter(
            Q(name__icontains=search_query) |
            Q(address__icontains=search_query) |
            Q(email__icontains=search_query)
        )
    
    # Apply department filter
    if department_filter:
        clinics = clinics.filter(clinic_departments__department_id=department_filter).distinct()
    
    # Location filtering - but keep all results for distance calculation
    location_filtered_clinics = clinics
    if state:
        location_filtered_clinics = location_filtered_clinics.filter(state__iexact=state)
    
    if district:
        location_filtered_clinics = location_filtered_clinics.filter(district__iexact=district)

    # Apply location filtering to final results
    clinics = location_filtered_clinics

    # Sort by distance if user location is provided
    if user_lat and user_lng:
        try:
            user_lat = float(user_lat)
            user_lng = float(user_lng)
            
            # Collect all clinic coordinates for batch distance calculation
            clinic_coordinates = []
            clinic_mapping = {}
            
            for clinic in clinics:
                if clinic.latitude and clinic.longitude:
                    coord = (clinic.latitude, clinic.longitude)
                    clinic_coordinates.append(coord)
                    clinic_mapping[coord] = clinic
            
            # Batch calculate road distances for all clinic coordinates
            if clinic_coordinates:
                clinic_distances = calculate_multiple_road_distances(
                    user_lat, user_lng, clinic_coordinates
                )
            else:
                clinic_distances = {}
            
            # Calculate distance for each clinic and add to clinic object
            clinics_with_distance = []
            for clinic in clinics:
                if clinic.latitude and clinic.longitude:
                    coord = (clinic.latitude, clinic.longitude)
                    if coord in clinic_distances:
                        distance = clinic_distances[coord]
                        clinic.distance = distance
                        clinics_with_distance.append((clinic, distance))
                    else:
                        clinic.distance = None
                        clinics_with_distance.append((clinic, 999999))
                else:
                    clinic.distance = None
                    clinics_with_distance.append((clinic, 999999))
            
            # Sort by distance (nearest first), then by rating, then by name
            clinics_with_distance.sort(key=lambda x: (x[1], -getattr(x[0], 'average_rating', 0), x[0].name))
            clinics = [clinic for clinic, distance in clinics_with_distance]
            
        except (ValueError, TypeError):
            # If location parsing fails, fall back to default ordering
            clinics = clinics.order_by('name')
    
    # Add doctor count and other stats to each clinic using utility function
    for clinic in clinics:
        stats = get_clinic_stats(clinic)
        clinic.doctor_count = stats['doctor_count']
        clinic.department_count = stats['department_count']
        clinic.surgery_count = stats['surgery_count']
        clinic.implant_count = stats['implant_count']
    
    # Get all departments for filter dropdown
    departments = Department.objects.all()
    
    from django.conf import settings
    
    return render(request, "clinic_app/find_clinics.html", {
        "clinics": clinics,
        "departments": departments,
        "search_query": search_query,
        "selected_department": department_filter,
        "GOOGLE_MAPS_API_KEY": settings.GOOGLE_MAPS_API_KEY
    })

def compare_clinics(request):
    """Compare clinics page"""
    from main.models import Doctor
    
    selected_clinics = request.GET.get('clinics', '')
    clinics = []
    
    if selected_clinics:
        clinic_ids = selected_clinics.split(',')
        for clinic_id in clinic_ids:
            try:
                clinic = Clinic.objects.get(id=clinic_id)
                # Add stats to clinic
                clinic.doctor_count = Doctor.objects.filter(clinics=clinic, status='approved').count()
                clinic.department_count = ClinicDepartment.objects.filter(clinic=clinic).count()
                clinic.surgery_count = ClinicSurgery.objects.filter(clinic_department__clinic=clinic).count()
                clinic.implant_count = ClinicImplant.objects.filter(clinic_department__clinic=clinic).count()
                
                # Get doctors for this clinic
                clinic_doctors = Doctor.objects.filter(clinics=clinic, status='approved').select_related('department', 'specialization')[:5]
                clinic.doctors_list = list(clinic_doctors)
                
                # Get reviews for this clinic
                clinic_reviews = ClinicReview.objects.filter(clinic=clinic, status='approved').order_by('-overall')
                clinic.best_review = clinic_reviews.first()
                clinic.worst_review = clinic_reviews.last()
                clinic.review_count_value = clinic_reviews.count()
                
                # Get surgeries and implants
                clinic_departments = ClinicDepartment.objects.filter(clinic=clinic)
                clinic_surgeries = []
                clinic_implants = []
                
                for dept in clinic_departments:
                    surgeries = ClinicSurgery.objects.filter(clinic_department=dept)
                    implants = ClinicImplant.objects.filter(clinic_department=dept)
                    
                    for surgery in surgeries:
                        clinic_surgeries.append({
                            'name': surgery.surgery.name,
                            'price': surgery.price,
                            'department': dept.department.name
                        })
                    
                    for implant in implants:
                        clinic_implants.append({
                            'name': implant.implant.name,
                            'price': implant.price,
                            'department': dept.department.name
                        })
                
                clinic.surgeries = clinic_surgeries
                clinic.implants = clinic_implants
                clinics.append(clinic)
            except Clinic.DoesNotExist:
                continue
    
    # Pad with empty slots if less than 4 clinics
    while len(clinics) < 4:
        clinics.append(None)
    
    return render(request, 'clinic_app/compare_clinics.html', {
        'clinics': clinics,
        'selected_clinic_ids': [c.id for c in clinics if c is not None]
    })
# Public Service Comparison Views
def services_selection(request):
    """Selection page for implants or surgeries"""
    from django.db.models import Count
    from main.models import Patient
    
    # Get dynamic statistics
    total_clinics = Clinic.objects.count()
    total_implants = Implant.objects.count()
    total_surgeries = Surgery.objects.count()
    total_patients = Patient.objects.count()
    
    context = {
        'total_clinics': total_clinics,
        'total_services': total_implants + total_surgeries,
        'total_patients': total_patients,
    }
    
    return render(request, 'clinic_app/services_selection.html', context)

def implants_list(request):
    """List all available implants across all clinics"""
    department_id = request.GET.get('department', '')
    compare_implant = request.GET.get('compare', '')
    
    # Get all unique implants with their department info
    clinic_implants = ClinicImplant.objects.select_related(
        'implant', 
        'implant__department',
        'clinic_department__clinic'
    ).all()
    
    # Group by implant to get unique implants
    unique_implants = {}
    for clinic_implant in clinic_implants:
        implant_id = clinic_implant.implant.id
        if implant_id not in unique_implants:
            unique_implants[implant_id] = {
                'id': implant_id,
                'name': clinic_implant.implant.name,
                'department': clinic_implant.implant.department.name,
                'department_id': clinic_implant.implant.department.id,
                'available_in_clinics': 1,
                'min_price': clinic_implant.price,
                'max_price': clinic_implant.price
            }
        else:
            unique_implants[implant_id]['available_in_clinics'] += 1
            unique_implants[implant_id]['min_price'] = min(
                unique_implants[implant_id]['min_price'], 
                clinic_implant.price
            )
            unique_implants[implant_id]['max_price'] = max(
                unique_implants[implant_id]['max_price'], 
                clinic_implant.price
            )
    
    implants_list = list(unique_implants.values())
    
    # Filter by department if selected
    if department_id:
        implants_list = [imp for imp in implants_list if str(imp['department_id']) == department_id]
    
    # Filter to specific implant if compare parameter is provided
    if compare_implant:
        implants_list = [imp for imp in implants_list if imp['name'].lower() == compare_implant.lower()]
    
    departments = Department.objects.all()
    
    return render(request, 'clinic_app/implants_list.html', {
        'implants': implants_list,
        'departments': departments,
        'selected_department': department_id,
        'compare_implant': compare_implant
    })

def surgeries_list(request):
    """List all available surgeries across all clinics"""
    department_id = request.GET.get('department', '')
    compare_surgery = request.GET.get('compare', '')
    
    # Get all unique surgeries with their department info
    clinic_surgeries = ClinicSurgery.objects.select_related(
        'surgery', 
        'surgery__department',
        'clinic_department__clinic'
    ).all()
    
    # Group by surgery to get unique surgeries
    unique_surgeries = {}
    for clinic_surgery in clinic_surgeries:
        surgery_id = clinic_surgery.surgery.id
        if surgery_id not in unique_surgeries:
            unique_surgeries[surgery_id] = {
                'id': surgery_id,
                'name': clinic_surgery.surgery.name,
                'department': clinic_surgery.surgery.department.name,
                'department_id': clinic_surgery.surgery.department.id,
                'available_in_clinics': 1,
                'min_price': clinic_surgery.price,
                'max_price': clinic_surgery.price
            }
        else:
            unique_surgeries[surgery_id]['available_in_clinics'] += 1
            unique_surgeries[surgery_id]['min_price'] = min(
                unique_surgeries[surgery_id]['min_price'], 
                clinic_surgery.price
            )
            unique_surgeries[surgery_id]['max_price'] = max(
                unique_surgeries[surgery_id]['max_price'], 
                clinic_surgery.price
            )
    
    surgeries_list = list(unique_surgeries.values())
    
    # Filter by department if selected
    if department_id:
        surgeries_list = [surg for surg in surgeries_list if str(surg['department_id']) == department_id]
    
    # Filter to specific surgery if compare parameter is provided
    if compare_surgery:
        surgeries_list = [surg for surg in surgeries_list if surg['name'].lower() == compare_surgery.lower()]
    
    departments = Department.objects.all()
    
    return render(request, 'clinic_app/surgeries_list.html', {
        'surgeries': surgeries_list,
        'departments': departments,
        'selected_department': department_id,
        'compare_surgery': compare_surgery
    })

def compare_implant(request, implant_id):
    """Compare implant prices across all clinics"""
    implant = get_object_or_404(Implant, id=implant_id)
    
    # Get all clinic prices for this implant
    clinic_prices = ClinicImplant.objects.filter(
        implant=implant
    ).select_related(
        'clinic_department__clinic',
        'clinic_department__department'
    ).order_by('price')
    
    # Find minimum price for highlighting
    min_price = None
    if clinic_prices:
        min_price = min(clinic.price for clinic in clinic_prices)
    
    return render(request, 'clinic_app/compare_implant.html', {
        'implant': implant,
        'clinic_prices': clinic_prices,
        'min_price': min_price
    })

def compare_surgery(request, surgery_id):
    """Compare surgery prices across all clinics"""
    surgery = get_object_or_404(Surgery, id=surgery_id)
    
    # Get all clinic prices for this surgery
    clinic_prices = ClinicSurgery.objects.filter(
        surgery=surgery
    ).select_related(
        'clinic_department__clinic',
        'clinic_department__department'
    ).order_by('price')
    
    # Find minimum price for highlighting
    min_price = None
    if clinic_prices:
        min_price = min(clinic.price for clinic in clinic_prices)
    
    return render(request, 'clinic_app/compare_surgery.html', {
        'surgery': surgery,
        'clinic_prices': clinic_prices,
        'min_price': min_price
    })

# Clinic Review Views
@login_required(login_url='patient_login')
def submit_clinic_review(request, clinic_id):
    """Submit a review for a clinic"""
    from main.models import Patient
    
    clinic = get_object_or_404(Clinic, id=clinic_id)
    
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

    # Prevent duplicate reviews
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM `clinic_app_clinicreview` LIKE 'status'")
            status_supported = cursor.fetchone() is not None
    except Exception:
        status_supported = False

    if status_supported:
        existing_review = ClinicReview.objects.filter(clinic=clinic, patient=patient).order_by('-created_at').first()
        if existing_review and existing_review.status != 'rejected':
            if existing_review.status == 'pending':
                messages.info(request, "Your previous review for this clinic is pending verification. You'll be notified once approved.")
            else:
                messages.warning(request, "You have already reviewed this clinic. You cannot submit multiple reviews.")
            return redirect('clinic_profile', clinic_id=clinic.id)
    else:
        if ClinicReview.objects.filter(clinic=clinic, patient=patient).exists():
            messages.warning(request, "You have already reviewed this clinic. You cannot submit multiple reviews.")
            return redirect('clinic_profile', clinic_id=clinic.id)

    if request.method == 'POST':
        kwargs = {
            'clinic': clinic,
            'patient': patient,
            'overall': request.POST.get('overall', 0),
            'experience_text': request.POST.get('experience_text', ''),
            'testimonial': request.POST.get('testimonial', ''),
            'prescription_proof': request.FILES.get('prescription_proof'),
            'reason_text': request.POST.get('reason_text', ''),
            'is_anonymous': request.POST.get('anonymous') == 'on'
        }
        if status_supported:
            kwargs['status'] = 'pending'
        ClinicReview.objects.create(**kwargs)
        messages.success(request, "Thank you! Your review has been submitted for verification.")
        return redirect('submit_clinic_review', clinic_id=clinic.id)

    # GET: render review form
    return render(request, 'clinic_app/submit_clinic_review.html', {
        'clinic': clinic,
        'clinic_id': clinic_id,
        'clinic_name': clinic.name,
    })

def clinic_all_reviews(request, clinic_id):
    """Display all reviews for a clinic"""
    clinic = get_object_or_404(Clinic, id=clinic_id)
    reviews = ClinicReview.objects.filter(clinic=clinic, status='approved').order_by('-created_at')
    
    sort_by = request.GET.get('sort', 'best')
    if sort_by == 'worst':
        reviews = reviews.order_by('overall')  # Lowest rated first
    else:
        reviews = reviews.order_by('-overall')  # Highest rated first (default)
    
    # Calculate averages
    if reviews.exists():
        avg_overall = reviews.aggregate(avg=Avg('overall'))['overall__avg']
        review_count = reviews.count()
    else:
        avg_overall = 0
        review_count = 0
    
    # Handle back navigation
    referrer = request.META.get('HTTP_REFERER', '')
    back_url = None
    
    if 'feedback' in referrer:
        back_url = '/feedback/'
    elif 'clinic' in referrer and str(clinic_id) in referrer:
        back_url = f'/clinic/profile/{clinic_id}/'
    else:
        back_url = f'/clinic/profile/{clinic_id}/'
    
    context = {
        'clinic': clinic,
        'reviews': reviews,
        'avg_overall': avg_overall,
        'review_count': review_count,
        'back_url': back_url,
    }
    return render(request, 'clinic_app/clinic_all_reviews.html', context)