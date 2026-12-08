from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from documents.views import get_user_document

from . import llm_service
from .models import Summary


@login_required
def summary_list(request):
    kind_filter = request.GET.get("kind", "")
    if kind_filter not in Summary.Kind.values:
        kind_filter = ""

    summaries = request.user.summaries.prefetch_related("documents")
    if kind_filter:
        summaries = summaries.filter(kind=kind_filter)

    page_obj = Paginator(summaries, 10).get_page(request.GET.get("page"))
    for summary in page_obj.object_list:
        summary.preview = "\n".join(summary.content.splitlines()[:3])

    return render(
        request,
        "summaries/list.html",
        {
            "summaries": page_obj.object_list,
            "page_obj": page_obj,
            "kind_filter": kind_filter,
        },
    )


@login_required
def summary_detail(request, pk):
    summary = get_object_or_404(Summary, pk=pk, owner=request.user)
    return render(request, "summaries/detail.html", {"summary": summary})


@login_required
def summary_download(request, pk):
    summary = get_object_or_404(Summary, pk=pk, owner=request.user)
    response = HttpResponse(summary.content, content_type="text/markdown; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="resumo-{summary.pk}.md"'
    return response


@login_required
@require_POST
def create_single(request, document_id):
    """Resumo de arquivo único (RF-004)."""
    doc = get_user_document(request, document_id)
    try:
        result = llm_service.summarize_single(doc.extracted_text)
    except llm_service.LLMError as exc:
        messages.error(request, str(exc))
        return redirect("documents:detail", pk=doc.pk)

    summary = Summary.objects.create(
        owner=request.user,
        kind=Summary.Kind.SINGLE,
        content=result.content,
        model_name=result.model,
        duration_ms=result.duration_ms,
    )
    summary.documents.add(doc)
    return redirect("summaries:detail", pk=summary.pk)


@login_required
@require_POST
def create_multi(request):
    """Resumo integrado de múltiplos arquivos (RF-005)."""
    ids = request.POST.getlist("document_ids")
    docs = list(request.user.documents.filter(pk__in=ids))

    if len(docs) < 2 or len(docs) != len(set(ids)):
        messages.error(request, "Selecione pelo menos dois dos seus documentos.")
        return redirect("documents:list")

    # Reaproveita o último resumo individual de cada documento (mais rápido e
    # cabe melhor no contexto do LLM); se não houver, usa o texto extraído.
    items = []
    for doc in docs:
        latest = doc.summaries.filter(owner=request.user, kind=Summary.Kind.SINGLE).first()
        items.append((doc.original_name, latest.content if latest else doc.extracted_text))

    try:
        result = llm_service.summarize_multi(items)
    except llm_service.LLMError as exc:
        messages.error(request, str(exc))
        return redirect("documents:list")

    summary = Summary.objects.create(
        owner=request.user,
        kind=Summary.Kind.MULTI,
        content=result.content,
        model_name=result.model,
        duration_ms=result.duration_ms,
    )
    summary.documents.set(docs)
    return redirect("summaries:detail", pk=summary.pk)


@login_required
@require_POST
def summary_delete(request, pk):
    summary = get_object_or_404(Summary, pk=pk, owner=request.user)
    summary.delete()
    messages.success(request, "Resumo excluído.")
    return redirect("summaries:list")
