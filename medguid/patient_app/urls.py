# patient_app/urls.py - FIXED
from django.urls import path
from . import views

urlpatterns = [
    path('signup/', views.patient_signup, name='patient_signup'), 
    path('login/', views.patient_login_view, name='patient_login'),
    path('dashboard/', views.patient_dashboard, name='patient_dashboard'),  # This is the correct one
    path('appointment/<str:appointment_id>/', views.appointment_details, name='appointment_details'),
    
    # REMOVE this duplicate:
    # path('patient/dashboard/', views.patient_dashboard, name='patient_dashboard'),
]