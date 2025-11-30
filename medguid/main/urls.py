# 
from django.urls import path, include
from . import views

urlpatterns = [
    path('', views.index, name='index'),

    # Login
    path('choose-login/', views.login_selection, name='login_selection'),
    path('login/', views.login_selection, name='login'),

    # Manager URLs
    path('manager/login/', views.manager_login, name='manager_login'),
    path('manager/dashboard/', views.manager_dashboard, name='manager_dashboard'),
    path('manager/doctors/', views.manager_doctors_list, name='manager_doctors_list'),
    path('manager/doctors/pending/', views.manager_pending_doctors, name='manager_pending_doctors'),
    path('manager/doctor/<str:doctor_id>/approve/', views.manager_approve_doctor, name='manager_approve_doctor'),
    path('manager/doctor/<str:doctor_id>/reject/', views.manager_reject_doctor, name='manager_reject_doctor'),
    path('manager/doctor/<str:doctor_id>/delete/', views.manager_delete_doctor, name='manager_delete_doctor'),
    path('manager/analytics/', views.manager_analytics, name='manager_analytics'),
    path('manager/settings/', views.manager_settings, name='manager_settings'),
    path('manager/logout/', views.manager_logout, name='manager_logout'),
    path('manager/doctor/<str:doctor_id>/', views.manager_doctor_details, name='manager_doctor_details'),
    path('manager/doctor/<str:doctor_id>/edit/', views.manager_edit_doctor, name='manager_edit_doctor'),

    # Clinic app
    path('clinic/', include('clinic_app.urls')),

    # Signup
    path('signup/', views.signup_selection, name='signup_selection'),

    # Dashboards
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),

    # Find doctors
    path('find-doctors/', views.find_doctors, name='find_doctors'),
    
    # Feedback page
    path('feedback/', views.feedback, name='feedback'),

    # Doctor Comparison URLs
    path('compare-doctors/', views.compare_doctors, name='compare_doctors'),
    path('api/update-compare-doctor/', views.update_compare_doctor, name='update_compare_doctor'),
    path('api/get-available-doctors/', views.get_available_doctors, name='get_available_doctors'),
    path('api/get-comparison-data/', views.get_comparison_data, name='get_comparison_data'),
    path('api/doctors-by-department/<int:department_id>/', views.get_doctors_by_department, name='get_doctors_by_department'),

    # Logout
    path('logout/', views.logout_view, name='logout'),

    # REMOVE THIS - it's conflicting with doctor_app URLs
    path('doctor/<str:doctor_id>/review/submit/', views.submit_review_view, name='submit_review'),

    # Review Admin (moderation)
    path('review-admin/login/', views.review_admin_login, name='review_admin_login'),
    path('review-admin/logout/', views.review_admin_logout, name='review_admin_logout'),
    path('review-admin/pending/', views.review_admin_pending, name='review_admin_pending'),
    path('review-admin/<int:review_id>/approve/', views.review_admin_approve, name='review_admin_approve'),
    path('review-admin/<int:review_id>/reject/', views.review_admin_reject, name='review_admin_reject'),
    path('review-admin/clinic/<int:review_id>/approve/', views.clinic_review_admin_approve, name='clinic_review_admin_approve'),
    path('review-admin/clinic/<int:review_id>/reject/', views.clinic_review_admin_reject, name='clinic_review_admin_reject'),
    
    # Booking URLs
    path('book-appointment/<str:doctor_id>/', views.book_appointment, name='book_appointment'),
    path('get-available-dates/<str:doctor_id>/', views.get_available_dates, name='get_available_dates'),
    path('get-available-clinics-times/<str:doctor_id>/<str:selected_date>/', views.get_available_clinics_times, name='get_available_clinics_times'),
    path('confirm-booking/', views.confirm_booking, name='confirm_booking'),
    path('appointment-pdf/<str:appointment_id>/', views.generate_appointment_pdf, name='generate_appointment_pdf'),
    path('clinic-verification-pdf/<str:appointment_id>/', views.generate_clinic_verification_pdf, name='generate_clinic_verification_pdf'),
    path('booking-success/<str:appointment_id>/', views.booking_success, name='booking_success'),
    
    # Marketing Admin URLs
    path('marketing-admin/login/', views.marketing_admin_login, name='marketing_admin_login'),
    path('marketing-admin/logout/', views.marketing_admin_logout, name='marketing_admin_logout'),
    path('marketing-admin/dashboard/', views.marketing_admin_dashboard, name='marketing_admin_dashboard'),
    path('marketing-admin/toggle-discount-bar/', views.toggle_discount_bar, name='toggle_discount_bar'),
    path('marketing-admin/toggle-coupon-slider/', views.toggle_coupon_slider, name='toggle_coupon_slider'),
    path('marketing-admin/add-discount-bar/', views.add_discount_bar, name='add_discount_bar'),
    path('marketing-admin/add-coupon/', views.add_coupon, name='add_coupon'),
    path('marketing-admin/coupon/<int:coupon_id>/toggle/', views.toggle_coupon_status, name='toggle_coupon_status'),
    path('marketing-admin/coupon/<int:coupon_id>/delete/', views.delete_coupon, name='delete_coupon'),
    
    # API endpoints
    path('api/get-available-offers/', views.get_available_offers, name='get_available_offers'),
]