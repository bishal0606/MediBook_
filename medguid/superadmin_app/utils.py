import re
import secrets
import string
from django.utils import timezone
from django.contrib.auth.hashers import make_password
from .models import AdminAuditLog, AdminSession


def create_audit_log(admin_user, action, target_admin=None, details=None, ip_address=None, user_agent=None):
    """Create audit log entry"""
    try:
        AdminAuditLog.objects.create(
            admin_user=admin_user,
            action=action,
            target_admin=target_admin,
            details=details or {},
            ip_address=ip_address or '127.0.0.1',
            user_agent=user_agent or ''
        )
    except Exception as e:
        # Log error but don't break the main flow
        print(f"Error creating audit log: {e}")


def is_super_admin(admin_user):
    """Check if admin user is super admin"""
    if not admin_user:
        return False
    return admin_user.role.name == 'super_admin'


def is_sub_admin(admin_user):
    """Check if admin user is sub admin"""
    if not admin_user:
        return False
    return admin_user.role.name == 'sub_admin'


def can_manage_admin(admin_user, target_admin):
    """Check if admin user can manage target admin"""
    if not admin_user or not target_admin:
        return False
    
    # Super admin can manage everyone
    if is_super_admin(admin_user):
        return True
    
    # Sub admin can manage non-super, non-sub admins
    if is_sub_admin(admin_user):
        return not (is_super_admin(target_admin) or is_sub_admin(target_admin))
    
    return False


def generate_session_key():
    """Generate secure session key"""
    return secrets.token_urlsafe(32)


def validate_password_strength(password):
    """Validate password strength"""
    if len(password) < 8:
        return False
    
    # Check for at least one letter and one number
    has_letter = bool(re.search(r'[a-zA-Z]', password))
    has_number = bool(re.search(r'\d', password))
    
    return has_letter and has_number


def create_admin_session(admin_user, request):
    """Create new admin session"""
    session_key = generate_session_key()
    expires_at = timezone.now() + timezone.timedelta(hours=24)
    
    session = AdminSession.objects.create(
        admin_user=admin_user,
        session_key=session_key,
        ip_address=request.META.get('REMOTE_ADDR', '127.0.0.1'),
        user_agent=request.META.get('HTTP_USER_AGENT', ''),
        expires_at=expires_at
    )
    
    return session


def validate_admin_session(session_key):
    """Validate admin session"""
    try:
        session = AdminSession.objects.get(
            session_key=session_key,
            is_active=True
        )
        
        if session.is_expired():
            session.is_active = False
            session.save()
            return None
        
        return session
    except AdminSession.DoesNotExist:
        return None


def cleanup_expired_sessions():
    """Clean up expired sessions"""
    expired_sessions = AdminSession.objects.filter(
        is_active=True,
        expires_at__lt=timezone.now()
    )
    
    count = expired_sessions.count()
    expired_sessions.update(is_active=False)
    
    return count


def get_admin_permissions(role_name):
    """Get permissions for admin role"""
    permissions = {
        'super_admin': {
            'can_manage_all_admins': True,
            'can_create_admins': True,
            'can_delete_admins': True,
            'can_change_passwords': True,
            'can_view_audit_logs': True,
            'can_manage_sessions': True,
            'can_access_sso': True,
        },
        'sub_admin': {
            'can_manage_all_admins': False,
            'can_create_admins': True,
            'can_delete_admins': True,
            'can_change_passwords': True,
            'can_view_audit_logs': True,
            'can_manage_sessions': True,
            'can_access_sso': True,
        },
        'manager_admin': {
            'can_manage_all_admins': False,
            'can_create_admins': False,
            'can_delete_admins': False,
            'can_change_passwords': False,
            'can_view_audit_logs': False,
            'can_manage_sessions': False,
            'can_access_sso': False,
        },
        'clinic_admin': {
            'can_manage_all_admins': False,
            'can_create_admins': False,
            'can_delete_admins': False,
            'can_change_passwords': False,
            'can_view_audit_logs': False,
            'can_manage_sessions': False,
            'can_access_sso': False,
        },
        'review_admin': {
            'can_manage_all_admins': False,
            'can_create_admins': False,
            'can_delete_admins': False,
            'can_change_passwords': False,
            'can_view_audit_logs': False,
            'can_manage_sessions': False,
            'can_access_sso': False,
        },
        'marketing_admin': {
            'can_manage_all_admins': False,
            'can_create_admins': False,
            'can_delete_admins': False,
            'can_change_passwords': False,
            'can_view_audit_logs': False,
            'can_manage_sessions': False,
            'can_access_sso': False,
        },
    }
    
    return permissions.get(role_name, {})


def format_audit_log_details(details):
    """Format audit log details for display"""
    if not details:
        return "No details"
    
    formatted = []
    for key, value in details.items():
        formatted.append(f"{key}: {value}")
    
    return ", ".join(formatted)


def get_admin_statistics():
    """Get admin system statistics"""
    from .models import AdminUser, AdminSession, AdminAuditLog
    
    stats = {
        'total_admins': AdminUser.objects.count(),
        'active_admins': AdminUser.objects.filter(status='active').count(),
        'inactive_admins': AdminUser.objects.filter(status='inactive').count(),
        'suspended_admins': AdminUser.objects.filter(status='suspended').count(),
        'active_sessions': AdminSession.objects.filter(
            is_active=True, 
            expires_at__gt=timezone.now()
        ).count(),
        'total_audit_logs': AdminAuditLog.objects.count(),
        'recent_logins': AdminAuditLog.objects.filter(
            action='login'
        ).order_by('-timestamp')[:10].count(),
    }
    
    return stats
