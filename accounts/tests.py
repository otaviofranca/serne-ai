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


class EmailUnicoTests(TestCase):
    """E-mail nao pode repetir, mesmo mudando maiusculas/minusculas."""

    dados = {
        "full_name": "Ana Lima",
        "username": "ana",
        "email": "Ana@Example.com",
        "password1": "SenhaForte!2026",
        "password2": "SenhaForte!2026",
    }

    def test_email_salvo_em_minusculo(self):
        self.client.post(reverse("accounts:register"), self.dados)
        self.assertEqual(User.objects.get(username="ana").email, "ana@example.com")

    def test_cadastro_recusa_email_com_outra_caixa(self):
        User.objects.create_user("outra", "ana@example.com", "SenhaForte!2026", full_name="Outra")
        resp = self.client.post(reverse("accounts:register"), self.dados)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="ana").exists())
        self.assertContains(resp, "Já existe uma conta com esse e-mail.")

    def test_erro_mantem_o_que_foi_digitado(self):
        User.objects.create_user("outra", "ana@example.com", "SenhaForte!2026", full_name="Outra")
        resp = self.client.post(reverse("accounts:register"), self.dados)
        self.assertContains(resp, 'value="Ana Lima"')
        self.assertContains(resp, 'value="ana"')
        self.assertContains(resp, "is-invalid")

    def test_perfil_recusa_email_de_outro_usuario(self):
        User.objects.create_user("outra", "outra@example.com", "SenhaForte!2026", full_name="Outra")
        ana = User.objects.create_user("ana", "ana@example.com", "SenhaForte!2026", full_name="Ana")
        self.client.force_login(ana)
        resp = self.client.post(reverse("accounts:profile"), {
            "full_name": "Ana", "email": "OUTRA@example.com",
        })
        self.assertEqual(resp.status_code, 200)
        ana.refresh_from_db()
        self.assertEqual(ana.email, "ana@example.com")

    def test_perfil_aceita_o_proprio_email(self):
        ana = User.objects.create_user("ana", "ana@example.com", "SenhaForte!2026", full_name="Ana")
        self.client.force_login(ana)
        resp = self.client.post(reverse("accounts:profile"), {
            "full_name": "Ana", "email": "Ana@Example.com",
        })
        self.assertRedirects(resp, reverse("accounts:profile"))
        ana.refresh_from_db()
        self.assertEqual(ana.email, "ana@example.com")


class TelasLoginCadastroTests(TestCase):
    def test_login_tem_botao_de_mostrar_senha(self):
        resp = self.client.get(reverse("accounts:login"))
        self.assertContains(resp, 'data-toggle-password="id_password"')

    def test_cadastro_tem_botao_nas_duas_senhas(self):
        resp = self.client.get(reverse("accounts:register"))
        self.assertContains(resp, 'data-toggle-password="id_password1"')
        self.assertContains(resp, 'data-toggle-password="id_password2"')

    def test_login_errado_mostra_erro_e_mantem_usuario(self):
        User.objects.create_user("ana", "ana@example.com", "SenhaForte!2026", full_name="Ana")
        resp = self.client.post(reverse("accounts:login"), {"username": "ana", "password": "errada"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "alert-danger")
        self.assertContains(resp, 'value="ana"')
