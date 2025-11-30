from django.shortcuts import render, redirect
from django.contrib import messages
from django.http import JsonResponse
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from decouple import config
from .models import Department, Surgery, Implant, IndianState, IndianDistrict
from main.models import Specialization
from django.core.paginator import Paginator

# Global Admin Authentication Views
def global_admin_login(request):
    """Global admin login view"""
    if request.user.is_authenticated and request.session.get('is_global_admin'):
        return redirect('global_admin_dashboard')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # Use database-driven authentication with .env fallback
        from main.admin_auth import authenticate_admin_user
        redirect_url = authenticate_admin_user(request, username, password, 'global_admin', 'global_admin_dashboard')
        if redirect_url:
            return redirect(redirect_url)
    
    return render(request, 'global_app/global_admin_login.html')

@login_required
def global_admin_logout(request):
    """Global admin logout"""
    if 'is_global_admin' in request.session:
        del request.session['is_global_admin']
    logout(request)
    messages.success(request, "Global Admin logged out successfully!")
    return redirect('global_admin_login')

@login_required
def global_admin_dashboard(request):
    """Global admin dashboard with management options"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    # Get counts for dashboard
    department_count = Department.objects.count()
    surgery_count = Surgery.objects.count()
    implant_count = Implant.objects.count()
    specialization_count = Specialization.objects.count()
    
    context = {
        'department_count': department_count,
        'surgery_count': surgery_count,
        'implant_count': implant_count,
        'specialization_count': specialization_count,
    }
    
    return render(request, 'global_app/global_admin_dashboard.html', context)

# Global Management Views (Protected)
@login_required
def add_department(request):
    """Add department - protected by global admin authentication"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    if request.method == "POST":
        name = request.POST.get('name')
        if name:
            Department.objects.create(name=name)
            messages.success(request, f'Department "{name}" added successfully!')
            return redirect('add_department')
        else:
            messages.error(request, 'Please enter a department name.')
    
    departments = Department.objects.all()
    return render(request, 'global_app/add_department.html', {'departments': departments})

@login_required
def delete_department(request, department_id):
    """Delete a department with confirmation and redirect back to department page"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    if request.method == 'POST':
        try:
            dept = Department.objects.get(id=department_id)
            name = dept.name
            dept.delete()
            messages.success(request, f'Department "{name}" deleted successfully!')
        except Department.DoesNotExist:
            messages.error(request, 'Department not found.')
    return redirect('add_department')

@login_required
def add_surgery(request):
    """Add surgery - protected by global admin authentication"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    departments = Department.objects.all()
    
    if request.method == "POST":
        name = request.POST.get('name')
        department_id = request.POST.get('department')
        
        if name and department_id:
            try:
                department = Department.objects.get(id=department_id)
                Surgery.objects.create(name=name, department=department)
                messages.success(request, f'Surgery "{name}" added successfully!')
                return redirect('add_surgery')
            except Department.DoesNotExist:
                messages.error(request, 'Selected department does not exist.')
        else:
            messages.error(request, 'Please fill all required fields.')
    
    surgeries = Surgery.objects.all()
    return render(request, 'global_app/add_surgery.html', {
        'departments': departments,
        'surgeries': surgeries
    })

@login_required
def delete_surgery(request, surgery_id):
    """Delete a surgery with confirmation and redirect back to surgery page"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    if request.method == 'POST':
        try:
            surg = Surgery.objects.get(id=surgery_id)
            name = surg.name
            surg.delete()
            messages.success(request, f'Surgery "{name}" deleted successfully!')
        except Surgery.DoesNotExist:
            messages.error(request, 'Surgery not found.')
    return redirect('add_surgery')

@login_required
def add_implant(request):
    """Add implant - protected by global admin authentication"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    departments = Department.objects.all()
    
    if request.method == "POST":
        name = request.POST.get('name')
        department_id = request.POST.get('department')
        
        if name and department_id:
            try:
                department = Department.objects.get(id=department_id)
                Implant.objects.create(name=name, department=department)
                messages.success(request, f'Implant "{name}" added successfully!')
                return redirect('add_implant')
            except Department.DoesNotExist:
                messages.error(request, 'Selected department does not exist.')
        else:
            messages.error(request, 'Please fill all required fields.')
    
    implants = Implant.objects.all()
    return render(request, 'global_app/add_implant.html', {
        'departments': departments,
        'implants': implants
    })

@login_required
def delete_implant(request, implant_id):
    """Delete an implant with confirmation and redirect back to implant page"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    if request.method == 'POST':
        try:
            impl = Implant.objects.get(id=implant_id)
            name = impl.name
            impl.delete()
            messages.success(request, f'Implant "{name}" deleted successfully!')
        except Implant.DoesNotExist:
            messages.error(request, 'Implant not found.')
    return redirect('add_implant')

def get_departments_json(request):
    """API endpoint to get departments as JSON"""
    departments = list(Department.objects.values('id', 'name'))
    return JsonResponse({'departments': departments})

def get_states(request):
    """API endpoint to get all Indian states"""
    states = IndianState.objects.all().order_by('name')
    return JsonResponse({
        'states': [{'id': state.id, 'name': state.name, 'code': state.code} for state in states]
    })

def get_districts(request):
    """API endpoint to get districts for a specific state"""
    state_id = request.GET.get('state_id')
    if not state_id:
        return JsonResponse({'districts': []})
    
    try:
        districts = IndianDistrict.objects.filter(state_id=state_id).order_by('name')
        return JsonResponse({
            'districts': [{'id': district.id, 'name': district.name} for district in districts]
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


# Specialization Management Views
@login_required
def specialization_list(request):
    """List all specializations with search and pagination"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    # Get search query
    search_query = request.GET.get('search', '')
    specializations = Specialization.objects.all()
    
    if search_query:
        specializations = specializations.filter(name__icontains=search_query)
    
    # Pagination
    paginator = Paginator(specializations.order_by('name'), 20)
    page_number = request.GET.get('page')
    specializations_page = paginator.get_page(page_number)
    
    context = {
        'specializations': specializations_page,
        'search_query': search_query,
        'total_count': specializations.count()
    }
    return render(request, 'global_app/specialization_list.html', context)

@login_required
def add_specialization(request):
    """Add new specialization"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        
        if not name:
            messages.error(request, "Specialization name is required.")
            return redirect('add_specialization')
        
        # Check if specialization already exists
        if Specialization.objects.filter(name__iexact=name).exists():
            messages.error(request, f"Specialization '{name}' already exists.")
            return redirect('add_specialization')
        
        try:
            specialization = Specialization.objects.create(name=name)
            messages.success(request, f"Specialization '{specialization.name}' added successfully!")
            return redirect('specialization_list')
        except Exception as e:
            messages.error(request, f"Error adding specialization: {str(e)}")
    
    return render(request, 'global_app/add_specialization.html')

@login_required
def edit_specialization(request, specialization_id):
    """Edit existing specialization"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    try:
        specialization = Specialization.objects.get(id=specialization_id)
    except Specialization.DoesNotExist:
        messages.error(request, "Specialization not found.")
        return redirect('specialization_list')
    
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        
        if not name:
            messages.error(request, "Specialization name is required.")
            return redirect('edit_specialization', specialization_id=specialization_id)
        
        # Check if another specialization with same name exists
        if Specialization.objects.filter(name__iexact=name).exclude(id=specialization_id).exists():
            messages.error(request, f"Specialization '{name}' already exists.")
            return redirect('edit_specialization', specialization_id=specialization_id)
        
        try:
            specialization.name = name
            specialization.save()
            messages.success(request, f"Specialization updated to '{specialization.name}' successfully!")
            return redirect('specialization_list')
        except Exception as e:
            messages.error(request, f"Error updating specialization: {str(e)}")
    
    context = {'specialization': specialization}
    return render(request, 'global_app/edit_specialization.html', context)

@login_required
def delete_specialization(request, specialization_id):
    """Delete specialization"""
    if not request.session.get('is_global_admin'):
        messages.error(request, "Access denied. Global Admin login required.")
        return redirect('global_admin_login')
    
    try:
        specialization = Specialization.objects.get(id=specialization_id)
        
        # Check if specialization is being used by any doctors
        from main.models import Doctor
        doctors_using = Doctor.objects.filter(specialization=specialization)
        
        if doctors_using.exists():
            messages.error(request, f"Cannot delete specialization '{specialization.name}' because it is being used by {doctors_using.count()} doctor(s).")
            return redirect('specialization_list')
        
        specialization_name = specialization.name
        specialization.delete()
        messages.success(request, f"Specialization '{specialization_name}' deleted successfully!")
        
    except Specialization.DoesNotExist:
        messages.error(request, "Specialization not found.")
    except Exception as e:
        messages.error(request, f"Error deleting specialization: {str(e)}")
    
    return redirect('specialization_list')