# PULSE — Política de Retenção da Importação

Aplicada pelo worker (`purge_expired_imports`, a cada 10 minutos) e nos pontos indicados abaixo. Prazos configuráveis por ambiente.

| Dado | Onde fica | Retenção |
| :--- | :--- | :--- |
| **Arquivo original XLSX/CSV** | StorageProvider (privado) | Até a confirmação ou o cancelamento; no máximo `IMPORT_FILE_RETENTION_HOURS` (24 h). Necessário enquanto o usuário pode trocar aba/mapeamento. |
| **Arquivo original PDF** | StorageProvider | Apagado **imediatamente após a extração do texto**. |
| **Arquivo corrompido / com macros / protegido** | StorageProvider | Apagado quando a falha é detectada. |
| **Texto colado / texto extraído** | `import_jobs.source_text` | `IMPORT_DATA_RETENTION_DAYS` (7 dias) após a última atualização; depois é apagado. |
| **Resultado da interpretação e prévia** (`data_json`, proveniência, menções, duplicidades, trechos de origem) | `import_items` | 7 dias; depois resta apenas o título de cada item e seu resultado (criada / ignorada / falhou). |
| **Prévia abandonada** (não confirmada) | `import_jobs` | Após 7 dias é marcada `CANCELLED` com `error_code=EXPIRED`. |
| **Histórico operacional** (status, contagens, datas, tipo de origem) | `import_jobs` | `IMPORT_HISTORY_RETENTION_DAYS` (90 dias), depois o job é excluído (itens em cascata). |
| **Auditoria** | `activity_logs` (`IMPORT_CREATED`, `IMPORT_ANALYZED`, `IMPORT_CONFIRMED`, `IMPORT_CANCELLED`, `TASK_IMPORTED`) | Segue a política geral de auditoria do PULSE. Contém apenas metadados (contagens, tipo, referência de linha/página), sem conteúdo do documento. |
| **Tarefas criadas** | `tasks` e relacionadas | Dados definitivos do usuário; não são afetados pela retenção da importação. |

Metadados operacionais (`import_jobs`) ficam separados do arquivo original (StorageProvider) e do conteúdo (`source_text` / `import_items`), permitindo expurgar o conteúdo sem perder o histórico.

## Provedor de IA externo

- Desabilitado por padrão (`IMPORT_AI_EXTERNAL_ENABLED=false`). Sem ele, nenhum conteúdo sai da infraestrutura do PULSE.
- Quando habilitado, é enviado somente o texto extraído de texto colado/PDF (não planilhas, não binários, não dados de membros). A retenção do lado do provedor segue o contrato/configuração da conta do provedor e deve ser avaliada antes de habilitar em produção.
- A tela de importação informa ao usuário se a interpretação é local ou externa.
