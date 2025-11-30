# # clinic_app/urls.py - FINAL CLEAN VERSION
# from django.urls import path
# from . import views

# urlpatterns = [
#     # Clinic Admin Authentication
#     path('admin/login/', views.clinic_admin_login, name='clinic_admin_login'),
#     path('admin/logout/', views.clinic_admin_logout, name='clinic_admin_logout'),
    
#     # Clinic Management (Protected)
#     path('clinics/', views.clinic_list, name='clinic_list'),
#     path('clinics/add/', views.add_clinic_view, name='add_clinic'),
#     path('clinics/<int:clinic_id>/', views.clinic_detail, name='clinic_detail'),
#     path('clinics/<int:clinic_id>/edit/', views.edit_clinic, name='edit_clinic'),
#     path('clinics/<int:clinic_id>/delete/', views.delete_clinic, name='delete_clinic'),
#     path('get-department-services/<int:department_id>/', views.get_department_services, name='get_department_services'),
    
#     # Public clinic-related URLs only
#     path('find-clinics/', views.find_clinics, name='find_clinics'),
# ]
from django.urls import path
from . import views

urlpatterns = [
    # Clinic Admin Authentication
    path('admin/login/', views.clinic_admin_login, name='clinic_admin_login'),
    path('admin/logout/', views.clinic_admin_logout, name='clinic_admin_logout'),
    
    # Clinic Management (Protected)
    path('clinics/', views.clinic_list, name='clinic_list'),
    path('clinics/search-suggestions/', views.clinic_search_suggestions, name='clinic_search_suggestions'),
    path('clinics/add/', views.add_clinic_view, name='add_clinic'),
    path('clinics/<int:clinic_id>/', views.clinic_detail, name='clinic_detail'),
    path('clinics/<int:clinic_id>/edit/', views.edit_clinic, name='edit_clinic'),
    path('clinics/<int:clinic_id>/delete/', views.delete_clinic, name='delete_clinic'),
    path('get-department-services/<int:department_id>/', views.get_department_services, name='get_department_services'),
    
    # Public clinic-related URLs
    path('find-clinics/', views.find_clinics, name='find_clinics'),
    path('profile/<int:clinic_id>/', views.clinic_profile, name='clinic_profile'),
    path('compare/', views.compare_clinics, name='compare_clinics'),
    path('review/<int:clinic_id>/', views.submit_clinic_review, name='submit_clinic_review'),
    path('reviews/<int:clinic_id>/', views.clinic_all_reviews, name='clinic_all_reviews'),
    
    # NEW: Public comparison URLs
    path('services/selection/', views.services_selection, name='services_selection'),
    path('services/implants/', views.implants_list, name='implants_list'),
    path('services/surgeries/', views.surgeries_list, name='surgeries_list'),
    path('services/compare/implant/<int:implant_id>/', views.compare_implant, name='compare_implant'),
    path('services/compare/surgery/<int:surgery_id>/', views.compare_surgery, name='compare_surgery'),
]