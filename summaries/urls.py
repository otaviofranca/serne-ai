from django.urls import path

from . import views

app_name = "summaries"

urlpatterns = [
    path("", views.summary_list, name="list"),
    path("<int:pk>/baixar/", views.summary_download, name="download"),
    path("<int:pk>/", views.summary_detail, name="detail"),
    path("<int:pk>/excluir/", views.summary_delete, name="delete"),
    path("gerar/documento/<int:document_id>/", views.create_single, name="create_single"),
    path("gerar/integrado/", views.create_multi, name="create_multi"),
]
