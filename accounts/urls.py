from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_view, name="home"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("change-password/", views.change_password_view, name="change_password"),
    path("profile/", views.profile_view, name="profile"),
    path("profile/edit/", views.edit_profile_view, name="edit_profile"),
    path("profile/photo/", views.profile_photo_view, name="profile_photo"),
    path("users/add/", views.add_user_view, name="add_user"),
    path("users/reset-leave/", views.reset_leave_view, name="reset_leave"),
]
