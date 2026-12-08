from django import forms
from django.conf import settings
from django.template.defaultfilters import filesizeformat

from core.forms import BootstrapFormMixin


class DocumentUploadForm(BootstrapFormMixin, forms.Form):
    file = forms.FileField(
        label="Arquivo PDF",
        widget=forms.ClearableFileInput(
            attrs={
                "accept": "application/pdf,.pdf",
                "class": "upload-file-input",
                "data-max-size": settings.MAX_PDF_UPLOAD_SIZE,
            }
        ),
    )

    def clean_file(self):
        f = self.cleaned_data["file"]
        max_size = settings.MAX_PDF_UPLOAD_SIZE

        # 1) Extensão
        if not f.name.lower().endswith(".pdf"):
            raise forms.ValidationError("Envie um arquivo com extensão .pdf.")

        # 2) Tamanho
        if f.size > max_size:
            raise forms.ValidationError(
                f"O arquivo tem {filesizeformat(f.size)}; o limite é {filesizeformat(max_size)}."
            )
        if f.size == 0:
            raise forms.ValidationError("O arquivo está vazio.")

        # 3) Conteúdo: todo PDF começa com os bytes "%PDF-"
        header = f.read(5)
        f.seek(0)
        if header != b"%PDF-":
            raise forms.ValidationError("O arquivo não é um PDF válido.")

        return f
