from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from django.views.defaults import permission_denied, server_error

from accounts.models import User


class LayoutBaseTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "ana", "ana@x.com", "Senha!2345", full_name="Ana Souza"
        )

    def link_ativo(self, html, url):
        # acha a tag <a class="nav-link"> que aponta pra url e diz se ela esta ativa
        # (o logo tambem aponta pro inicio, por isso filtra por nav-link)
        pos = 0
        while (pos := html.find(f'href="{url}"', pos + 1)) != -1:
            tag = html[html.rindex("<a", 0, pos):html.index(">", pos)]
            if "nav-link" in tag:
                return "active" in tag and 'aria-current="page"' in tag
        raise AssertionError(f"link {url} nao esta no menu")

    def test_menu_marca_pagina_atual(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("core:dashboard")).content.decode()
        self.assertTrue(self.link_ativo(html, reverse("core:dashboard")))
        self.assertFalse(self.link_ativo(html, reverse("documents:list")))

    def test_enviar_pdf_nao_marca_meus_documentos(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("documents:upload")).content.decode()
        self.assertTrue(self.link_ativo(html, reverse("documents:upload")))
        self.assertFalse(self.link_ativo(html, reverse("documents:list")))

    def test_menu_do_usuario(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("core:dashboard"))
        self.assertContains(resp, "Ana Souza")
        self.assertContains(resp, reverse("accounts:profile"))
        self.assertContains(resp, reverse("accounts:password_change"))
        self.assertContains(resp, reverse("accounts:logout"))

    def test_visitante_ve_entrar_e_criar_conta(self):
        resp = self.client.get(reverse("accounts:login"))
        self.assertContains(resp, "Criar conta")
        self.assertNotContains(resp, reverse("accounts:logout"))

    def test_mensagem_aparece_como_toast(self):
        resp = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Bruno Lima",
                "username": "bruno",
                "email": "bruno@x.com",
                "password1": "Senha!2345",
                "password2": "Senha!2345",
            },
            follow=True,
        )
        self.assertContains(resp, 'class="toast toast-serne toast-success"')

    def test_rodape_com_link_do_repositorio(self):
        resp = self.client.get(reverse("accounts:login"))
        self.assertContains(resp, "https://github.com/otaviofranca/serne-ai")


class LandingPageTests(TestCase):
    def test_visitante_ve_landing(self):
        resp = self.client.get(reverse("core:dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "core/landing.html")
        self.assertContains(resp, "Como funciona")
        self.assertContains(resp, reverse("accounts:register"))
        self.assertContains(resp, reverse("accounts:login"))

    def test_logado_ve_dashboard(self):
        user = User.objects.create_user("ana", "ana@x.com", "Senha!2345", full_name="Ana")
        self.client.force_login(user)
        resp = self.client.get(reverse("core:dashboard"))
        self.assertTemplateUsed(resp, "core/dashboard.html")
        self.assertTemplateNotUsed(resp, "core/landing.html")

    def test_paginas_internas_continuam_exigindo_login(self):
        for nome in ["documents:list", "documents:upload", "summaries:list", "accounts:profile"]:
            resp = self.client.get(reverse(nome))
            self.assertEqual(resp.status_code, 302, nome)
            self.assertIn(reverse("accounts:login"), resp.url)


class PaginasDeErroTests(TestCase):
    """Os testes rodam com DEBUG=False, entao as paginas de erro reais aparecem."""

    def test_404_no_visual_do_sistema(self):
        resp = self.client.get("/nao-existe/")
        self.assertEqual(resp.status_code, 404)
        self.assertTemplateUsed(resp, "404.html")
        self.assertContains(resp, "Página não encontrada", status_code=404)
        self.assertContains(resp, "Voltar ao início", status_code=404)

    def test_403_no_visual_do_sistema(self):
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        resp = permission_denied(request, PermissionDenied())
        self.assertEqual(resp.status_code, 403)
        self.assertIn("Você não tem acesso a esta página", resp.content.decode())

    def test_500_nao_usa_banco_nem_usuario(self):
        request = RequestFactory().get("/")
        # sem request.user de proposito: o 500 nao pode depender dele
        with self.assertNumQueries(0):
            resp = server_error(request)
        self.assertEqual(resp.status_code, 500)
        self.assertIn("Algo deu errado aqui", resp.content.decode())

    def test_falha_de_csrf_mostra_pagina_propria(self):
        client = Client(enforce_csrf_checks=True)
        resp = client.post(reverse("accounts:login"), {"username": "ana", "password": "x"})
        self.assertEqual(resp.status_code, 403)
        self.assertTemplateUsed(resp, "csrf_failure.html")
        self.assertContains(resp, "O formulário expirou", status_code=403)


class HealthTests(TestCase):
    def test_health_responde_ok_sem_login(self):
        resp = self.client.get("/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, b"ok")

    def test_health_avisa_quando_o_banco_falha(self):
        with patch("core.views.connection.cursor", side_effect=Exception("banco fora")):
            resp = self.client.get("/health/")
        self.assertEqual(resp.status_code, 503)
