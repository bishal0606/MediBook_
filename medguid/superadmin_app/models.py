from django.db import models
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password, check_password
from django.utils import timezone
import uuid
import secrets
from datetime import timedelta


class AdminRole(models.Model):
    """Admin role definitions"""
    ROLE_CHOICES = [
        ('super_admin', 'Super Admin'),
        ('sub_admin', 'Sub Admin'),
        ('manager_admin', 'Manager Admin'),
        ('clinic_admin', 'Clinic Admin'),
        ('review_admin', 'Review Admin'),
        ('marketing_admin', 'Marketing Admin'),
    ]
    
    name = models.CharField(max_length=50, choices=ROLE_CHOICES, unique=True)
    description = models.TextField(blank=True)
    permissions = models.JSONField(default=dict, help_text="JSON object defining permissions")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "Admin Role"
        verbose_name_plural = "Admin Roles"
    
    def __str__(self):
        return self.get_name_display()
    
    def get_name_display(self):
        """Get human-readable role name"""
        role_names = {
            'super_admin': 'Super Admin',
            'sub_admin': 'Sub Admin',
            'manager_admin': 'Manager Admin',
            'clinic_admin': 'Clinic Admin',
            'review_admin': 'Review Admin',
            'marketing_admin': 'Marketing Admin',
            'global_admin': 'Global Admin',
        }
        return role_names.get(self.name, self.name.replace('_', ' ').title())


class AdminUser(models.Model):
    """Database-driven admin user management"""
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('suspended', 'Suspended'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(max_length=150, unique=True)
    display_name = models.CharField(max_length=200)
    email = models.EmailField(blank=True, null=True)
    password_hash = models.CharField(max_length=255)  # Will store hashed password
    role = models.ForeignKey(AdminRole, on_delete=models.CASCADE, related_name='admin_users')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    
    # Security fields
    last_login = models.DateTimeField(null=True, blank=True)
    login_attempts = models.IntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    password_changed_at = models.DateTimeField(auto_now_add=True)
    
    # Audit fields
    created_by = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='created_admins')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Admin User"
        verbose_name_plural = "Admin Users"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.display_name} ({self.username})"
    
    def set_password(self, raw_password):
        """Hash and store password"""
        self.password_hash = make_password(raw_password)
        self.password_changed_at = timezone.now()
    
    def check_password(self, raw_password):
        """Check password against hash"""
        return check_password(raw_password, self.password_hash)
    
    def is_locked(self):
        """Check if account is locked due to failed attempts"""
        if self.locked_until and timezone.now() < self.locked_until:
            return True
        return False
    
    def lock_account(self, duration_minutes=30):
        """Lock account for specified duration"""
        self.locked_until = timezone.now() + timedelta(minutes=duration_minutes)
        self.save()
    
    def unlock_account(self):
        """Unlock account and reset attempts"""
        self.locked_until = None
        self.login_attempts = 0
        self.save()
    
    def record_failed_login(self):
        """Record failed login attempt"""
        self.login_attempts += 1
        if self.login_attempts >= 5:  # Lock after 5 failed attempts
            self.lock_account()
        self.save()
    
    def record_successful_login(self):
        """Record successful login"""
        self.last_login = timezone.now()
        self.login_attempts = 0
        self.locked_until = None
        self.save()


class AdminSession(models.Model):
    """Admin session management for SSO"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    admin_user = models.ForeignKey(AdminUser, on_delete=models.CASCADE, related_name='sessions')
    session_key = models.CharField(max_length=255, unique=True)
    ip_address = models.GenericIPAddressField()
    user_agent = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_activity = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Admin Session"
        verbose_name_plural = "Admin Sessions"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.admin_user.username} - {self.session_key[:8]}..."
    
    def is_expired(self):
        """Check if session is expired"""
        return timezone.now() > self.expires_at
    
    def extend_session(self, hours=24):
        """Extend session expiration"""
        self.expires_at = timezone.now() + timedelta(hours=hours)
        self.save()


class AdminAuditLog(models.Model):
    """Audit log for admin actions"""
    ACTION_CHOICES = [
        ('login', 'Login'),
        ('logout', 'Logout'),
        ('create_admin', 'Create Admin'),
        ('update_admin', 'Update Admin'),
        ('delete_admin', 'Delete Admin'),
        ('change_password', 'Change Password'),
        ('lock_account', 'Lock Account'),
        ('unlock_account', 'Unlock Account'),
        ('sso_access', 'SSO Access'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    admin_user = models.ForeignKey(AdminUser, on_delete=models.CASCADE, related_name='audit_logs')
    action = models.CharField(max_length=50, choices=ACTION_CHOICES)
    target_admin = models.ForeignKey(AdminUser, on_delete=models.SET_NULL, null=True, blank=True, related_name='target_audit_logs')
    details = models.JSONField(default=dict, help_text="Additional action details")
    ip_address = models.GenericIPAddressField()
    user_agent = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "Admin Audit Log"
        verbose_name_plural = "Admin Audit Logs"
        ordering = ['-timestamp']
    
    def __str__(self):
        return f"{self.admin_user.username} - {self.get_action_display()}"
    
    def get_action_display(self):
        """Get human-readable action name"""
        action_names = {
            'login': 'Login',
            'logout': 'Logout',
            'create_admin': 'Create Admin',
            'update_admin': 'Update Admin',
            'edit_admin': 'Edit Admin',
            'delete_admin': 'Delete Admin',
            'change_password': 'Change Password',
            'lock_account': 'Lock Account',
            'unlock_account': 'Unlock Account',
            'sso_access': 'SSO Access',
            'force_logout': 'Force Logout',
        }
        return action_names.get(self.action, self.action.replace('_', ' ').title())


class SSOToken(models.Model):
    """Short-lived tokens for Super-Admin SSO access"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    token = models.CharField(max_length=255, unique=True)
    admin_user = models.ForeignKey(AdminUser, on_delete=models.CASCADE, related_name='sso_tokens')
    target_admin_type = models.CharField(max_length=50, help_text="Target admin type for SSO")
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    
    class Meta:
        verbose_name = "SSO Token"
        verbose_name_plural = "SSO Tokens"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"SSO Token for {self.target_admin_type}"
    
    def is_expired(self):
        """Check if token is expired"""
        return timezone.now() > self.expires_at or self.is_used
    
    @classmethod
    def generate_token(cls, admin_user, target_admin_type, expires_in_minutes=5):
        """Generate new SSO token"""
        token = secrets.token_urlsafe(32)
        expires_at = timezone.now() + timedelta(minutes=expires_in_minutes)
        
        return cls.objects.create(
            token=token,
            admin_user=admin_user,
            target_admin_type=target_admin_type,
            expires_at=expires_at
        )