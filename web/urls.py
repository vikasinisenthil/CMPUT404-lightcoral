from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login_view, name="login"),
    path("all_public_posts/", views.get_all_public_posts, name="all_public_posts"),
    path("authors/<str:author_serial>/posts/", views.get_all_my_posts, name="all_my_posts"),
    path("authors/<str:author_serial>/edit/", views.edit_profile, name="edit_profile"),
    path("authors/<str:author_serial>/", views.profile, name="profile"),
    path('authors/<str:author_serial>/posts/<str:entry_serial>/edit/', views.edit_post, name='edit_post'),
    path("authors/<str:author_serial>/entries/<str:entry_serial>/comments/", views.post_comment_page, name="post_comment_page"),
    path("authors/<str:author_serial>/entries/<str:entry_serial>/", views.entry_detail, name="entry_detail"),
    path("authors/<str:author_serial>/followers/modal/", views.followers_modal_page, name="followers_modal"),
    path("authors/<str:author_serial>/following/modal/", views.following_modal_page, name="following_modal"),
    path("authors/<str:author_serial>/friends/modal/", views.friends_modal_page, name="friends_modal"),
]