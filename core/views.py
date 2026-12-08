from django.contrib.auth.decorators import login_required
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
