# PULSE — Fase 05: Verificação Técnica e QA Visual

Data: 2026-11-14.

## 1. Verificações automatizadas

| Verificação | Resultado |
| :--- | :--- |
| Backend `pytest` (local, Windows) | **44 passed** (20 anteriores + 24 da Fase 05 em `tests/test_phase05_imports.py`) |
| Frontend `npm test` (Vitest + Testing Library) | **23 passed** (`src/features/imports/imports.test.tsx`) |
| Frontend `npm run typecheck` | Sem erros (script corrigido: antes não verificava nenhum arquivo) |
| Frontend `npm run build` | OK — `ImportPage` em chunk próprio (~74 kB) |
| Migração `0004_phase05_smart_import` | `upgrade` → `downgrade -1` → `upgrade` executados no PostgreSQL 16 (`pulse-postgres`) |
| Fluxo ponta a ponta na stack Docker (API + `import-worker` + PostgreSQL + volume privado) | Texto, XLSX e PDF processados; 3 confirmações **simultâneas** com a mesma chave criaram as tarefas uma única vez |

## 2. Inspeção visual em navegador real

- **Ferramenta:** Google Chrome instalado na máquina, controlado em modo headless via `playwright-core` (script em diretório temporário, fora do projeto).
- **Dados:** organização de QA criada pela API, com 3 membros (incluindo dois "João" para provocar ambiguidade), projeto "Concurso X" e tarefa existente "Revisar contrato" (para provocar duplicidade). Login feito pelo formulário real.
- **Telas:** início, modo texto, mapeamento (XLSX com 2 abas), análise em andamento (worker pausado propositalmente), revisão, edição de item, confirmação, resultado; tema escuro na revisão e no mapeamento; atalho no modal "Nova tarefa".
- **Resoluções:** 360, 390, 430, 768, 1024, 1280, 1440 e 1920 px — **69 capturas**.
- **Overflow horizontal** medido em cada captura (`scrollWidth − innerWidth`): **0 em todas**.
- **Pontos de entrada** confirmados: item "Importar tarefas" no menu lateral/drawer, botão "Importar" na página de Tarefas, atalho no modal "Nova tarefa" e comando na Command Palette.
- Evidências selecionadas: [`docs/qa/phase-05/`](qa/phase-05/).

> Observação de ambiente: a porta 5173 desta máquina estava ocupada por um contêiner Docker de **outro projeto** (OPERAN) — o frontend do PULSE não estava em execução. Para a inspeção, o PULSE foi servido em `127.0.0.1:5174` com proxy `/api` → backend (configuração temporária fora do repositório). Nenhum processo existente foi alterado.

## 3. Problemas encontrados e corrigidos durante a inspeção

| # | Problema | Correção |
| :--- | :--- | :--- |
| 1 | Planilha com aba de resumo antes da aba de tarefas: a aba "Resumo" era pré-selecionada (primeira aba com dados). | Aba padrão agora é a que mais se parece com lista de tarefas (coluna de título reconhecida → mais colunas mapeadas → mais linhas). Teste adicionado. |
| 2 | Títulos de 14 px com espaçamento entre palavras quase nulo ("Comofunciona", "Entregarrelatório") — efeito do `letter-spacing: -0.02em` global em `h1–h4` com a fonte display. | `tracking-normal` nos títulos pequenos das telas de importação (regra global mantida para não afetar outras telas). |
| 3 | Em 768 px o stepper de 6 etapas ao lado da barra lateral reduzia os rótulos a uma letra. | Stepper compacto ("Etapa 2 de 6" + barra de progresso) abaixo de 1024 px. |
| 4 | Botão "Analisar 1 linhas". | Concordância singular/plural. |
| 5 | Logo após o upload, a primeira consulta do job podia retornar 404 (o `commit` ocorria depois do envio da resposta). | Endpoints de escrita da importação fazem `commit` antes de responder. |

## 4. Comportamento por resolução

- **360–430 px:** etapas compactas; opções de origem em grade 2×2; mapeamento como lista de cartões por coluna (sem tabelas); itens da prévia como cartões em coluna única; editor inline com campos empilhados e data/hora lado a lado; filtros com rolagem horizontal própria; barra de ação fixa acima da navegação inferior.
- **768–1024 px:** cartões de mapeamento em 2 colunas; estatísticas em 5 colunas; stepper compacto.
- **≥1280 px:** stepper completo; painel lateral "Como funciona" / "Continuar importação" na tela inicial.
- **Tema escuro:** contraste e estados semânticos preservados.

## 5. Limitações da inspeção

- Capturas de página inteira mostram a navegação inferior e a barra de ação (elementos `fixed`/`sticky`) no meio da imagem; é artefato da captura, não sobreposição real.
- Não houve teste com leitor de tela real; a acessibilidade foi verificada por papéis/rótulos ARIA nos testes automatizados (os testes localizam elementos por `role`/`label`).
- Arrastar-e-soltar foi validado por teste de componente (evento `change`/`drop`), não por gesto real de mouse.
