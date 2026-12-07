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

# por enquanto so corta o texto se for muito grande
# TODO: medir o tempo com PDFs grandes e ajustar esse valor (meta < 30s)
MAX_INPUT_CHARS = 100_000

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
    prompt = SINGLE_PROMPT.format(text=cortar(text))
    return gerar(prompt)


def summarize_multi(items):
    items = [(nome, texto) for nome, texto in items if texto and texto.strip()]
    if len(items) < 2:
        raise LLMError("Selecione pelo menos dois documentos com texto.")

    limite = MAX_INPUT_CHARS // len(items)
    partes = []
    for i, (nome, texto) in enumerate(items, start=1):
        partes.append(f"=== DOCUMENTO {i}: {nome} ===\n{cortar(texto, limite)}")

    prompt = MULTI_PROMPT.format(n=len(items), docs="\n\n".join(partes))
    return gerar(prompt)


def cortar(texto, limite=MAX_INPUT_CHARS):
    if len(texto) <= limite:
        return texto
    return texto[:limite] + "\n[...texto truncado...]"


def gerar(prompt):
    provider = settings.LLM_PROVIDER
    if provider == "mock":
        chamar = chamar_mock
    elif provider == "gemini":
        chamar = chamar_gemini
    else:
        raise LLMError(f"Provedor de LLM desconhecido: {provider}. Verifique o .env.")

    inicio = time.perf_counter()
    try:
        content, model = chamar(prompt)
    except LLMError:
        raise
    except Exception as e:
        # TODO: mensagens diferentes pra chave invalida, cota estourada e timeout
        logger.exception("Erro ao chamar o LLM (%s)", provider)
        raise LLMError("Não foi possível gerar o resumo agora. Tente novamente em instantes.") from e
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
    # TODO: implementar
    # pip install google-genai (colocar no requirements.txt)
    #
    #   from google import genai
    #   client = genai.Client(api_key=settings.LLM_API_KEY)
    #   resp = client.models.generate_content(
    #       model=settings.LLM_MODEL,
    #       contents=prompt,
    #       config={"system_instruction": SYSTEM_PROMPT},
    #   )
    #   return resp.text, settings.LLM_MODEL
    raise LLMError("Integração com o Gemini ainda não foi feita.")
