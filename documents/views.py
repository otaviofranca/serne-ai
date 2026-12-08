from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from summaries.models import Summary

from .forms import DocumentUploadForm
from .models import Document
from .services import PDFExtractionError, extract_pdf


def get_user_document(request, pk):
    """Busca um documento SOMENTE entre os do usuário logado.

    Usar sempre esta função (nunca Document.objects.get(pk=pk)) evita que um
    usuário acesse arquivos de outro trocando o número na URL.
    """
    return get_object_or_404(Document, pk=pk, owner=request.user)


@login_required
def document_list(request):
    """Listagem + seleção individual/múltipla (RF-003)."""
    search_query = request.GET.get("q", "").strip()
    documents = request.user.documents.annotate(
        has_summary=Exists(
            Summary.objects.filter(documents=OuterRef("pk"), owner=request.user)
        )
    )
    if search_query:
        documents = documents.filter(original_name__icontains=search_query)

    page_obj = Paginator(documents, 10).get_page(request.GET.get("page"))
    return render(
        request,
        "documents/list.html",
        {
            "documents": page_obj.object_list,
            "page_obj": page_obj,
            "search_query": search_query,
        },
    )


@login_required
def document_upload(request):
    """Upload de PDF até 50 MB (RF-002)."""
    if request.method == "POST":
        form = DocumentUploadForm(request.POST, request.FILES)
        if form.is_valid():
            f = form.cleaned_data["file"]
            doc = Document(owner=request.user, original_name=f.name[:255], size=f.size)
            doc.file.save(f.name, f, save=False)
            try:
                doc.extracted_text, doc.page_count = extract_pdf(doc.file.path)
            except PDFExtractionError as exc:
                doc.file.delete(save=False)
                form.add_error("file", str(exc))
            else:
                doc.save()
                if doc.has_text:
                    messages.success(request, f"{doc.original_name} enviado com sucesso.")
                else:
                    messages.warning(
                        request,
                        f"{doc.original_name} foi enviado, mas não tem texto extraível "
                        "(PDF escaneado?). Não será possível resumi-lo.",
                    )
                return redirect("documents:detail", pk=doc.pk)
    else:
        form = DocumentUploadForm()
    return render(request, "documents/upload.html", {"form": form})


@login_required
def document_detail(request, pk):
    doc = get_user_document(request, pk)
    summaries = doc.summaries.filter(owner=request.user)
    return render(request, "documents/detail.html", {"doc": doc, "summaries": summaries})


@login_required
def document_file(request, pk):
    """Entrega o PDF somente ao dono (exibido inline no navegador)."""
    doc = get_user_document(request, pk)
    return FileResponse(
        doc.file.open("rb"),
        content_type="application/pdf",
        filename=doc.original_name,
        as_attachment=request.GET.get("download") == "1",
    )


@login_required
@require_POST
def document_delete(request, pk):
    doc = get_user_document(request, pk)
    name = doc.original_name
    doc.delete()  # o arquivo é removido do disco pelo sinal post_delete
    messages.success(request, f"{name} foi excluído.")
    return redirect("documents:list")
