from django.conf import settings
from django.db import models


class Summary(models.Model):
    class Kind(models.TextChoices):
        SINGLE = "single", "Individual"
        MULTI = "multi", "Integrado"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="summaries",
        verbose_name="dono",
    )
    kind = models.CharField("tipo", max_length=10, choices=Kind.choices)
    documents = models.ManyToManyField(
        "documents.Document", related_name="summaries", verbose_name="documentos"
    )
    content = models.TextField("resumo")
    model_name = models.CharField("modelo de LLM", max_length=100)
    duration_ms = models.PositiveIntegerField("tempo de geração (ms)")
    created_at = models.DateTimeField("criado em", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "resumo"

    def __str__(self):
        return f"Resumo {self.get_kind_display().lower()} #{self.pk}"

    @property
    def duration_s(self):
        return self.duration_ms / 1000
