# PULSE — Formatos de Importação Suportados

| Formato | Suporte | Observações |
| :--- | :--- | :--- |
| **XLSX** | ✅ Suportado e testado | Múltiplas abas, escolha da aba, detecção de cabeçalho com correção manual, datas nativas do Excel. |
| **CSV** | ✅ Suportado e testado | UTF-8 (com/sem BOM), Windows-1252 e Latin-1; separadores `;` `,` tab `\|` (detectados ou escolhidos). |
| **PDF com texto selecionável** | ✅ Suportado e testado | Texto por página com referência "Página N". |
| **Texto colado** | ✅ Suportado e testado | Até `IMPORT_MAX_TEXT_CHARS` caracteres. |
| PDF digitalizado (imagem) | ❌ Não suportado | Retorna `PDF_NO_TEXT_LAYER` com orientação para colar o texto. Não há OCR. |
| Tabelas dentro de PDF | ❌ Não suportado | Sem suporte confiável na biblioteca atual; o texto da tabela é lido como linhas. |
| DOCX | ❌ Não suportado | Arquitetura preparada (novo `Extractor` + extensão em `validation.ALLOWED_EXTENSIONS`). |
| Imagens / OCR | ❌ Não suportado | Previsto para fase posterior. |
| XLS (Excel 97-2003), XLSM | ❌ Recusado | XLSM/planilhas com `vbaProject.bin` são recusadas (`FILE_HAS_MACROS`). |

## XLSX

- Biblioteca: `openpyxl` em modo `read_only=True`, `data_only=True` (valores em cache; fórmulas não são avaliadas), `keep_links=False`, com `defusedxml`.
- Datas do Excel chegam como `datetime` (o número serial é convertido pela biblioteca conforme a época do arquivo). Células de data sem hora (00:00) permanecem **somente data**.
- Linhas vazias são ignoradas; células vazias viram ausentes.
- Cabeçalho: primeira linha (entre as 15 primeiras) composta só por textos. O usuário pode escolher outra linha (são exibidas as 10 primeiras linhas brutas). Cabeçalhos repetidos recebem sufixo `(2)`; vazios viram `Coluna N`.
- Aba padrão: a que mais se parece com uma lista de tarefas (coluna de título reconhecida → mais colunas mapeadas → mais linhas).

## CSV

- Decodificação: `utf-8-sig` → `cp1252` → `latin-1`; a codificação usada é exibida quando não é UTF-8.
- Valores são mantidos como texto: `1,5` e `2.000,00` **não** são convertidos.
- Datas em texto seguem o formato escolhido: `DD/MM/AAAA` (padrão), `MM/DD/AAAA` ou `AAAA-MM-DD`; `AAAA-MM-DD` é sempre reconhecido.

## Mapeamento de colunas → campos do PULSE

Campos: Título (obrigatório), Descrição, Projeto, Responsável, Prioridade, Status, Início, Vencimento, Horário, Checklist (itens separados por `;`, `|` ou quebra de linha), Etiquetas (`,`/`;`), Observações (anexadas à descrição). Cada campo recebe no máximo uma coluna; colunas podem ser ignoradas.

Valores reconhecidos (sem acento/caixa):

- **Prioridade:** urgente/crítica/p0/p1 → Urgente · alta/p2 → Alta · média/normal/p3 → Média · baixa/p4 → Baixa.
- **Status:** a fazer/pendente/aberto/não iniciado → A fazer · em andamento/fazendo/iniciado → Em andamento · em revisão/aprovação → Em revisão · bloqueado/impedido → Bloqueada · concluído/feito/finalizado/ok/entregue → Concluída · cancelado → Cancelada.
- Valores não reconhecidos geram aviso `FIELD_UNRECOGNIZED`; o padrão (Média / A fazer) é aplicado e sinalizado como ausente.

## PDF

- Biblioteca: `pypdf` (Python puro; JavaScript e ações embutidas são ignorados).
- PDFs protegidos por senha: `PDF_ENCRYPTED`. Páginas sem texto são listadas como aviso. Ordem de leitura conforme a camada textual do PDF.
- O arquivo original é **apagado logo após a extração**; apenas o texto extraído segue para a prévia.

## Limites padrão (ajustáveis por ambiente)

| Variável | Padrão |
| :--- | :--- |
| `IMPORT_MAX_FILE_BYTES` | 10 MB |
| `IMPORT_MAX_TEXT_CHARS` | 50 000 |
| `IMPORT_MAX_ROWS` (linhas lidas por aba) | 5 000 |
| `IMPORT_MAX_ITEMS` (tarefas por importação) | 500 |
| `IMPORT_MAX_COLUMNS` | 100 |
| `IMPORT_MAX_SHEETS` | 50 |
| `IMPORT_MAX_PDF_PAGES` | 100 |
| `IMPORT_MAX_EXTRACTED_CHARS` | 300 000 |
