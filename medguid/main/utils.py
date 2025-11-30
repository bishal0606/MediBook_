# main/utils.py - Shared utility functions

import random
import string
import requests
import time
from twilio.rest import Client
from django.conf import settings
from django.db.models import Q
from django.contrib.auth.models import User
from django.contrib.auth import authenticate
from django.db import IntegrityError
from datetime import datetime, date
from django.utils import timezone
from django.db.models import Avg, Count
import json

# ---------------------------
# OTP UTILITIES
# ---------------------------
def generate_otp(length=6):
    """Generate a numeric OTP"""
    return ''.join(random.choices(string.digits, k=length))

def send_otp(phone, otp):
    """Send OTP via Twilio with console fallback"""
    account_sid = getattr(settings, 'TWILIO_ACCOUNT_SID', None)
    auth_token = getattr(settings, 'TWILIO_AUTH_TOKEN', None)
    twilio_number = getattr(settings, 'TWILIO_PHONE_NUMBER', None)
    
    # Always print OTP to console for development/demo purposes
    print(f"----------------------------------------")
    print(f"DEMO MODE - OTP for {phone}: {otp}")
    print(f"----------------------------------------")
    
    if not all([account_sid, auth_token, twilio_number]):
        print("Twilio credentials missing. Using console OTP only.")
        return True  # Return True so the flow continues
        
    try:
        client = Client(account_sid, auth_token)
        client.messages.create(
            body=f"Your Medibook OTP is: {otp}",
            from_=twilio_number,
            to=f"+91{phone}"
        )
        print(f"OTP sent via Twilio to {phone}")
        return True
    except Exception as e:
        print(f"Failed to send OTP via Twilio: {e}")
        # Return True to allow login even if SMS fails (fallback to console OTP)
        return True

def verify_otp(entered_otp, stored_otp):
    """Verify OTP"""
    return entered_otp == stored_otp

# ---------------------------
# LOCATION UTILITIES
# ---------------------------
def calculate_distance(lat1, lng1, lat2, lng2):
    """Calculate distance between two coordinates using Haversine formula approximation"""
    try:
        lat_diff = float(lat1) - float(lat2)
        lng_diff = float(lng1) - float(lng2)
        distance = (lat_diff ** 2 + lng_diff ** 2) ** 0.5 * 111.32  # Rough conversion to kilometers
        return distance
    except (ValueError, TypeError):
        return float('inf')

def calculate_road_distance(origin_lat, origin_lng, destination_lat, destination_lng):
    """
    Calculate road distance using Google Maps Distance Matrix API
    
    Args:
        origin_lat, origin_lng: Origin coordinates
        destination_lat, destination_lng: Destination coordinates
    
    Returns:
        float: Road distance in kilometers, or straight-line distance as fallback
    """
    try:
        # Get Google Maps API key from settings
        api_key = getattr(settings, 'GOOGLE_MAPS_API_KEY', None)
        if not api_key:
            print("Google Maps API key not found, using straight-line distance")
            return calculate_distance(origin_lat, origin_lng, destination_lat, destination_lng)
        
        # Prepare origin and destination
        origin = f"{origin_lat},{origin_lng}"
        destination = f"{destination_lat},{destination_lng}"
        
        # Google Maps Distance Matrix API URL
        url = "https://maps.googleapis.com/maps/api/distancematrix/json"
        
        params = {
            'origins': origin,
            'destinations': destination,
            'units': 'metric',
            'key': api_key
        }
        
        # Make API request
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
        # Check if request was successful
        if data['status'] == 'OK':
            element = data['rows'][0]['elements'][0]
            
            if element['status'] == 'OK':
                # Get distance in meters and convert to kilometers
                distance_meters = element['distance']['value']
                distance_km = distance_meters / 1000
                return distance_km
            else:
                print(f"Distance Matrix API error: {element['status']}")
                # Fallback to straight-line distance
                return calculate_distance(origin_lat, origin_lng, destination_lat, destination_lng)
        else:
            print(f"Distance Matrix API error: {data['status']}")
            # Fallback to straight-line distance
            return calculate_distance(origin_lat, origin_lng, destination_lat, destination_lng)
            
    except requests.exceptions.RequestException as e:
        print(f"Network error in road distance calculation: {e}")
        # Fallback to straight-line distance
        return calculate_distance(origin_lat, origin_lng, destination_lat, destination_lng)
    except Exception as e:
        print(f"Error in road distance calculation: {e}")
        # Fallback to straight-line distance
        return calculate_distance(origin_lat, origin_lng, destination_lat, destination_lng)

def calculate_multiple_road_distances(origin_lat, origin_lng, destinations):
    """
    Calculate road distances from one origin to multiple destinations using Google Maps Distance Matrix API
    
    Args:
        origin_lat, origin_lng: Origin coordinates
        destinations: List of tuples (lat, lng) for destinations
    
    Returns:
        dict: Dictionary mapping destination coordinates to road distances
    """
    try:
        # Get Google Maps API key from settings
        api_key = getattr(settings, 'GOOGLE_MAPS_API_KEY', None)
        if not api_key:
            print("Google Maps API key not found, using straight-line distances")
            return {
                (dest[0], dest[1]): calculate_distance(origin_lat, origin_lng, dest[0], dest[1])
                for dest in destinations
            }
        
        # Prepare origin and destinations
        origin = f"{origin_lat},{origin_lng}"
        dest_strings = [f"{dest[0]},{dest[1]}" for dest in destinations]
        
        # Google Maps Distance Matrix API URL
        url = "https://maps.googleapis.com/maps/api/distancematrix/json"
        
        params = {
            'origins': origin,
            'destinations': '|'.join(dest_strings),
            'units': 'metric',
            'key': api_key
        }
        
        # Make API request with small delay to respect rate limits
        time.sleep(0.1)  # Small delay to avoid rate limiting
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        
        data = response.json()
        
        # Check if request was successful
        if data['status'] == 'OK':
            distances = {}
            for i, dest in enumerate(destinations):
                element = data['rows'][0]['elements'][i]
                
                if element['status'] == 'OK':
                    # Get distance in meters and convert to kilometers
                    distance_meters = element['distance']['value']
                    distance_km = distance_meters / 1000
                    distances[(dest[0], dest[1])] = distance_km
                else:
                    print(f"Distance Matrix API error for destination {i}: {element['status']}")
                    # Fallback to straight-line distance
                    distances[(dest[0], dest[1])] = calculate_distance(origin_lat, origin_lng, dest[0], dest[1])
            
            return distances
        else:
            print(f"Distance Matrix API error: {data['status']}")
            # Fallback to straight-line distances
            return {
                (dest[0], dest[1]): calculate_distance(origin_lat, origin_lng, dest[0], dest[1])
                for dest in destinations
            }
            
    except requests.exceptions.RequestException as e:
        print(f"Network error in multiple road distance calculation: {e}")
        # Fallback to straight-line distances
        return {
            (dest[0], dest[1]): calculate_distance(origin_lat, origin_lng, dest[0], dest[1])
            for dest in destinations
        }
    except Exception as e:
        print(f"Error in multiple road distance calculation: {e}")
        # Fallback to straight-line distances
        return {
            (dest[0], dest[1]): calculate_distance(origin_lat, origin_lng, dest[0], dest[1])
            for dest in destinations
        }

def sort_by_distance(items, user_lat, user_lng, get_coordinates_func):
    """
    Sort items by distance from user location
    
    Args:
        items: List of items to sort
        user_lat: User's latitude
        user_lng: User's longitude  
        get_coordinates_func: Function that takes an item and returns (lat, lng) tuple
    """
    try:
        user_lat = float(user_lat)
        user_lng = float(user_lng)
        
        items_with_distance = []
        for item in items:
            lat, lng = get_coordinates_func(item)
            if lat and lng:
                distance = calculate_distance(lat, lng, user_lat, user_lng)
                items_with_distance.append((item, distance))
            else:
                # If no coordinates, put at the end
                items_with_distance.append((item, 999999))
        
        # Sort by distance (nearest first)
        items_with_distance.sort(key=lambda x: x[1])
        return [item for item, distance in items_with_distance]
        
    except (ValueError, TypeError):
        return items

# ---------------------------
# USER UTILITIES
# ---------------------------
def generate_user_id(phone):
    """Generate a user ID from phone number"""
    letters = ''.join(random.choices(string.ascii_uppercase, k=3))
    return f"{letters}{phone}"

# ---------------------------
# REVIEW UTILITIES
# ---------------------------
def get_review_stats(doctor):
    """Get review statistics for a doctor"""
    reviews = doctor.reviews.filter(status='approved')
    
    if reviews.exists():
        avg_bedside_manner = reviews.aggregate(Avg('bedside_manner'))['bedside_manner__avg'] or 0
        avg_wait_time = reviews.aggregate(Avg('wait_time'))['wait_time__avg'] or 0
        avg_overall = reviews.aggregate(Avg('overall'))['overall__avg'] or 0
        review_count = reviews.count()
    else:
        avg_bedside_manner = 0
        avg_wait_time = 0
        avg_overall = 0
        review_count = 0
    
    return {
        'avg_bedside_manner': round(avg_bedside_manner, 1),
        'avg_wait_time': round(avg_wait_time, 1),
        'avg_overall': round(avg_overall, 1),
        'review_count': review_count
    }

# ---------------------------
# CLINIC UTILITIES
# ---------------------------
def get_clinic_stats(clinic):
    """Get statistics for a clinic"""
    from main.models import Doctor
    from clinic_app.models import ClinicDepartment, ClinicSurgery, ClinicImplant
    
    return {
        'doctor_count': Doctor.objects.filter(clinics=clinic, status='approved').count(),
        'department_count': ClinicDepartment.objects.filter(clinic=clinic).count(),
        'surgery_count': ClinicSurgery.objects.filter(clinic_department__clinic=clinic).count(),
        'implant_count': ClinicImplant.objects.filter(clinic_department__clinic=clinic).count()
    }
