# Integracao com o LLM (Gemini).
#
# As views usam so essas duas funcoes:
#   summarize_single(texto)
#   summarize_multi([(nome_do_pdf, texto), ...])
# Se der qualquer erro, elas levantam LLMError com uma mensagem que pode
# ir direto pra tela.
#
# Com LLM_PROVIDER=mock no .env nao chama API nenhuma, so devolve um texto
# fixo. Bom pra testar as telas sem gastar a cota do Gemini.

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings

logger = logging.getLogger(__name__)

# Entradas maiores são resumidas em blocos; estes limites aguardam medição com PDFs reais.
MAX_INPUT_CHARS = 100_000
CHUNK_SIZE_CHARS = 20_000
MAX_DOCUMENT_CHUNKS = 20
MAX_PARALLEL_CHUNKS = 4

SYSTEM_PROMPT = (
    "Você é um assistente que resume documentos em português do Brasil. "
    "Seja fiel ao conteúdo, não invente informações e use uma linguagem clara."
)

SINGLE_PROMPT = """Resuma o documento abaixo.
Estrutura da resposta:
1. Um parágrafo com a ideia central.
2. Os pontos principais em tópicos.
3. Uma conclusão curta.

DOCUMENTO:
{text}
"""

MULTI_PROMPT = """Abaixo estão {n} documentos (ou resumos deles).
Escreva um RESUMO INTEGRADO que:
1. Apresente o tema comum entre eles.
2. Destaque os pontos principais de cada um.
3. Aponte semelhanças, diferenças e complementaridades.
4. Termine com uma conclusão geral.

{docs}
"""

LONG_DOCUMENT_CHUNK_PROMPT = """Resuma o trecho {chunk_number} de {total_chunks} do documento.
Preserve os fatos, conceitos e detalhes importantes deste trecho, sem inventar informações.

TRECHO DO DOCUMENTO:
{text}
"""

LONG_DOCUMENT_FINAL_PROMPT = """Produza um resumo completo do documento com base nos resumos parciais abaixo.
Organize a resposta com uma ideia central, pontos principais e uma conclusão curta.
Combine informações repetidas, preserve os detalhes relevantes e não invente conteúdo.
{truncation_note}

RESUMOS PARCIAIS:
{partial_summaries}
"""


@dataclass
class SummaryResult:
    content: str
    model: str
    duration_ms: int


class LLMError(Exception):
    pass


def summarize_single(text):
    if not text or not text.strip():
        raise LLMError("O documento não possui texto para resumir.")
    if len(text) <= MAX_INPUT_CHARS:
        return gerar(SINGLE_PROMPT.format(text=text))
    return _summarize_long_document(text)


def _summarize_document_chunk(task):
    chunk_number, total_chunks, text = task
    prompt = LONG_DOCUMENT_CHUNK_PROMPT.format(
        chunk_number=chunk_number,
        total_chunks=total_chunks,
        text=text,
    )
    return gerar(prompt).content


def _summarize_long_document(text):
    started_at = time.perf_counter()
    max_document_chars = CHUNK_SIZE_CHARS * MAX_DOCUMENT_CHUNKS
    bounded_text = text[:max_document_chars]
    chunks = [
        bounded_text[offset : offset + CHUNK_SIZE_CHARS]
        for offset in range(0, len(bounded_text), CHUNK_SIZE_CHARS)
    ]
    chunk_tasks = [
        (chunk_number, len(chunks), chunk_text)
        for chunk_number, chunk_text in enumerate(chunks, start=1)
    ]

    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL_CHUNKS, len(chunk_tasks))) as executor:
        chunk_summaries = list(executor.map(_summarize_document_chunk, chunk_tasks))

    partial_summaries = "\n\n".join(
        f"RESUMO PARCIAL {chunk_number}:\n{summary}"
        for chunk_number, summary in enumerate(chunk_summaries, start=1)
    )
    partial_summaries = cortar(partial_summaries, MAX_INPUT_CHARS)
    truncated = len(text) > len(bounded_text)
    truncation_note = ""
    if truncated:
        truncation_note = (
            "\nNota: o documento excedeu o limite de processamento; "
            f"foram analisados somente os primeiros {MAX_DOCUMENT_CHUNKS} trechos."
        )

    final_prompt = LONG_DOCUMENT_FINAL_PROMPT.format(
        truncation_note=truncation_note,
        partial_summaries=partial_summaries,
    )
    final_result = gerar(final_prompt)
    content = final_result.content
    if truncated:
        content += (
            "\n\n[O texto do documento excedeu o limite de processamento; "
            f"foram considerados apenas os primeiros {MAX_DOCUMENT_CHUNKS} trechos.]"
        )

    return SummaryResult(
        content=content,
        model=final_result.model,
        duration_ms=int((time.perf_counter() - started_at) * 1000),
    )


def summarize_multi(items):
    started_at = time.perf_counter()
    items = [(nome, texto) for nome, texto in items if texto and texto.strip()]
    if len(items) < 2:
        raise LLMError("Selecione pelo menos dois documentos com texto.")

    items = [
        (name, _summarize_long_document(text).content if len(text) > MAX_INPUT_CHARS else text)
        for name, text in items
    ]
    limite = MAX_INPUT_CHARS // len(items)
    partes = []
    for document_number, (name, text) in enumerate(items, start=1):
        partes.append(f"=== DOCUMENTO {document_number}: {name} ===\n{cortar(text, limite)}")

    prompt = MULTI_PROMPT.format(n=len(items), docs="\n\n".join(partes))
    result = gerar(prompt)
    return SummaryResult(
        content=result.content,
        model=result.model,
        duration_ms=int((time.perf_counter() - started_at) * 1000),
    )


def cortar(texto, limite=MAX_INPUT_CHARS):
    if len(texto) <= limite:
        return texto
    return texto[:limite] + "\n[...texto truncado...]"


def _status_code(error):
    status_code = getattr(error, "code", None) or getattr(error, "status_code", None)
    try:
        return int(status_code)
    except (TypeError, ValueError):
        return None


def _is_timeout_error(error):
    return isinstance(error, TimeoutError) or any(
        "timeout" in error_type.__name__.lower() for error_type in type(error).__mro__
    )


def _error_message(provider, error):
    if provider != "gemini":
        return "Não foi possível gerar o resumo agora. Tente novamente em instantes."

    status_code = _status_code(error)
    if status_code == 429:
        return "Limite de uso da IA atingido. Tente de novo em alguns minutos."
    if _is_timeout_error(error) or status_code in (408, 504):
        return "A IA demorou demais pra responder."

    provider_message = str(getattr(error, "message", "") or error).lower()
    invalid_key_message = "api key" in provider_message and any(
        marker in provider_message for marker in ("invalid", "not valid", "missing")
    )
    if status_code in (400, 401, 403) and (status_code != 400 or invalid_key_message):
        return "Chave da API inválida. Avise o administrador."
    if invalid_key_message:
        return "Chave da API inválida. Avise o administrador."

    return "Não foi possível gerar o resumo agora. Tente novamente em instantes."


def _log_provider_exception(provider, error):
    message = f"{type(error).__name__}: {error}"
    api_key = settings.LLM_API_KEY
    if api_key:
        message = message.replace(api_key, "[REDACTED]")

    safe_error = RuntimeError(message)
    safe_error.__traceback__ = error.__traceback__
    try:
        raise safe_error from None
    except RuntimeError:
        logger.exception("Erro ao chamar o LLM (%s)", provider)


def _reason_value(reason):
    value = getattr(reason, "value", reason)
    return str(value).rsplit(".", 1)[-1].upper()


def _is_blocked_response(response):
    feedback = getattr(response, "prompt_feedback", None)
    block_reason = _reason_value(getattr(feedback, "block_reason", None))
    if block_reason not in {
        "",
        "0",
        "NONE",
        "UNSPECIFIED",
        "BLOCK_REASON_UNSPECIFIED",
    }:
        return True

    blocked_finish_reasons = {
        "SAFETY",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT",
        "IMAGE_RECITATION",
        "MODEL_ARMOR",
    }
    return any(
        _reason_value(getattr(candidate, "finish_reason", None)) in blocked_finish_reasons
        for candidate in (getattr(response, "candidates", None) or [])
    )


def gerar(prompt):
    provider = settings.LLM_PROVIDER
    if provider == "mock":
        chamar = chamar_mock
    elif provider == "gemini":
        chamar = chamar_gemini
    else:
        raise LLMError(f"Provedor de LLM desconhecido: {provider}. Verifique o .env.")

    inicio = time.perf_counter()
    max_attempts = 2 if provider == "gemini" else 1
    for attempt in range(max_attempts):
        try:
            content, model = chamar(prompt)
            break
        except LLMError:
            raise
        except Exception as error:
            status_code = _status_code(error)
            if provider == "gemini" and attempt == 0 and status_code is not None and 500 <= status_code <= 599:
                _log_provider_exception(provider, error)
                continue

            _log_provider_exception(provider, error)
            raise LLMError(_error_message(provider, error)) from error
    duration_ms = int((time.perf_counter() - inicio) * 1000)

    if not content or not content.strip():
        raise LLMError("O modelo retornou uma resposta vazia. Tente novamente.")

    logger.info("Resumo gerado por %s em %d ms", model, duration_ms)
    return SummaryResult(content=content.strip(), model=model, duration_ms=duration_ms)


def chamar_mock(prompt):
    time.sleep(0.5)  # finge que demorou
    texto = (
        "**[Resumo de teste - LLM_PROVIDER=mock]**\n\n"
        "Esse texto é fixo, serve só pra testar o sistema sem chamar o LLM. "
        "Pra gerar resumo de verdade configure LLM_PROVIDER e LLM_API_KEY no .env.\n\n"
        f"Tamanho do prompt: {len(prompt)} caracteres."
    )
    return texto, "mock"


def chamar_gemini(prompt):
    if not settings.LLM_API_KEY:
        raise LLMError("Chave da API inválida. Avise o administrador.")
    if not settings.LLM_MODEL:
        raise LLMError("Configure LLM_MODEL para usar o Gemini.")

    from google import genai

    client = genai.Client(
        api_key=settings.LLM_API_KEY,
        http_options={"timeout": settings.LLM_TIMEOUT * 1000},
    )
    response = client.models.generate_content(
        model=settings.LLM_MODEL,
        contents=prompt,
        config={"system_instruction": SYSTEM_PROMPT},
    )
    if _is_blocked_response(response):
        raise LLMError("A resposta foi bloqueada pelo filtro de segurança. Tente reformular o pedido.")
    return response.text, settings.LLM_MODEL
