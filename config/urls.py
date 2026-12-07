from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("contas/", include("accounts.urls")),
    path("documentos/", include("documents.urls")),
    path("resumos/", include("summaries.urls")),
    path("", include("core.urls")),
]

# Em desenvolvimento o Django serve os avatares; em produção, o Nginx.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
