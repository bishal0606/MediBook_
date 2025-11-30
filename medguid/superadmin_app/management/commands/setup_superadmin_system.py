from django.core.management.base import BaseCommand
from django.db import transaction
from decouple import config
from superadmin_app.models import AdminRole, AdminUser


class Command(BaseCommand):
    help = 'Setup the Super Admin system with initial roles and migrate existing credentials'

    def add_arguments(self, parser):
        parser.add_argument(
            '--migrate-credentials',
            action='store_true',
            help='Migrate existing .env credentials to database',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force setup even if roles already exist',
        )

    def handle(self, *args, **options):
        self.stdout.write(
            self.style.SUCCESS('🚀 Setting up Super Admin System...')
        )
        
        try:
            with transaction.atomic():
                # Create admin roles
                self.create_admin_roles(options['force'])
                
                # Migrate credentials if requested
                if options['migrate_credentials']:
                    self.migrate_existing_credentials()
                
                self.stdout.write(
                    self.style.SUCCESS('✅ Super Admin System setup completed successfully!')
                )
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'❌ Error setting up Super Admin System: {str(e)}')
            )
            raise

    def create_admin_roles(self, force=False):
        """Create initial admin roles"""
        roles_data = [
            {
                'name': 'super_admin',
                'description': 'Full system access, can manage all other admins',
                'permissions': {
                    'can_manage_all_admins': True,
                    'can_create_admins': True,
                    'can_delete_admins': True,
                    'can_change_passwords': True,
                    'can_view_audit_logs': True,
                    'can_manage_sessions': True,
                    'can_access_sso': True,
                }
            },
            {
                'name': 'sub_admin',
                'description': 'Can manage most admin accounts except Super Admins and other Sub Admins',
                'permissions': {
                    'can_manage_all_admins': False,
                    'can_create_admins': True,
                    'can_delete_admins': True,
                    'can_change_passwords': True,
                    'can_view_audit_logs': True,
                    'can_manage_sessions': True,
                    'can_access_sso': True,
                }
            },
            {
                'name': 'manager_admin',
                'description': 'Manages doctors, patients, and appointments',
                'permissions': {
                    'can_manage_all_admins': False,
                    'can_create_admins': False,
                    'can_delete_admins': False,
                    'can_change_passwords': False,
                    'can_view_audit_logs': False,
                    'can_manage_sessions': False,
                    'can_access_sso': False,
                }
            },
            {
                'name': 'clinic_admin',
                'description': 'Manages clinic information and clinic-related data',
                'permissions': {
                    'can_manage_all_admins': False,
                    'can_create_admins': False,
                    'can_delete_admins': False,
                    'can_change_passwords': False,
                    'can_view_audit_logs': False,
                    'can_manage_sessions': False,
                    'can_access_sso': False,
                }
            },
            {
                'name': 'review_admin',
                'description': 'Moderates and approves patient reviews',
                'permissions': {
                    'can_manage_all_admins': False,
                    'can_create_admins': False,
                    'can_delete_admins': False,
                    'can_change_passwords': False,
                    'can_view_audit_logs': False,
                    'can_manage_sessions': False,
                    'can_access_sso': False,
                }
            },
            {
                'name': 'marketing_admin',
                'description': 'Manages marketing campaigns and promotional content',
                'permissions': {
                    'can_manage_all_admins': False,
                    'can_create_admins': False,
                    'can_delete_admins': False,
                    'can_change_passwords': False,
                    'can_view_audit_logs': False,
                    'can_manage_sessions': False,
                    'can_access_sso': False,
                }
            },
        ]
        
        created_count = 0
        for role_data in roles_data:
            role, created = AdminRole.objects.get_or_create(
                name=role_data['name'],
                defaults={
                    'description': role_data['description'],
                    'permissions': role_data['permissions'],
                    'is_active': True
                }
            )
            
            if created:
                created_count += 1
                self.stdout.write(f'  ✅ Created role: {role.get_name_display()}')
            elif force:
                # Update existing role
                role.description = role_data['description']
                role.permissions = role_data['permissions']
                role.save()
                self.stdout.write(f'  🔄 Updated role: {role.get_name_display()}')
            else:
                self.stdout.write(f'  ⏭️  Role already exists: {role.get_name_display()}')
        
        self.stdout.write(f'📊 Created/Updated {created_count} admin roles')

    def migrate_existing_credentials(self):
        """Migrate existing .env credentials to database"""
        self.stdout.write('🔄 Migrating existing credentials from .env...')
        
        # Get existing credentials from .env
        credentials = {
            'manager_admin': {
                'username': config('MANAGER_USERNAME', default='manager'),
                'password': config('MANAGER_PASSWORD', default='manager123'),
                'display_name': 'Manager Admin',
                'email': 'manager@medibook.com'
            },
            'clinic_admin': {
                'username': config('CLINIC_ADMIN_USERNAME', default='clinicadmin'),
                'password': config('CLINIC_ADMIN_PASSWORD', default='clinicadmin123'),
                'display_name': 'Clinic Admin',
                'email': 'clinic@medibook.com'
            },
            'review_admin': {
                'username': config('REVIEW_ADMIN_USERNAME', default='reviewadmin'),
                'password': config('REVIEW_ADMIN_PASSWORD', default='reviewadmin123'),
                'display_name': 'Review Admin',
                'email': 'review@medibook.com'
            },
            'marketing_admin': {
                'username': config('MARKETING_ADMIN_USERNAME', default='marketingadmin'),
                'password': config('MARKETING_ADMIN_PASSWORD', default='marketingadmin123'),
                'display_name': 'Marketing Admin',
                'email': 'marketing@medibook.com'
            },
            'global_admin': {
                'username': config('GLOBAL_ADMIN_USERNAME', default='globaladmin'),
                'password': config('GLOBAL_ADMIN_PASSWORD', default='globaladmin123'),
                'display_name': 'Global Admin',
                'email': 'global@medibook.com'
            }
        }
        
        migrated_count = 0
        for admin_type, creds in credentials.items():
            try:
                # Get the role
                role = AdminRole.objects.get(name=admin_type)
                
                # Check if admin user already exists
                if AdminUser.objects.filter(username=creds['username']).exists():
                    self.stdout.write(f'  ⏭️  Admin already exists: {creds["username"]}')
                    continue
                
                # Create admin user
                admin_user = AdminUser.objects.create(
                    username=creds['username'],
                    display_name=creds['display_name'],
                    email=creds['email'],
                    role=role,
                    status='active'
                )
                
                # Set password
                admin_user.set_password(creds['password'])
                admin_user.save()
                
                migrated_count += 1
                self.stdout.write(f'  ✅ Migrated: {creds["display_name"]} ({creds["username"]})')
                
            except AdminRole.DoesNotExist:
                self.stdout.write(f'  ❌ Role not found: {admin_type}')
            except Exception as e:
                self.stdout.write(f'  ❌ Error migrating {admin_type}: {str(e)}')
        
        self.stdout.write(f'📊 Migrated {migrated_count} admin credentials')
        
        if migrated_count > 0:
            self.stdout.write(
                self.style.WARNING(
                    '⚠️  IMPORTANT: After successful migration, remove the migrated credentials from your .env file!'
                )
            )
            self.stdout.write(
                self.style.WARNING(
                    '   Remove these lines from .env:'
                )
            )
            for admin_type in credentials.keys():
                self.stdout.write(f'   - {admin_type.upper()}_USERNAME')
                self.stdout.write(f'   - {admin_type.upper()}_PASSWORD')
