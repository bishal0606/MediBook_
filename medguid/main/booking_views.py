# from django.shortcuts import render, redirect, get_object_or_404
# from django.contrib import messages
# from django.contrib.auth.decorators import login_required
# from django.http import JsonResponse
# from django.db import transaction
# from django.utils import timezone
# from .models import Doctor, Clinic, Schedule, Appointment, Patient, TimeSlot
# from datetime import datetime, timedelta, date
# import json

# @login_required(login_url='login_selection')
# def book_appointment(request, doctor_id):
#     """Main booking view"""
#     doctor = get_object_or_404(Doctor, id=doctor_id)
#     patient = getattr(request.user, "patient_profile", None)
    
#     if not patient:
#         messages.error(request, "You need to be logged in as a patient to book an appointment.")
#         return redirect('login_selection')
    
#     # Get clinics where this doctor works
#     clinics = doctor.clinics.all()
    
#     context = {
#         'doctor': doctor,
#         'patient': patient,
#         'clinics': clinics,
#     }
#     return render(request, 'booking/booking_page.html', context)

# def get_doctor_schedule(request, doctor_id):
#     """Get available schedules for a doctor"""
#     try:
#         doctor = get_object_or_404(Doctor, id=doctor_id)
#         clinic_id = request.GET.get('clinic_id')
        
#         if clinic_id:
#             schedules = Schedule.objects.filter(doctor=doctor, clinic_id=clinic_id)
#         else:
#             schedules = Schedule.objects.filter(doctor=doctor)
        
#         schedule_data = []
#         for schedule in schedules:
#             schedule_data.append({
#                 'id': schedule.id,
#                 'day': schedule.day,
#                 'start_time': schedule.start_time.strftime('%H:%M'),
#                 'end_time': schedule.end_time.strftime('%H:%M'),
#                 'clinic_name': schedule.clinic.name,
#                 'clinic_address': schedule.clinic.address,
#             })
        
#         return JsonResponse({'success': True, 'schedules': schedule_data})
    
#     except Exception as e:
#         return JsonResponse({'success': False, 'error': str(e)})

# def get_available_dates(request, schedule_id):
#     """Get available dates for a schedule"""
#     try:
#         schedule = get_object_or_404(Schedule, id=schedule_id)
        
#         # Generate available dates for next 30 days
#         available_dates = []
#         today = timezone.now().date()
        
#         for i in range(1, 31):
#             current_date = today + timedelta(days=i)
#             day_name = current_date.strftime('%A')
            
#             if day_name == schedule.day:
#                 # Check if date is not fully booked
#                 appointments_count = Appointment.objects.filter(
#                     schedule=schedule,
#                     appointment_date=current_date,
#                     status__in=['pending', 'confirmed']
#                 ).count()
                
#                 if appointments_count < schedule.max_patients:
#                     available_dates.append(current_date.isoformat())
        
#         return JsonResponse({'success': True, 'available_dates': available_dates})
    
#     except Exception as e:
#         return JsonResponse({'success': False, 'error': str(e)})

# def get_available_times(request, schedule_id, selected_date):
#     """Get available time slots for a schedule on specific date"""
#     try:
#         schedule = get_object_or_404(Schedule, id=schedule_id)
#         appointment_date = datetime.strptime(selected_date, '%Y-%m-%d').date()
        
#         # Generate time slots based on schedule
#         start_time = schedule.start_time
#         end_time = schedule.end_time
#         slot_duration = schedule.slot_duration
        
#         available_times = []
#         current_time = datetime.combine(appointment_date, start_time)
#         end_datetime = datetime.combine(appointment_date, end_time)
        
#         while current_time + timedelta(minutes=slot_duration) <= end_datetime:
#             time_slot = current_time.time()
            
#             # Check if slot is available
#             existing_appointment = Appointment.objects.filter(
#                 schedule=schedule,
#                 appointment_date=appointment_date,
#                 appointment_time=time_slot,
#                 status__in=['pending', 'confirmed']
#             ).exists()
            
#             if not existing_appointment:
#                 available_times.append(time_slot.strftime('%H:%M'))
            
#             current_time += timedelta(minutes=slot_duration)
        
#         return JsonResponse({'success': True, 'available_times': available_times})
    
#     except Exception as e:
#         return JsonResponse({'success': False, 'error': str(e)})

# @login_required(login_url='login_selection')
# @transaction.atomic
# def confirm_booking(request):
#     """Confirm and create appointment"""
#     if request.method == 'POST':
#         try:
#             patient = getattr(request.user, "patient_profile", None)
#             if not patient:
#                 return JsonResponse({'success': False, 'error': 'Patient not found'})
            
#             data = json.loads(request.body)
            
#             doctor_id = data.get('doctor_id')
#             clinic_id = data.get('clinic_id')
#             schedule_id = data.get('schedule_id')
#             appointment_date = data.get('appointment_date')
#             appointment_time = data.get('appointment_time')
#             symptoms = data.get('symptoms', '')
#             notes = data.get('notes', '')
#             payment_method = data.get('payment_method', 'cash')
            
#             doctor = get_object_or_404(Doctor, id=doctor_id)
#             clinic = get_object_or_404(Clinic, id=clinic_id)
#             schedule = get_object_or_404(Schedule, id=schedule_id)
            
#             # Check if slot is still available
#             existing_appointment = Appointment.objects.filter(
#                 schedule=schedule,
#                 appointment_date=appointment_date,
#                 appointment_time=appointment_time,
#                 status__in=['pending', 'confirmed']
#             ).exists()
            
#             if existing_appointment:
#                 return JsonResponse({'success': False, 'error': 'This time slot is no longer available'})
            
#             # Create appointment
#             appointment = Appointment.objects.create(
#                 patient=patient,
#                 doctor=doctor,
#                 clinic=clinic,
#                 schedule=schedule,
#                 appointment_date=appointment_date,
#                 appointment_time=appointment_time,
#                 symptoms=symptoms,
#                 notes=notes,
#                 consultation_fee=doctor.fees,
#                 payment_method=payment_method,
#                 status='confirmed' if payment_method == 'cash' else 'pending',
#                 payment_status='paid' if payment_method != 'cash' else 'pending'
#             )
            
#             return JsonResponse({
#                 'success': True, 
#                 'appointment_id': appointment.id,
#                 'message': 'Appointment booked successfully!'
#             })
            
#         except Exception as e:
#             return JsonResponse({'success': False, 'error': str(e)})
    
#     return JsonResponse({'success': False, 'error': 'Invalid request method'})

# @login_required(login_url='login_selection')
# def booking_success(request, appointment_id):
#     """Show booking success page"""
#     appointment = get_object_or_404(Appointment, id=appointment_id)
    
#     # Verify that the current user owns this appointment
#     if (not hasattr(request.user, 'patient_profile') or 
#         request.user.patient_profile != appointment.patient):
#         messages.error(request, "You don't have permission to view this appointment.")
#         return redirect('index')
    
#     context = {
#         'appointment': appointment,
#     }
#     return render(request, 'booking/booking_success.html', context)