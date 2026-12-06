"""
URL configuration for the Smart Office Management System.
"""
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
