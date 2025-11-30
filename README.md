# MediBook - Medical Appointment & Management System

MediBook is a comprehensive platform for managing medical appointments, clinics, and doctor-patient interactions.

## Prerequisites

*   Python 3.10 or higher
*   MySQL Server (or compatible database)

## Setup Instructions

Follow these steps to set up the project on a new machine.

### 1. Extract and Navigate
Extract the project zip file and open your terminal/command prompt. Navigate to the project folder:

```bash
cd MediBook
```

### 2. Create Virtual Environment

**Windows:**
```bash
python -m venv venv
```

**macOS / Linux:**
```bash
python3 -m venv venv
```

### 3. Activate Virtual Environment

**Windows:**
```bash
.\venv\Scripts\activate
```

**macOS / Linux:**
```bash
source venv/bin/activate
```

### 4. Install Dependencies
Install all required packages from `requirements.txt`:

```bash
pip install -r requirements.txt
```

### 5. Configure Database
Ensure your MySQL server is running and you have created a database (e.g., `med_db`).

Copy the example environment file to create your local configuration:
```bash
cp .env.example .env
```
Open `.env` and update it with your database credentials and other settings.

### 6. Run Migrations
Apply database migrations to create the necessary tables:

```bash
cd medguid
python manage.py makemigrations
python manage.py migrate
```

### 7. Create Superuser (Admin)
Create an admin account to access the backend:

```bash
python manage.py createsuperuser
```
Follow the prompts to set a username, email, and password.

### 8. Run the Server
Start the development server:

```bash
python manage.py runserver
```

Access the application at: `http://127.0.0.1:8000/`

## Admin Access

*   **Super Admin**: `http://127.0.0.1:8000/admin/`
*   **Doctor Dashboard**: Login as a doctor user.
*   **Patient Dashboard**: Login as a patient user.

## Features

*   **Doctor & Clinic Management**: Administer doctors, clinics, and their schedules.
*   **Appointment Booking**: Patients can search for doctors and book appointments.
*   **Reviews & Ratings**: Patients can review doctors and clinics.
*   **Location Services**: Find doctors/clinics near you (requires Google Maps API key).
*   **Marketing Tools**: Discount bars and coupons management.

## Troubleshooting

*   **ModuleNotFoundError**: Ensure you have activated the virtual environment and installed requirements.
*   **Database Errors**: Check your MySQL connection settings in `settings.py` or `.env`.
*   **Static Files**: If images/styles are missing, run `python manage.py collectstatic`.