from django.contrib import admin
from .models import Clinic, ClinicDepartment, ClinicSurgery, ClinicImplant
from global_app.models import Department, Surgery, Implant

class ClinicSurgeryInline(admin.TabularInline):
    model = ClinicSurgery
    extra = 0

class ClinicImplantInline(admin.TabularInline):
    model = ClinicImplant
    extra = 0

class ClinicDepartmentInline(admin.TabularInline):
    model = ClinicDepartment
    extra = 0
    show_change_link = True  # allows editing department and related inlines

class ClinicAdmin(admin.ModelAdmin):
    inlines = [ClinicDepartmentInline]

admin.site.register(Clinic, ClinicAdmin)