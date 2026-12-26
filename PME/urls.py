from django.contrib import admin
from django.urls import path,include
from django.conf import settings
from django.conf.urls.static import static
from pages.admin_statistiques import statistiques

urlpatterns = [
     path("rh-admin/statistiques/", admin.site.admin_view(statistiques), name="admin_statistiques"),
     path('rh-admin/', admin.site.urls),
     path('', include('pages.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
