from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import HttpResponse
from django.shortcuts import render


def home(request):
    """Pagina inicial: visitante ve a landing page, quem esta logado ve o dashboard."""
    if not request.user.is_authenticated:
        return render(request, "core/landing.html")
    return dashboard(request)


@login_required
def dashboard(request):
    """Interface principal pós-autenticação (RF-006)."""
    user = request.user
    context = {
        "document_count": user.documents.count(),
        "summary_count": user.summaries.count(),
        "recent_documents": user.documents.all()[:5],
        "recent_summaries": user.summaries.prefetch_related("documents")[:5],
    }
    return render(request, "core/dashboard.html", context)


def csrf_failure(request, reason=""):
    """Pagina amigavel quando o token CSRF falha (CSRF_FAILURE_VIEW no settings).

    Acontece quando o formulario fica aberto muito tempo ou foi aberto em outra aba.
    """
    return render(request, "csrf_failure.html", status=403)


def health(request):
    """Diz se o site esta de pe. Usado pra checar o servidor depois do deploy.

    Responde "ok" (200) se o Django responde e o banco aceita consulta,
    ou "erro no banco" (503) se o banco falhar.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return HttpResponse("erro no banco", status=503, content_type="text/plain")
    return HttpResponse("ok", content_type="text/plain")
