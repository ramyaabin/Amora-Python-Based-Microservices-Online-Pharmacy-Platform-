from django.urls import path
from . import views

urlpatterns = [
    path("", views.home_view, name="home"),
    path("search/", views.search_page_view, name="search"),
    path("search/results/", views.search_view, name="search_results"),
    path("medicine/<str:medicine_id>/", views.medicine_detail_view, name="medicine_detail"),
]
