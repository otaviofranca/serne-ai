import uuid

from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .storage import private_storage


def pdf_upload_path(instance, filename):
    # Nome aleatório: o nome original fica só no banco (original_name)
    return f"user_{instance.owner_id}/{uuid.uuid4().hex}.pdf"


class Document(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="documents",
        verbose_name="dono",
    )
    original_name = models.CharField("nome original", max_length=255)
    file = models.FileField("arquivo", storage=private_storage, upload_to=pdf_upload_path)
    size = models.PositiveBigIntegerField("tamanho (bytes)")
    page_count = models.PositiveIntegerField("páginas", default=0)
    extracted_text = models.TextField("texto extraído", blank=True)
    uploaded_at = models.DateTimeField("enviado em", auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        verbose_name = "documento"

    def __str__(self):
        return self.original_name

    @property
    def has_text(self):
        return bool(self.extracted_text.strip())

    @property
    def size_mb(self):
        return self.size / (1024 * 1024)


@receiver(post_delete, sender=Document)
def delete_file_from_disk(sender, instance, **kwargs):
    """Remove o PDF do disco quando o registro é apagado."""
    if instance.file:
        instance.file.delete(save=False)
