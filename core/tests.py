from django.test import TestCase
from django.urls import reverse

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
