from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseRedirect
from django.db import transaction
from django.utils import timezone
from django.core.paginator import Paginator
from django.db.models import Q
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from decouple import config
import json
from datetime import timedelta

from .models import AdminUser, AdminRole, AdminSession, AdminAuditLog, SSOToken
from .utils import (
    create_audit_log, 
    is_super_admin, 
    is_sub_admin, 
    can_manage_admin,
    generate_session_key,
    validate_password_strength
)


def super_admin_login(request):
    """Super Admin login - only uses .env credentials"""
    if request.user.is_authenticated and request.session.get('is_super_admin'):
        return redirect('super_admin_dashboard')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # Check against environment variables (only Super Admin uses .env)
        super_admin_username = config('SUPER_ADMIN_USERNAME', default='superadmin')
        super_admin_password = config('SUPER_ADMIN_PASSWORD', default='superadmin123')
        
        if username == super_admin_username and password == super_admin_password:
            # Create or get a user for the super admin
            user, created = User.objects.get_or_create(
                username='super_admin',
                defaults={
                    'email': 'superadmin@medibook.com',
                    'is_staff': True,
                    'is_superuser': True
                }
            )
            
            if created:
                user.set_password(super_admin_password)
                user.save()
            
            # Log the super admin in
            login(request, user)
            request.session['is_super_admin'] = True
            request.session['super_admin_username'] = username
            
            # Create audit log
            create_audit_log(
                admin_user=None,  # No admin user yet, this is the initial login
                action='login',
                details={'login_type': 'super_admin', 'username': username},
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            
            messages.success(request, "Super Admin login successful!")
            return redirect('super_admin_dashboard')
        else:
            messages.error(request, "Invalid Super Admin credentials!")
    
    return render(request, 'superadmin_app/super_admin_login.html')


def sub_admin_login(request):
    """Sub Admin login - uses database authentication"""
    if request.user.is_authenticated and request.session.get('is_sub_admin'):
        return redirect('super_admin_dashboard')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        # Use database-driven authentication for Sub Admin
        from main.admin_auth import authenticate_admin_user
        redirect_url = authenticate_admin_user(request, username, password, 'sub_admin', 'super_admin_dashboard')
        if redirect_url:
            # Set sub admin session flag
            request.session['is_sub_admin'] = True
            return redirect(redirect_url)
    
    return render(request, 'superadmin_app/sub_admin_login.html')


@login_required
def super_admin_logout(request):
    """Super Admin/Sub-Admin logout"""
    user_type = "Super Admin"
    if 'is_super_admin' in request.session:
        del request.session['is_super_admin']
    elif 'is_sub_admin' in request.session:
        del request.session['is_sub_admin']
        user_type = "Sub-Admin"
    
    # Create audit log
    create_audit_log(
        admin_user=None,
        action='logout',
        details={'logout_type': user_type.lower().replace('-', '_')},
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')
    )
    
    logout(request)
    messages.success(request, f"{user_type} logged out successfully!")
    return redirect('super_admin_login')


@login_required
def super_admin_dashboard(request):
    """Super Admin dashboard - accessible by both Super Admins and Sub-Admins"""
    if not (request.session.get('is_super_admin') or request.session.get('is_sub_admin')):
        messages.error(request, "Access denied. Super Admin or Sub-Admin login required.")
        return redirect('super_admin_login')
    
    # Get statistics
    total_admins = AdminUser.objects.count()
    active_admins = AdminUser.objects.filter(status='active').count()
    inactive_admins = AdminUser.objects.filter(status='inactive').count()
    suspended_admins = AdminUser.objects.filter(status='suspended').count()
    
    # Recent audit logs
    recent_logs = AdminAuditLog.objects.select_related('admin_user').order_by('-timestamp')[:10]
    
    # Active sessions
    active_sessions = AdminSession.objects.filter(is_active=True, expires_at__gt=timezone.now()).count()
    
    context = {
        'total_admins': total_admins,
        'active_admins': active_admins,
        'inactive_admins': inactive_admins,
        'suspended_admins': suspended_admins,
        'recent_logs': recent_logs,
        'active_sessions': active_sessions,
    }
    
    return render(request, 'superadmin_app/super_admin_dashboard.html', context)


@login_required
def admin_credentials_management(request):
    """Main credentials management page"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    # Get all admin users with pagination
    admin_users = AdminUser.objects.select_related('role', 'created_by').order_by('-created_at')
    print(f"DEBUG: Found {admin_users.count()} admin users")
    
    # Search functionality
    search_query = request.GET.get('search', '')
    if search_query:
        admin_users = admin_users.filter(
            Q(username__icontains=search_query) |
            Q(display_name__icontains=search_query) |
            Q(email__icontains=search_query)
        )
    
    # Filter by role
    role_filter = request.GET.get('role', '')
    if role_filter:
        admin_users = admin_users.filter(role__name=role_filter)
    
    # Filter by status
    status_filter = request.GET.get('status', '')
    if status_filter:
        admin_users = admin_users.filter(status=status_filter)
    
    # Pagination
    paginator = Paginator(admin_users, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Get roles for filter dropdown
    roles = AdminRole.objects.filter(is_active=True)
    
    context = {
        'page_obj': page_obj,
        'search_query': search_query,
        'role_filter': role_filter,
        'status_filter': status_filter,
        'roles': roles,
        'status_choices': AdminUser.STATUS_CHOICES,
    }
    
    return render(request, 'superadmin_app/admin_credentials.html', context)


@login_required
def create_admin_user(request):
    """Create new admin user"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    if request.method == 'POST':
        print(f"DEBUG: Starting admin creation process")
        try:
            with transaction.atomic():
                print(f"DEBUG: Inside transaction")
                username = request.POST.get('username')
                display_name = request.POST.get('display_name')
                email = request.POST.get('email', '')
                password = request.POST.get('password')
                password_confirm = request.POST.get('password_confirm')
                role_id = request.POST.get('role')
                status = request.POST.get('status', 'active')
                
                print(f"DEBUG: Form data - username: {username}, display_name: {display_name}, role_id: {role_id}")
                
                # Validation
                print(f"DEBUG: Starting validation")
                if not all([username, display_name, password, role_id]):
                    print(f"DEBUG: Validation failed - missing required fields")
                    messages.error(request, "All required fields must be filled.")
                    return redirect('create_admin_user')
                
                if password != password_confirm:
                    print(f"DEBUG: Validation failed - passwords don't match")
                    messages.error(request, "Passwords do not match.")
                    return redirect('create_admin_user')
                
                if not validate_password_strength(password):
                    print(f"DEBUG: Validation failed - weak password")
                    messages.error(request, "Password must be at least 8 characters long and contain letters and numbers.")
                    return redirect('create_admin_user')
                
                if AdminUser.objects.filter(username=username).exists():
                    print(f"DEBUG: Validation failed - username exists")
                    messages.error(request, "Username already exists.")
                    return redirect('create_admin_user')
                
                print(f"DEBUG: Validation passed")
                
                # Get role
                print(f"DEBUG: Getting role with ID: {role_id}")
                role = get_object_or_404(AdminRole, id=role_id)
                print(f"DEBUG: Found role: {role.name}")
                
                # Create admin user
                print(f"DEBUG: Creating admin user")
                admin_user = AdminUser.objects.create(
                    username=username,
                    display_name=display_name,
                    email=email if email else None,
                    role=role,
                    status=status,
                    created_by=None  # Super admin creates, no created_by
                )
                print(f"DEBUG: Admin user created with ID: {admin_user.id}")
                
                # Set password
                print(f"DEBUG: Setting password")
                admin_user.set_password(password)
                admin_user.save()
                print(f"DEBUG: Password set and saved")
                
                messages.success(request, f"Admin user '{display_name}' created successfully!")
                print(f"DEBUG: Created admin user {username} with role {role.name}")
                
                # Create audit log (outside transaction to avoid rollback)
                try:
                    # Find a super admin user for the audit log
                    super_admin = AdminUser.objects.filter(role__name='super_admin').first()
                    if super_admin:
                        create_audit_log(
                            admin_user=super_admin,
                            action='create_admin',
                            target_admin=admin_user,
                            details={
                                'username': username,
                                'display_name': display_name,
                                'role': role.name,
                                'status': status
                            },
                            ip_address=request.META.get('REMOTE_ADDR'),
                            user_agent=request.META.get('HTTP_USER_AGENT', '')
                        )
                except Exception as e:
                    print(f"Audit log error: {e}")
                    # Don't fail the transaction for audit log errors
                
                return redirect('admin_credentials_management')
                
        except Exception as e:
            print(f"ERROR in create_admin_user: {str(e)}")
            print(f"ERROR type: {type(e)}")
            import traceback
            traceback.print_exc()
            messages.error(request, f"Error creating admin user: {str(e)}")
    
    # Get roles for form
    roles = AdminRole.objects.filter(is_active=True)
    
    context = {
        'roles': roles,
        'status_choices': AdminUser.STATUS_CHOICES,
    }
    
    return render(request, 'superadmin_app/create_admin_user.html', context)


@login_required
def edit_admin_user(request, admin_id):
    """Edit admin user"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    admin_user = get_object_or_404(AdminUser, id=admin_id)
    
    if request.method == 'POST':
        try:
            with transaction.atomic():
                display_name = request.POST.get('display_name')
                email = request.POST.get('email', '')
                role_id = request.POST.get('role')
                status = request.POST.get('status')
                
                # Update fields
                admin_user.display_name = display_name
                admin_user.email = email if email else None
                admin_user.role = get_object_or_404(AdminRole, id=role_id)
                admin_user.status = status
                admin_user.save()
                
                # Create audit log
                create_audit_log(
                    admin_user=None,  # Super admin
                    action='update_admin',
                    target_admin=admin_user,
                    details={
                        'display_name': display_name,
                        'email': email,
                        'role': admin_user.role.name,
                        'status': status
                    },
                    ip_address=request.META.get('REMOTE_ADDR'),
                    user_agent=request.META.get('HTTP_USER_AGENT', '')
                )
                
                messages.success(request, f"Admin user '{display_name}' updated successfully!")
                return redirect('admin_credentials_management')
                
        except Exception as e:
            messages.error(request, f"Error updating admin user: {str(e)}")
    
    # Get roles for form
    roles = AdminRole.objects.filter(is_active=True)
    
    context = {
        'admin_user': admin_user,
        'roles': roles,
        'status_choices': AdminUser.STATUS_CHOICES,
    }
    
    return render(request, 'superadmin_app/edit_admin_user.html', context)


@login_required
def change_admin_password(request, admin_id):
    """Change admin user password"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    admin_user = get_object_or_404(AdminUser, id=admin_id)
    
    if request.method == 'POST':
        try:
            new_password = request.POST.get('new_password')
            password_confirm = request.POST.get('password_confirm')
            
            if not new_password or not password_confirm:
                messages.error(request, "All password fields are required.")
                return redirect('change_admin_password', admin_id=admin_id)
            
            if new_password != password_confirm:
                messages.error(request, "Passwords do not match.")
                return redirect('change_admin_password', admin_id=admin_id)
            
            if not validate_password_strength(new_password):
                messages.error(request, "Password must be at least 8 characters long and contain letters and numbers.")
                return redirect('change_admin_password', admin_id=admin_id)
            
            # Update password
            admin_user.set_password(new_password)
            admin_user.save()
            
            # Create audit log
            create_audit_log(
                admin_user=None,  # Super admin
                action='change_password',
                target_admin=admin_user,
                details={'username': admin_user.username},
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            
            messages.success(request, f"Password for '{admin_user.display_name}' changed successfully!")
            return redirect('admin_credentials_management')
            
        except Exception as e:
            messages.error(request, f"Error changing password: {str(e)}")
    
    context = {
        'admin_user': admin_user,
    }
    
    return render(request, 'superadmin_app/change_admin_password.html', context)


@login_required
def delete_admin_user(request, admin_id):
    """Delete admin user"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    admin_user = get_object_or_404(AdminUser, id=admin_id)
    
    if request.method == 'POST':
        try:
            # Create audit log before deletion
            create_audit_log(
                admin_user=None,  # Super admin
                action='delete_admin',
                target_admin=admin_user,
                details={
                    'username': admin_user.username,
                    'display_name': admin_user.display_name,
                    'role': admin_user.role.name
                },
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            
            admin_user.delete()
            messages.success(request, f"Admin user '{admin_user.display_name}' deleted successfully!")
            return redirect('admin_credentials_management')
            
        except Exception as e:
            messages.error(request, f"Error deleting admin user: {str(e)}")
    
    context = {
        'admin_user': admin_user,
    }
    
    return render(request, 'superadmin_app/delete_admin_user.html', context)


@login_required
def admin_audit_logs(request):
    """View admin audit logs"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    # Get audit logs with pagination
    audit_logs = AdminAuditLog.objects.select_related('admin_user', 'target_admin').order_by('-timestamp')
    
    # Filter by admin user
    admin_filter = request.GET.get('admin', '')
    if admin_filter:
        audit_logs = audit_logs.filter(admin_user__username__icontains=admin_filter)
    
    # Filter by action
    action_filter = request.GET.get('action', '')
    if action_filter:
        audit_logs = audit_logs.filter(action=action_filter)
    
    # Pagination
    paginator = Paginator(audit_logs, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'admin_filter': admin_filter,
        'action_filter': action_filter,
        'action_choices': AdminAuditLog.ACTION_CHOICES,
    }
    
    return render(request, 'superadmin_app/admin_audit_logs.html', context)


@login_required
def admin_sessions(request):
    """View active admin sessions"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    # Get active sessions
    active_sessions = AdminSession.objects.filter(
        is_active=True, 
        expires_at__gt=timezone.now()
    ).select_related('admin_user').order_by('-last_activity')
    
    context = {
        'active_sessions': active_sessions,
    }
    
    return render(request, 'superadmin_app/admin_sessions.html', context)


@login_required
def force_logout_session(request, session_id):
    """Force logout a specific session"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    session = get_object_or_404(AdminSession, id=session_id)
    
    if request.method == 'POST':
        try:
            # Create audit log
            create_audit_log(
                admin_user=None,  # Super admin
                action='force_logout',
                target_admin=session.admin_user,
                details={
                    'session_id': str(session.id),
                    'session_key': session.session_key[:8] + '...',
                    'admin_username': session.admin_user.username
                },
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            
            session.is_active = False
            session.save()
            
            messages.success(request, f"Session for '{session.admin_user.display_name}' terminated successfully!")
            return redirect('admin_sessions')
            
        except Exception as e:
            messages.error(request, f"Error terminating session: {str(e)}")
    
    context = {
        'session': session,
    }
    
    return render(request, 'superadmin_app/force_logout_session.html', context)


@login_required
def generate_sso_token(request, admin_type):
    """Generate SSO token for accessing other admin interfaces"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    try:
        # Find a super admin user for the token
        super_admin = AdminUser.objects.filter(role__name='super_admin').first()
        if not super_admin:
            return JsonResponse({
                'success': False,
                'error': 'No super admin found'
            })
        
        # Generate SSO token
        sso_token = SSOToken.generate_token(
            admin_user=super_admin,
            target_admin_type=admin_type,
            expires_in_minutes=5
        )
        
        # Create audit log
        print(f"DEBUG: SSO token generated for {admin_type}")
        try:
            create_audit_log(
                admin_user=super_admin,
                action='sso_access',
                details={
                    'target_admin_type': admin_type,
                    'token_id': str(sso_token.id)
                },
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
        except Exception as e:
            print(f"Audit log error: {e}")
            # Don't fail the SSO for audit log errors
        
        # Return the SSO URL
        sso_url = f"/super-admin/sso/{admin_type}/?token={sso_token.token}"
        print(f"DEBUG: Generated SSO URL: {sso_url}")
        
        return JsonResponse({
            'success': True,
            'sso_url': sso_url,
            'expires_in': 5  # minutes
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        })


@login_required
def sso_redirect(request, admin_type):
    """Handle SSO redirect to admin interfaces"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    token = request.GET.get('token')
    if not token:
        messages.error(request, "Invalid SSO token.")
        return redirect('super_admin_dashboard')
    
    try:
        # Validate token
        sso_token = SSOToken.objects.get(token=token, is_used=False)
        
        if sso_token.is_expired():
            messages.error(request, "SSO token has expired.")
            return redirect('super_admin_dashboard')
        
        # Mark token as used
        sso_token.is_used = True
        sso_token.save()
        
        # Redirect to appropriate admin interface
        admin_urls = {
            'manager_admin': '/manager/dashboard/',
            'clinic_admin': '/clinic/clinics/',  # Clinic list page
            'review_admin': '/review-admin/pending/',
            'marketing_admin': '/marketing-admin/dashboard/',
            'global_admin': '/global/admin/dashboard/',
        }
        
        target_url = admin_urls.get(admin_type, '/super-admin/dashboard/')
        
        # Create a new session for the target admin
        # Set appropriate session flags based on admin type
        session_flags = {
            'manager_admin': {'is_manager': True},
            'clinic_admin': {'clinic_admin_logged_in': True},
            'review_admin': {'is_review_admin': True},
            'marketing_admin': {'is_marketing_admin': True},
            'global_admin': {'is_global_admin': True},
        }
        
        # Set the appropriate session flags
        flags = session_flags.get(admin_type, {})
        for flag, value in flags.items():
            request.session[flag] = value
        
        # Set SSO access cookie
        response = HttpResponseRedirect(target_url)
        response.set_cookie('sso_access', 'true', max_age=300)  # 5 minutes
        
        return response
        
    except SSOToken.DoesNotExist:
        messages.error(request, "Invalid or expired SSO token.")
        return redirect('super_admin_dashboard')
    except Exception as e:
        messages.error(request, f"SSO error: {str(e)}")
        return redirect('super_admin_dashboard')


@login_required
def admin_audit_logs(request):
    """Admin audit logs view"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    # Get audit logs with pagination
    audit_logs = AdminAuditLog.objects.select_related('admin_user', 'target_admin').order_by('-timestamp')
    
    # Search functionality
    search_query = request.GET.get('search', '')
    if search_query:
        audit_logs = audit_logs.filter(
            Q(admin_user__username__icontains=search_query) |
            Q(admin_user__display_name__icontains=search_query) |
            Q(action__icontains=search_query) |
            Q(target_admin__username__icontains=search_query)
        )
    
    # Filter by action
    action_filter = request.GET.get('action', '')
    if action_filter:
        audit_logs = audit_logs.filter(action=action_filter)
    
    # Filter by date range
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    if date_from:
        audit_logs = audit_logs.filter(timestamp__date__gte=date_from)
    if date_to:
        audit_logs = audit_logs.filter(timestamp__date__lte=date_to)
    
    # Pagination
    paginator = Paginator(audit_logs, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'search_query': search_query,
        'action_filter': action_filter,
        'date_from': date_from,
        'date_to': date_to,
    }
    
    return render(request, 'superadmin_app/admin_audit_logs.html', context)


@login_required
def admin_sessions(request):
    """Admin sessions view"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    # Get sessions with pagination
    sessions = AdminSession.objects.select_related('admin_user__role').order_by('-created_at')
    
    # Search functionality
    search_query = request.GET.get('search', '')
    if search_query:
        sessions = sessions.filter(
            Q(admin_user__username__icontains=search_query) |
            Q(admin_user__display_name__icontains=search_query) |
            Q(ip_address__icontains=search_query)
        )
    
    # Filter by status
    status_filter = request.GET.get('status', '')
    if status_filter == 'active':
        sessions = sessions.filter(is_active=True, expires_at__gt=timezone.now())
    elif status_filter == 'expired':
        sessions = sessions.filter(expires_at__lte=timezone.now())
    
    # Filter by role
    role_filter = request.GET.get('role', '')
    if role_filter:
        sessions = sessions.filter(admin_user__role__name=role_filter)
    
    # Get statistics
    total_sessions = AdminSession.objects.count()
    active_sessions = AdminSession.objects.filter(is_active=True, expires_at__gt=timezone.now()).count()
    expired_sessions = AdminSession.objects.filter(expires_at__lte=timezone.now()).count()
    unique_ips = AdminSession.objects.values('ip_address').distinct().count()
    
    # Pagination
    paginator = Paginator(sessions, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Get roles for filter dropdown
    roles = AdminRole.objects.filter(is_active=True)
    
    context = {
        'page_obj': page_obj,
        'search_query': search_query,
        'status_filter': status_filter,
        'role_filter': role_filter,
        'total_sessions': total_sessions,
        'active_sessions': active_sessions,
        'expired_sessions': expired_sessions,
        'unique_ips': unique_ips,
        'roles': roles,
    }
    
    return render(request, 'superadmin_app/admin_sessions.html', context)


@login_required
def force_logout_session(request, session_id):
    """Force logout a specific session"""
    if not request.session.get('is_super_admin'):
        messages.error(request, "Access denied. Super Admin login required.")
        return redirect('super_admin_login')
    
    try:
        session = AdminSession.objects.get(id=session_id)
        session.is_active = False
        session.save()
        
        # Create audit log
        super_admin = AdminUser.objects.filter(role__name='super_admin').first()
        if super_admin:
            create_audit_log(
                admin_user=super_admin,
                action='force_logout',
                target_admin=session.admin_user,
                details={
                    'session_id': str(session.id),
                    'target_username': session.admin_user.username,
                    'ip_address': session.ip_address
                },
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
        
        messages.success(request, f"Session for {session.admin_user.username} has been terminated.")
        
    except AdminSession.DoesNotExist:
        messages.error(request, "Session not found.")
    except Exception as e:
        messages.error(request, f"Error terminating session: {str(e)}")
    
    return redirect('admin_sessions')