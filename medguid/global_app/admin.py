from django.contrib import admin

# Register your models here.
from .models import Department, Surgery, Implant

admin.site.register(Department)
admin.site.register(Surgery)
admin.site.register(Implant)