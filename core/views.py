from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import render


def home(request):
    """Pagina inicial: visitante ve a landing page, quem esta logado ve o dashboard."""
    if not request.user.is_authenticated:
        return render(request, "core/landing.html")
    return dashboard(request)


@login_required
def dashboard(request):
    """Interface principal pós-autenticação (RF-006).

    Tudo aqui sai de request.user.documents e request.user.summaries,
    entao cada usuario so ve os proprios numeros.
    """
    user = request.user
    resumos = user.summaries.all()
    numeros = resumos.aggregate(
        tempo_medio_ms=Avg("duration_ms"),
        abaixo_30s=Count("pk", filter=Q(duration_ms__lt=30_000)),
    )
    summary_count = resumos.count()

    tempo_medio_s = None
    if numeros["tempo_medio_ms"] is not None:
        tempo_medio_s = numeros["tempo_medio_ms"] / 1000

    pct_abaixo_30s = None
    if summary_count:
        pct_abaixo_30s = round(100 * numeros["abaixo_30s"] / summary_count)

    context = {
        "document_count": user.documents.count(),
        "summary_count": summary_count,
        "tempo_medio_s": tempo_medio_s,
        "pct_abaixo_30s": pct_abaixo_30s,
        "recent_documents": user.documents.all()[:5],
        "recent_summaries": resumos.prefetch_related("documents")[:5],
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
