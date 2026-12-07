from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("", views.document_list, name="list"),
    path("enviar/", views.document_upload, name="upload"),
    path("<int:pk>/", views.document_detail, name="detail"),
    path("<int:pk>/arquivo/", views.document_file, name="file"),
    path("<int:pk>/excluir/", views.document_delete, name="delete"),
]
