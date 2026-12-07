import shutil
import tempfile

import pymupdf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User

from .models import Document


def make_pdf_bytes(text="Conteúdo de teste do PDF."):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    data = pdf.tobytes()
    pdf.close()
    return data


class TempStorageMixin:
    """Grava os PDFs de teste numa pasta temporária, apagada no final."""

    def setUp(self):
        super().setUp()
        self.tmpdir = tempfile.mkdtemp()
        self.override = override_settings(PRIVATE_STORAGE_ROOT=self.tmpdir)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmpdir, ignore_errors=True)
        super().tearDown()


class UploadTests(TempStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("u1", "u1@example.com", "SenhaForte!2026", full_name="U1")
        self.client.force_login(self.user)

    def upload(self, name, content):
        return self.client.post(
            reverse("documents:upload"),
            {"file": SimpleUploadedFile(name, content, content_type="application/pdf")},
        )

    def test_valid_pdf_is_saved_with_text(self):
        resp = self.upload("relatorio.pdf", make_pdf_bytes("Olá mundo"))
        doc = Document.objects.get()
        self.assertRedirects(resp, reverse("documents:detail", args=[doc.pk]))
        self.assertEqual(doc.owner, self.user)
        self.assertEqual(doc.page_count, 1)
        self.assertIn("Olá mundo", doc.extracted_text)
        self.assertTrue(doc.file.path.startswith(self.tmpdir))

    def test_wrong_extension_is_rejected(self):
        self.upload("foto.png", make_pdf_bytes())
        self.assertFalse(Document.objects.exists())

    def test_fake_pdf_is_rejected(self):
        self.upload("falso.pdf", b"isto nao e um pdf")
        self.assertFalse(Document.objects.exists())

    @override_settings(MAX_PDF_UPLOAD_SIZE=100)
    def test_file_over_limit_is_rejected(self):
        self.upload("grande.pdf", make_pdf_bytes())
        self.assertFalse(Document.objects.exists())


class OwnershipTests(TempStorageMixin, TestCase):
    """Um usuário NUNCA pode ver/baixar/excluir documento de outro."""

    def setUp(self):
        super().setUp()
        self.alice = User.objects.create_user("alice", "a@example.com", "SenhaForte!2026", full_name="Alice")
        self.bob = User.objects.create_user("bob", "b@example.com", "SenhaForte!2026", full_name="Bob")
        self.client.force_login(self.alice)
        self.client.post(
            reverse("documents:upload"),
            {"file": SimpleUploadedFile("a.pdf", make_pdf_bytes(), content_type="application/pdf")},
        )
        self.doc = Document.objects.get()
        self.client = self.client_class()  # navegador "limpo" para o Bob
        self.client.force_login(self.bob)

    def test_other_user_gets_404(self):
        for name in ("documents:detail", "documents:file"):
            resp = self.client.get(reverse(name, args=[self.doc.pk]))
            self.assertEqual(resp.status_code, 404, name)
        resp = self.client.post(reverse("documents:delete", args=[self.doc.pk]))
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(Document.objects.filter(pk=self.doc.pk).exists())

    def test_list_shows_only_own_documents(self):
        resp = self.client.get(reverse("documents:list"))
        self.assertNotContains(resp, "a.pdf")
