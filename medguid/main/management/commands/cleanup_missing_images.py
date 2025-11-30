from django.core.management.base import BaseCommand
from main.models import Doctor
from clinic_app.models import Clinic
import os

class Command(BaseCommand):
    help = 'Removes doctors and clinics that do not have an image or have a missing image file.'

    def handle(self, *args, **options):
        self.stdout.write('Starting cleanup of doctors and clinics without images...')

        # Cleanup Doctors
        doctors = Doctor.objects.all()
        doctors_deleted = 0
        for doctor in doctors:
            should_delete = False
            if not doctor.photo:
                should_delete = True
                self.stdout.write(f'Doctor {doctor.username} (ID: {doctor.id}) has no photo set. Deleting...')
            else:
                try:
                    if not os.path.exists(doctor.photo.path):
                        should_delete = True
                        self.stdout.write(f'Doctor {doctor.username} (ID: {doctor.id}) has missing photo file at {doctor.photo.path}. Deleting...')
                except Exception as e:
                    should_delete = True
                    self.stdout.write(f'Doctor {doctor.username} (ID: {doctor.id}) error checking photo: {e}. Deleting...')

            if should_delete:
                doctor.delete()
                doctors_deleted += 1

        # Cleanup Clinics
        clinics = Clinic.objects.all()
        clinics_deleted = 0
        for clinic in clinics:
            should_delete = False
            if not clinic.photo:
                should_delete = True
                self.stdout.write(f'Clinic {clinic.name} (ID: {clinic.id}) has no photo set. Deleting...')
            else:
                try:
                    if not os.path.exists(clinic.photo.path):
                        should_delete = True
                        self.stdout.write(f'Clinic {clinic.name} (ID: {clinic.id}) has missing photo file at {clinic.photo.path}. Deleting...')
                except Exception as e:
                    should_delete = True
                    self.stdout.write(f'Clinic {clinic.name} (ID: {clinic.id}) error checking photo: {e}. Deleting...')

            if should_delete:
                clinic.delete()
                clinics_deleted += 1

        self.stdout.write(self.style.SUCCESS(f'Successfully deleted {doctors_deleted} doctors and {clinics_deleted} clinics.'))
