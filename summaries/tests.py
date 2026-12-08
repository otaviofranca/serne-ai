from unittest.mock import Mock, patch

import httpx2
from google.genai import errors as genai_errors
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from documents.models import Document
from documents.tests import TempStorageMixin, make_pdf_bytes

from . import llm_service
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

    def create_summary(self, kind, content):
        summary = Summary.objects.create(
            owner=self.user,
            kind=kind,
            content=content,
            model_name="test-model",
            duration_ms=1200,
        )
        summary.documents.add(self.docs[0])
        return summary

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

    def test_summary_detail_renders_markdown_without_raw_script_html(self):
        summary = self.create_summary(
            Summary.Kind.SINGLE,
            "# Resumo seguro\n\n**Ponto principal**\n\n"
            "<script>alert('xss')</script>\n\n"
            '<img src="x" onerror="alert(1)">\n\n[link inseguro](javascript:alert(1))',
        )

        response = self.client.get(reverse("summaries:detail", args=[summary.pk]))

        self.assertContains(response, "<h1>Resumo seguro</h1>", html=True)
        self.assertContains(response, "<strong>Ponto principal</strong>", html=True)
        self.assertNotContains(response, "<script>alert('xss')</script>")
        self.assertNotContains(response, '<img src="x"')
        self.assertNotContains(response, 'onerror="alert(1)"')
        self.assertNotContains(response, 'href="javascript:')

    def test_summary_markdown_download_is_available_to_owner(self):
        summary = self.create_summary(Summary.Kind.SINGLE, "# Download me\n\nSummary text.")

        response = self.client.get(reverse("summaries:download", args=[summary.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/markdown"))
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertIn(f"resumo-{summary.pk}.md", response["Content-Disposition"])
        self.assertEqual(response.content.decode(), summary.content)

    def test_other_user_cannot_download_summary_markdown(self):
        summary = self.create_summary(Summary.Kind.SINGLE, "Private summary")
        other = User.objects.create_user("summary-other", "other@example.com", "SenhaForte!2026")
        other_client = self.client_class()
        other_client.force_login(other)

        detail_response = other_client.get(reverse("summaries:detail", args=[summary.pk]))
        download_response = other_client.get(reverse("summaries:download", args=[summary.pk]))
        delete_response = other_client.post(reverse("summaries:delete", args=[summary.pk]))

        self.assertEqual(detail_response.status_code, 404)
        self.assertEqual(download_response.status_code, 404)
        self.assertEqual(delete_response.status_code, 404)
        self.assertTrue(Summary.objects.filter(pk=summary.pk).exists())

    @override_settings(
        LLM_PROVIDER="gemini",
        LLM_API_KEY="test-api-key",
        LLM_MODEL="gemini-3.5-flash-lite",
        LLM_TIMEOUT=17,
    )
    def test_gemini_provider_summarizes_single_and_multiple_documents(self):
        with patch("google.genai.Client") as client_class:
            client = client_class.return_value
            client.models.generate_content.side_effect = [
                Mock(text="Resumo individual", prompt_feedback=None, candidates=[]),
                Mock(text="Resumo integrado", prompt_feedback=None, candidates=[]),
            ]

            single = llm_service.summarize_single("Texto do documento individual.")
            multi = llm_service.summarize_multi(
                [("a.pdf", "Texto A."), ("b.pdf", "Texto B.")]
            )

        self.assertEqual(client_class.call_count, 2)
        for client_call in client_class.call_args_list:
            self.assertEqual(client_call.kwargs["api_key"], "test-api-key")
            self.assertEqual(client_call.kwargs["http_options"], {"timeout": 17_000})
        self.assertEqual(single.content, "Resumo individual")
        self.assertEqual(multi.content, "Resumo integrado")
        self.assertEqual(single.model, "gemini-3.5-flash-lite")
        self.assertEqual(multi.model, "gemini-3.5-flash-lite")
        calls = client.models.generate_content.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].kwargs["contents"], llm_service.SINGLE_PROMPT.format(
            text="Texto do documento individual."
        ))
        self.assertEqual(calls[0].kwargs["config"], {
            "system_instruction": llm_service.SYSTEM_PROMPT,
        })
        self.assertEqual(calls[1].kwargs["model"], "gemini-3.5-flash-lite")

    @override_settings(LLM_PROVIDER="gemini", LLM_API_KEY="", LLM_MODEL="")
    def test_gemini_provider_requires_private_configuration(self):
        with patch("google.genai.Client") as client_class:
            with self.assertRaisesMessage(
                llm_service.LLMError,
                "Chave da API inválida. Avise o administrador.",
            ):
                llm_service.chamar_gemini("Resumo este texto.")

        client_class.assert_not_called()

    @override_settings(
        LLM_PROVIDER="gemini",
        LLM_API_KEY="test-api-key",
        LLM_MODEL="gemini-3.5-flash-lite",
    )
    def test_invalid_api_key_returns_safe_error_and_redacts_logs(self):
        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.side_effect = genai_errors.ClientError(
                403,
                {"error": {"message": "API key not valid: test-api-key"}},
            )
            with self.assertLogs("summaries.llm_service", level="ERROR") as captured_logs:
                with self.assertRaisesMessage(
                    llm_service.LLMError,
                    "Chave da API inválida. Avise o administrador.",
                ):
                    llm_service.summarize_single("Texto do documento.")

        self.assertNotIn("test-api-key", "\n".join(captured_logs.output))

    @override_settings(
        LLM_PROVIDER="gemini",
        LLM_API_KEY="test-api-key",
        LLM_MODEL="gemini-3.5-flash-lite",
    )
    def test_quota_error_returns_safe_message(self):
        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.side_effect = genai_errors.ClientError(
                429,
                {"error": {"message": "quota exceeded"}},
            )
            with self.assertLogs("summaries.llm_service", level="ERROR"):
                with self.assertRaisesMessage(
                    llm_service.LLMError,
                    "Limite de uso da IA atingido. Tente de novo em alguns minutos.",
                ):
                    llm_service.summarize_single("Texto do documento.")

    @override_settings(
        LLM_PROVIDER="gemini",
        LLM_API_KEY="test-api-key",
        LLM_MODEL="gemini-3.5-flash-lite",
    )
    def test_timeout_returns_safe_message(self):
        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.side_effect = httpx2.ReadTimeout(
                "request timed out"
            )
            with self.assertLogs("summaries.llm_service", level="ERROR"):
                with self.assertRaisesMessage(
                    llm_service.LLMError,
                    "A IA demorou demais pra responder.",
                ):
                    llm_service.summarize_single("Texto do documento.")

    @override_settings(
        LLM_PROVIDER="gemini",
        LLM_API_KEY="test-api-key",
        LLM_MODEL="gemini-3.5-flash-lite",
    )
    def test_server_error_is_retried_only_once(self):
        server_error = genai_errors.ServerError(
            503,
            {"error": {"message": "temporary failure: test-api-key"}},
        )
        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.side_effect = [
                server_error,
                server_error,
            ]
            with self.assertLogs("summaries.llm_service", level="ERROR") as captured_logs:
                with self.assertRaisesMessage(
                    llm_service.LLMError,
                    "Não foi possível gerar o resumo agora. Tente novamente em instantes.",
                ):
                    llm_service.summarize_single("Texto do documento.")

        self.assertEqual(client_class.return_value.models.generate_content.call_count, 2)
        self.assertNotIn("test-api-key", "\n".join(captured_logs.output))

    @override_settings(
        LLM_PROVIDER="gemini",
        LLM_API_KEY="test-api-key",
        LLM_MODEL="gemini-3.5-flash-lite",
    )
    def test_safety_block_and_empty_response_are_safe(self):
        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.return_value = Mock(
                text=None,
                prompt_feedback=Mock(block_reason="SAFETY"),
                candidates=[],
            )
            with self.assertRaisesMessage(llm_service.LLMError, "A resposta foi bloqueada"):
                llm_service.summarize_single("Texto do documento.")

        with patch("google.genai.Client") as client_class:
            client_class.return_value.models.generate_content.return_value = Mock(
                text="   ",
                prompt_feedback=None,
                candidates=[],
            )
            with self.assertRaisesMessage(llm_service.LLMError, "resposta vazia"):
                llm_service.summarize_single("Texto do documento.")

    def test_summary_list_filters_by_kind_and_shows_preview_metadata(self):
        single = self.create_summary(
            Summary.Kind.SINGLE,
            "Primeira linha\nSegunda linha\nTerceira linha\nLinha fora da prévia",
        )
        integrated = self.create_summary(Summary.Kind.MULTI, "Resumo integrado")

        resp = self.client.get(reverse("summaries:list"), {"kind": Summary.Kind.SINGLE})

        self.assertEqual(resp.context["page_obj"].paginator.count, 1)
        self.assertContains(resp, f'href="{reverse("summaries:detail", args=[single.pk])}"')
        self.assertNotContains(resp, f'href="{reverse("summaries:detail", args=[integrated.pk])}"')
        self.assertContains(resp, "a.pdf")
        self.assertContains(resp, "test-model")
        self.assertRegex(resp.content.decode(), r"1[,.]2 s")
        self.assertContains(resp, "Terceira linha")
        self.assertNotContains(resp, "Linha fora da prévia")

    def test_summary_list_is_paginated_by_ten(self):
        for index in range(11):
            self.create_summary(Summary.Kind.SINGLE, f"Resumo {index}")

        first_page = self.client.get(reverse("summaries:list"))
        second_page = self.client.get(reverse("summaries:list"), {"page": 2})

        self.assertEqual(len(first_page.context["summaries"]), 10)
        self.assertEqual(len(second_page.context["summaries"]), 1)

    def test_summary_list_shows_empty_states(self):
        empty_list = self.client.get(reverse("summaries:list"))
        self.assertContains(empty_list, "Nenhum resumo ainda")

        self.create_summary(Summary.Kind.SINGLE, "Resumo individual")
        empty_filter = self.client.get(
            reverse("summaries:list"), {"kind": Summary.Kind.MULTI}
        )
        self.assertContains(empty_filter, "Nenhum resumo encontrado para este tipo")

    def test_long_single_document_is_chunked_and_combined_with_mock(self):
        sample_text = "Texto do PDF. "
        document_text = sample_text * (llm_service.MAX_INPUT_CHARS // len(sample_text) + 1)

        with patch("summaries.llm_service.time.sleep"), patch(
            "summaries.llm_service.chamar_mock", wraps=llm_service.chamar_mock
        ) as mock_provider:
            result = llm_service.summarize_single(document_text)

        prompts = [call.args[0] for call in mock_provider.call_args_list]
        chunk_prompts = [prompt for prompt in prompts if "TRECHO DO DOCUMENTO" in prompt]
        self.assertGreater(len(chunk_prompts), 1)
        self.assertEqual(len(prompts), len(chunk_prompts) + 1)
        final_prompt = next(prompt for prompt in prompts if "RESUMOS PARCIAIS" in prompt)
        partial_positions = [
            final_prompt.index(f"RESUMO PARCIAL {chunk_number}:")
            for chunk_number in range(1, len(chunk_prompts) + 1)
        ]
        self.assertEqual(partial_positions, sorted(partial_positions))
        self.assertIn("Resumo de teste", result.content)

    def test_long_document_chunk_count_is_bounded_and_reported(self):
        document_text = "Texto longo. " * 100

        with (
            patch.object(llm_service, "MAX_INPUT_CHARS", 800),
            patch.object(llm_service, "CHUNK_SIZE_CHARS", 4),
            patch.object(llm_service, "MAX_DOCUMENT_CHUNKS", 2),
            patch("summaries.llm_service.time.sleep"),
            patch("summaries.llm_service.chamar_mock", wraps=llm_service.chamar_mock) as mock_provider,
        ):
            result = llm_service.summarize_single(document_text)

        prompts = [call.args[0] for call in mock_provider.call_args_list]
        chunk_prompts = [prompt for prompt in prompts if "TRECHO DO DOCUMENTO" in prompt]
        final_prompt = next(prompt for prompt in prompts if "RESUMOS PARCIAIS" in prompt)
        self.assertEqual(len(chunk_prompts), 2)
        self.assertIn("excedeu o limite de processamento", final_prompt)
        self.assertIn("foram considerados apenas os primeiros 2 trechos", result.content)

    def test_integrated_summary_chunks_oversized_documents(self):
        with (
            patch.object(llm_service, "MAX_INPUT_CHARS", 50),
            patch.object(llm_service, "CHUNK_SIZE_CHARS", 10),
            patch.object(llm_service, "MAX_DOCUMENT_CHUNKS", 3),
            patch("summaries.llm_service.time.sleep"),
            patch("summaries.llm_service.chamar_mock", wraps=llm_service.chamar_mock) as mock_provider,
        ):
            llm_service.summarize_multi(
                [("long.pdf", "A" * 60), ("short.pdf", "B short text")]
            )

        prompts = [call.args[0] for call in mock_provider.call_args_list]
        self.assertEqual(sum("TRECHO DO DOCUMENTO" in prompt for prompt in prompts), 3)
        self.assertEqual(sum("RESUMOS PARCIAIS" in prompt for prompt in prompts), 1)
        self.assertEqual(sum("Abaixo estão 2 documentos" in prompt for prompt in prompts), 1)
