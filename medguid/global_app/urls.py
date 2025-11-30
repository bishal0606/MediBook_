from django.urls import path
from . import views

urlpatterns = [
    # API endpoints
    path('api/states/', views.get_states, name='get_states'),
    path('api/districts/', views.get_districts, name='get_districts'),
    
    # Global Admin Authentication
    path('admin/login/', views.global_admin_login, name='global_admin_login'),
    path('admin/logout/', views.global_admin_logout, name='global_admin_logout'),
    path('admin/dashboard/', views.global_admin_dashboard, name='global_admin_dashboard'),
    
    # Management Pages
    path('add-department/', views.add_department, name='add_department'),
    path('delete-department/<int:department_id>/', views.delete_department, name='delete_department'),
    path('add-surgery/', views.add_surgery, name='add_surgery'),
    path('delete-surgery/<int:surgery_id>/', views.delete_surgery, name='delete_surgery'),
    path('add-implant/', views.add_implant, name='add_implant'),
    path('delete-implant/<int:implant_id>/', views.delete_implant, name='delete_implant'),
    path('api/departments/', views.get_departments_json, name='get_departments_json'),
    
    # Specialization Management
    path('specializations/', views.specialization_list, name='specialization_list'),
    path('add-specialization/', views.add_specialization, name='add_specialization'),
    path('edit-specialization/<int:specialization_id>/', views.edit_specialization, name='edit_specialization'),
    path('delete-specialization/<int:specialization_id>/', views.delete_specialization, name='delete_specialization'),
]