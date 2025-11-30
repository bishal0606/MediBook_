from django.urls import path
from . import views

urlpatterns = [
    # Super Admin Authentication
    path('login/', views.super_admin_login, name='super_admin_login'),
    path('sub-admin/login/', views.sub_admin_login, name='sub_admin_login'),
    path('logout/', views.super_admin_logout, name='super_admin_logout'),
    path('dashboard/', views.super_admin_dashboard, name='super_admin_dashboard'),
    
    # Admin Credentials Management
    path('credentials/', views.admin_credentials_management, name='admin_credentials_management'),
    path('credentials/create/', views.create_admin_user, name='create_admin_user'),
    path('credentials/<uuid:admin_id>/edit/', views.edit_admin_user, name='edit_admin_user'),
    path('credentials/<uuid:admin_id>/change-password/', views.change_admin_password, name='change_admin_password'),
    path('credentials/<uuid:admin_id>/delete/', views.delete_admin_user, name='delete_admin_user'),
    
    # Audit and Security
    path('audit-logs/', views.admin_audit_logs, name='admin_audit_logs'),
    path('sessions/', views.admin_sessions, name='admin_sessions'),
    path('sessions/<uuid:session_id>/force-logout/', views.force_logout_session, name='force_logout_session'),
    
    # SSO
    path('sso/generate/<str:admin_type>/', views.generate_sso_token, name='generate_sso_token'),
    path('sso/<str:admin_type>/', views.sso_redirect, name='sso_redirect'),
]
