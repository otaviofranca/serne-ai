from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from documents.models import Document
from documents.tests import TempStorageMixin, make_pdf_bytes

from .models import Summary


@override_settings(LLM_PROVIDER="mock")
class SummaryFlowTests(TempStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("u", "u@example.com", "SenhaForte!2026", full_name="U")
        self.client.force_login(self.user)
        for name in ("a.pdf", "b.pdf"):
            self.client.post(
                reverse("documents:upload"),
                {"file": SimpleUploadedFile(name, make_pdf_bytes(f"Texto de {name}"))},
            )
        self.docs = list(Document.objects.order_by("pk"))

    def test_single_summary(self):
        resp = self.client.post(reverse("summaries:create_single", args=[self.docs[0].pk]))
        summary = Summary.objects.get()
        self.assertRedirects(resp, reverse("summaries:detail", args=[summary.pk]))
        self.assertEqual(summary.kind, Summary.Kind.SINGLE)
        self.assertEqual(list(summary.documents.all()), [self.docs[0]])

    def test_multi_summary(self):
        resp = self.client.post(
            reverse("summaries:create_multi"),
            {"document_ids": [d.pk for d in self.docs]},
        )
        summary = Summary.objects.get()
        self.assertRedirects(resp, reverse("summaries:detail", args=[summary.pk]))
        self.assertEqual(summary.kind, Summary.Kind.MULTI)
        self.assertEqual(summary.documents.count(), 2)

    def test_multi_requires_two_documents(self):
        self.client.post(reverse("summaries:create_multi"), {"document_ids": [self.docs[0].pk]})
        self.assertFalse(Summary.objects.exists())

    def test_multi_rejects_other_users_document(self):
        other = User.objects.create_user("x", "x@example.com", "SenhaForte!2026", full_name="X")
        self.client.force_login(other)
        self.client.post(
            reverse("summaries:create_multi"),
            {"document_ids": [d.pk for d in self.docs]},
        )
        self.assertFalse(Summary.objects.exists())
