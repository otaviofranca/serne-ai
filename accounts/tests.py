from django.test import TestCase
from django.urls import reverse

from .models import User


class RegisterLoginTests(TestCase):
    def test_register_creates_user_and_logs_in(self):
        resp = self.client.post(reverse("accounts:register"), {
            "full_name": "Maria Silva",
            "username": "maria",
            "email": "maria@example.com",
            "password1": "SenhaForte!2026",
            "password2": "SenhaForte!2026",
        })
        self.assertRedirects(resp, reverse("core:dashboard"))
        user = User.objects.get(username="maria")
        self.assertIsNotNone(user.date_joined)
        self.assertNotEqual(user.password, "SenhaForte!2026")  # senha com hash

    def test_register_requires_full_name_and_email(self):
        resp = self.client.post(reverse("accounts:register"), {
            "username": "joao",
            "password1": "SenhaForte!2026",
            "password2": "SenhaForte!2026",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="joao").exists())

    def test_dashboard_requires_login(self):
        # visitante em / ve a landing page, nao o dashboard
        resp = self.client.get(reverse("core:dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "core/landing.html")
        self.assertTemplateNotUsed(resp, "core/dashboard.html")

    def test_profile_edit(self):
        user = User.objects.create_user("ana", "ana@example.com", "SenhaForte!2026", full_name="Ana")
        self.client.force_login(user)
        resp = self.client.post(reverse("accounts:profile"), {
            "full_name": "Ana Souza", "email": "ana@example.com", "bio": "Olá",
        })
        self.assertRedirects(resp, reverse("accounts:profile"))
        user.refresh_from_db()
        self.assertEqual(user.full_name, "Ana Souza")
