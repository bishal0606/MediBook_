# medguid/urls.py - UPDATED ORDER
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("admin/", admin.site.urls),
    path('clinic/', include('clinic_app.urls')),  # MOVE THIS BEFORE main.urls
    path("", include("main.urls")),  # Main app comes after clinic
    path('global/', include('global_app.urls')),
    path('chaining/', include('smart_selects.urls')),
    path('super-admin/', include('superadmin_app.urls')),
    
    path("doctor/", include("doctor_app.urls")),
    path("patient/", include("patient_app.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)