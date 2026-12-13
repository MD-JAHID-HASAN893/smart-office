"""
URL configuration for the Smart Office Management System.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Smart Office Administration"
admin.site.site_title = "Smart Office Admin"
admin.site.index_title = "Smart Office Management System"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("office/", include("office.urls")),
    path("", include("accounts.urls")),
]

# While running on your own PC (DEBUG=True), Django shows the uploaded photos itself.
# On PythonAnywhere the "/media/" mapping in the Web tab does this job.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
