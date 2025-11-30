"""
Database-driven admin authentication system
"""
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.db import transaction
from superadmin_app.models import AdminUser, AdminSession
from superadmin_app.utils import create_audit_log, validate_password_strength
from django.utils import timezone


def authenticate_admin_user(request, username, password, admin_type, redirect_url):
    """
    Authenticate admin user using database-driven system only
    """
    try:
        # First, try database authentication
        # Map admin_type to role name
        role_mapping = {
            'manager': 'manager_admin',
            'clinic_admin': 'clinic_admin', 
            'review_admin': 'review_admin',
            'marketing_admin': 'marketing_admin',
            'global_admin': 'global_admin',
            'sub_admin': 'sub_admin'
        }
        
        role_name = role_mapping.get(admin_type)
        if not role_name:
            messages.error(request, f"Invalid admin type: {admin_type}")
            return None
            
        admin_user = AdminUser.objects.get(username=username, status='active', role__name=role_name)
        
        # Check if account is locked
        if admin_user.is_locked():
            messages.error(request, f"Account is locked due to multiple failed login attempts. Please try again later.")
            return None
        
        # Check password
        if admin_user.check_password(password):
            # Successful login
            admin_user.record_successful_login()
            
            # Create Django user if doesn't exist
            django_user, created = User.objects.get_or_create(
                username=admin_user.username,
                defaults={
                    'email': admin_user.email or f'{admin_user.username}@medibook.com',
                    'is_staff': True,
                    'is_superuser': False
                }
            )
            
            if created:
                django_user.set_password(password)
                django_user.save()
            
            # Log in Django user
            login(request, django_user)
            
            # Set session flags
            request.session[f'is_{admin_type}'] = True
            request.session[f'{admin_type}_username'] = username
            request.session[f'{admin_type}_id'] = str(admin_user.id)
            
            # Create audit log
            create_audit_log(
                admin_user=admin_user,
                action='login',
                details={'login_type': admin_type, 'username': username},
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            
            messages.success(request, f"{admin_user.display_name} login successful!")
            return redirect_url
            
        else:
            # Failed login
            admin_user.record_failed_login()
            messages.error(request, "Invalid username or password")
            return None
            
    except AdminUser.DoesNotExist:
        # No fallback - all admin users must be in database
        messages.error(request, "Invalid username or password")
        return None
    except Exception as e:
        messages.error(request, f"Authentication error: {str(e)}")
        return None


def check_admin_permission(request, admin_type):
    """
    Check if user has permission for specific admin type
    """
    return request.session.get(f'is_{admin_type}', False)


def logout_admin_user(request, admin_type):
    """
    Logout admin user and clear session
    """
    # Create audit log before clearing session
    try:
        admin_user_id = request.session.get(f'{admin_type}_id')
        if admin_user_id:
            admin_user = AdminUser.objects.get(id=admin_user_id)
            create_audit_log(
                admin_user=admin_user,
                action='logout',
                details={'logout_type': admin_type},
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
    except:
        pass  # Don't fail logout for audit log errors
    
    # Clear session flags
    session_keys_to_clear = [
        f'is_{admin_type}',
        f'{admin_type}_username', 
        f'{admin_type}_id'
    ]
    
    for key in session_keys_to_clear:
        if key in request.session:
            del request.session[key]