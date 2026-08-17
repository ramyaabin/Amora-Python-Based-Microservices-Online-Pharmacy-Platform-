from django.urls import path
from . import views

urlpatterns = [
    path("", views.my_prescriptions_view, name="my_prescriptions"),
    path("upload/", views.upload_prescription_view, name="upload_prescription"),
    path("review/", views.review_queue_view, name="review_queue"),
    path("review/<str:prescription_id>/", views.review_detail_view, name="review_detail"),
    path("review/<str:prescription_id>/download/", views.download_view, name="download_prescription"),
    path("review/<str:prescription_id>/approve/", views.approve_view, name="approve_prescription"),
    path("review/<str:prescription_id>/reject/", views.reject_view, name="reject_prescription"),
    path("review/<str:prescription_id>/clarify/", views.clarify_view, name="clarify_prescription"),
]
