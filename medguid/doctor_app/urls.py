# doctor_app/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('signup/', views.doctor_signup, name='doctor_signup'),
    path('login/', views.doctor_login_view, name='doctor_login'),
    path('edit-profile/', views.edit_doctor_profile, name='edit_doctor_profile'),
    
    path('<str:doctor_id>/', views.doctor_profile_view, name='doctor_profile'),
    path('<str:doctor_id>/reviews/', views.doctor_all_reviews, name='doctor_all_reviews'),
]