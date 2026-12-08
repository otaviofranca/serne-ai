# Medições de desempenho

As medições com PDFs representativos e Gemini em produção ainda não foram feitas. Elas exigem os três arquivos de teste e acesso ao ambiente/API de produção. Os testes com `LLM_PROVIDER=mock` validam o fluxo de blocos, mas não medem a latência do Gemini e não comprovam a meta de 30 segundos.

| Caso | PDF | Provedor/ambiente | Duração | Status |
|---|---|---|---|---|
| Pequeno | A definir | Gemini em produção | Não medido | Pendente |
| Cerca de 50 páginas | A definir | Gemini em produção | Não medido | Pendente |
| Cerca de 45 MB | A definir | Gemini em produção | Não medido | Pendente |

## Limites iniciais

Estes valores são limites operacionais iniciais, não valores ajustados por benchmark:

- `MAX_INPUT_CHARS`: 100.000 caracteres para enviar diretamente em uma chamada.
- `CHUNK_SIZE_CHARS`: 20.000 caracteres por trecho.
- `MAX_DOCUMENT_CHUNKS`: 20 trechos (até 400.000 caracteres do texto extraído).
- `MAX_PARALLEL_CHUNKS`: 4 chamadas concorrentes.

Depois de medir os três PDFs acima no ambiente de produção, registre tamanhos, provedor/modelo, duração e limites usados; ajuste os valores somente com base nesses resultados.