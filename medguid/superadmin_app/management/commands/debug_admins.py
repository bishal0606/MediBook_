from django.core.management.base import BaseCommand
from superadmin_app.models import AdminUser, AdminRole


class Command(BaseCommand):
    help = 'Debug admin users and roles'

    def handle(self, *args, **options):
        self.stdout.write('=== Current Admin Users ===')
        for admin in AdminUser.objects.all():
            self.stdout.write(f'ID: {admin.id}, Username: {admin.username}, Display: {admin.display_name}, Role: {admin.role.name}, Status: {admin.status}')
        
        self.stdout.write('\n=== Current Roles ===')
        for role in AdminRole.objects.all():
            self.stdout.write(f'ID: {role.id}, Name: {role.name}, Active: {role.is_active}')
        
        self.stdout.write('\n=== Testing Authentication ===')
        # Test if we can find a manager admin
        try:
            manager_admin = AdminUser.objects.get(role__name='manager_admin')
            self.stdout.write(f'Found manager admin: {manager_admin.username}')
        except AdminUser.DoesNotExist:
            self.stdout.write('No manager admin found')
        except AdminUser.MultipleObjectsReturned:
            self.stdout.write('Multiple manager admins found')
