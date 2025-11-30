from django.contrib import admin
from .models import AdminUser, AdminRole, AdminSession, AdminAuditLog, SSOToken


@admin.register(AdminRole)
class AdminRoleAdmin(admin.ModelAdmin):
    list_display = ['name', 'description', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at']


@admin.register(AdminUser)
class AdminUserAdmin(admin.ModelAdmin):
    list_display = ['username', 'display_name', 'email', 'role', 'status', 'last_login', 'created_at']
    list_filter = ['status', 'role', 'created_at', 'last_login']
    search_fields = ['username', 'display_name', 'email']
    readonly_fields = ['id', 'password_hash', 'created_at', 'updated_at', 'last_login', 'login_attempts', 'locked_until', 'password_changed_at']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('username', 'display_name', 'email', 'role', 'status')
        }),
        ('Security', {
            'fields': ('password_hash', 'last_login', 'login_attempts', 'locked_until', 'password_changed_at')
        }),
        ('Audit', {
            'fields': ('created_by', 'created_at', 'updated_at')
        }),
    )


@admin.register(AdminSession)
class AdminSessionAdmin(admin.ModelAdmin):
    list_display = ['admin_user', 'session_key_short', 'ip_address', 'is_active', 'created_at', 'expires_at']
    list_filter = ['is_active', 'created_at', 'expires_at']
    search_fields = ['admin_user__username', 'admin_user__display_name', 'ip_address']
    readonly_fields = ['id', 'session_key', 'created_at', 'last_activity']
    
    def session_key_short(self, obj):
        return f"{obj.session_key[:8]}..." if obj.session_key else "N/A"
    session_key_short.short_description = "Session Key"


@admin.register(AdminAuditLog)
class AdminAuditLogAdmin(admin.ModelAdmin):
    list_display = ['admin_user', 'action', 'target_admin', 'ip_address', 'timestamp']
    list_filter = ['action', 'timestamp']
    search_fields = ['admin_user__username', 'target_admin__username', 'ip_address']
    readonly_fields = ['id', 'timestamp']
    date_hierarchy = 'timestamp'


@admin.register(SSOToken)
class SSOTokenAdmin(admin.ModelAdmin):
    list_display = ['admin_user', 'target_admin_type', 'is_used', 'created_at', 'expires_at']
    list_filter = ['is_used', 'target_admin_type', 'created_at', 'expires_at']
    search_fields = ['admin_user__username', 'target_admin_type']
    readonly_fields = ['id', 'token', 'created_at']