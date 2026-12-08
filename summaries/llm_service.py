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
from dataclasses import dataclass

from django.conf import settings

logger = logging.getLogger(__name__)

# Limites medidos com o gemini-3.5-flash-lite (ver docs/tempos.md).
# O modelo aceita o texto inteiro numa chamada so: 216 mil caracteres
# levaram de 7 a 14 s. Dividir em blocos gerava ate 21 chamadas e
# estourava os 30 s ou o limite de pedidos por minuto do plano gratis.
MAX_INPUT_CHARS = 400_000  # uns 130 paginas cheias
MAX_OUTPUT_TOKENS = 2048   # resumo longo demais tambem demora
MIN_RETRY_SECONDS = 5      # so tenta de novo se ainda sobrar esse tempo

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
    return gerar(SINGLE_PROMPT.format(text=cortar(text)))


def summarize_multi(items):
    items = [(nome, texto) for nome, texto in items if texto and texto.strip()]
    if len(items) < 2:
        raise LLMError("Selecione pelo menos dois documentos com texto.")

    # o limite e dividido entre os documentos pra todos caberem numa chamada
    limite = MAX_INPUT_CHARS // len(items)
    partes = []
    for numero, (nome, texto) in enumerate(items, start=1):
        partes.append(f"=== DOCUMENTO {numero}: {nome} ===\n{cortar(texto, limite)}")

    prompt = MULTI_PROMPT.format(n=len(items), docs="\n\n".join(partes))
    return gerar(prompt)


def cortar(texto, limite=MAX_INPUT_CHARS):
    if len(texto) <= limite:
        return texto
    return texto[:limite] + "\n[...o documento continua, mas so o trecho acima foi enviado...]"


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

    # LLM_TIMEOUT e o tempo total do resumo, contando a segunda tentativa.
    # Assim o usuario nunca espera mais que isso (meta < 30 s).
    inicio = time.perf_counter()
    prazo = inicio + settings.LLM_TIMEOUT
    for tentativa in (1, 2):
        restante = prazo - time.perf_counter()
        try:
            content, model = chamar(prompt, restante)
            break
        except LLMError:
            raise
        except Exception as error:
            _log_provider_exception(provider, error)
            status_code = _status_code(error)
            # 503 "alta demanda" do Google costuma passar logo, vale tentar de novo
            erro_temporario = status_code is not None and 500 <= status_code <= 599
            sobra_tempo = prazo - time.perf_counter() >= MIN_RETRY_SECONDS
            if provider == "gemini" and tentativa == 1 and erro_temporario and sobra_tempo:
                continue
            raise LLMError(_error_message(provider, error)) from error
    duration_ms = int((time.perf_counter() - inicio) * 1000)

    if not content or not content.strip():
        raise LLMError("O modelo retornou uma resposta vazia. Tente novamente.")

    logger.info("Resumo gerado por %s em %d ms", model, duration_ms)
    return SummaryResult(content=content.strip(), model=model, duration_ms=duration_ms)


def chamar_mock(prompt, timeout=None):
    time.sleep(0.5)  # finge que demorou
    texto = (
        "**[Resumo de teste - LLM_PROVIDER=mock]**\n\n"
        "Esse texto é fixo, serve só pra testar o sistema sem chamar o LLM. "
        "Pra gerar resumo de verdade configure LLM_PROVIDER e LLM_API_KEY no .env.\n\n"
        f"Tamanho do prompt: {len(prompt)} caracteres."
    )
    return texto, "mock"


def chamar_gemini(prompt, timeout):
    if not settings.LLM_API_KEY:
        raise LLMError("Chave da API inválida. Avise o administrador.")
    if not settings.LLM_MODEL:
        raise LLMError("Configure LLM_MODEL para usar o Gemini.")

    from google import genai

    client = genai.Client(
        api_key=settings.LLM_API_KEY,
        http_options={"timeout": int(timeout * 1000)},  # em milissegundos
    )
    response = client.models.generate_content(
        model=settings.LLM_MODEL,
        contents=prompt,
        config={"system_instruction": SYSTEM_PROMPT, "max_output_tokens": MAX_OUTPUT_TOKENS},
    )
    if _is_blocked_response(response):
        raise LLMError("A resposta foi bloqueada pelo filtro de segurança. Tente reformular o pedido.")
    return response.text, settings.LLM_MODEL
