# Medições de desempenho

Meta do trabalho: o resumo sair em menos de 30 segundos.

## Como foi medido

- Modelo: `gemini-3.5-flash-lite`, plano gratuito da API
- Chamadas feitas do PC, pelo mesmo caminho do site (`summarize_single` e `summarize_multi`), em 08/12/2026
- PDFs de teste gerados com texto corrido (documentação técnica), extraídos com o PyMuPDF
- Duas rodadas seguidas para cada caso

## Resultados

| Caso | Texto extraído | Rodada 1 | Rodada 2 |
|---|---|---|---|
| PDF pequeno (3 páginas) | 6 mil caracteres | 23,1 s | 9,2 s |
| PDF de 50 páginas | 66 mil caracteres | 3,0 s | 2,8 s |
| PDF de 200 páginas | 216 mil caracteres | 9,7 s | 15,5 s |
| Texto no limite | 400 mil caracteres | 10,4 s | erro 429 (cota) |
| Resumo integrado (50 + 200 páginas) | 282 mil caracteres | 14,7 s | erro (cota) |

A extração do texto do PDF levou menos de 0,2 s em todos os casos.

## O que mudou por causa disso

- **Uma chamada só por resumo.** Antes o texto longo era dividido em blocos de 20 mil caracteres, o que dava até 21 chamadas por PDF. Com o Google instável (vários erros 503 de "alta demanda" durante os testes) e o limite de pedidos por minuto, isso passava dos 30 s ou caía em erro. O modelo aceita o texto inteiro de uma vez, e 400 mil caracteres levaram uns 10 s.
- **`MAX_INPUT_CHARS = 400_000`** (umas 130 páginas cheias). O que passar disso é cortado, e o prompt avisa o modelo.
- **`LLM_TIMEOUT = 25`** agora é o tempo do resumo inteiro, contando a segunda tentativa. Se o Google der erro 5xx, o sistema tenta de novo só se sobrarem pelo menos 5 s. Assim o usuário nunca espera mais que 25 s.
- **`MAX_OUTPUT_TOKENS = 2048`** para o resumo não ficar longo demais (os resumos tiveram de 350 a 700 tokens).

## Observações

- O tempo varia bastante com a carga do Google: o mesmo PDF pequeno levou 23 s numa rodada e 9 s na outra.
- Os erros da segunda rodada foram do limite por minuto do plano gratuito, porque os testes mandaram cerca de 1,3 milhão de caracteres seguidos. No uso normal (um resumo por vez) isso não acontece. Se acontecer, a tela mostra "Limite de uso da IA atingido".
- O `gemini-2.5-flash` não está mais disponível para contas novas e foi trocado pelo `gemini-3.5-flash-lite`.
