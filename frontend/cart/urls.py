from django.urls import path
from . import views

urlpatterns = [
    path("", views.view_cart, name="view_cart"),
    path("add/<str:medicine_id>/", views.add_to_cart, name="add_to_cart"),
    path("items/<str:item_id>/update/", views.update_item, name="update_cart_item"),
    path("items/<str:item_id>/remove/", views.remove_item, name="remove_cart_item"),
]
