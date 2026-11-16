# PULSE — Fase 06: anexos, modelos, checklist avançado e progresso

## O que entrou

| Área | Entrega | Onde |
|---|---|---|
| Anexos | Tarefa, comentário e projeto; arrastar e soltar, progresso, cancelar, repetir, miniaturas, excluir com confirmação | `services/attachments.py`, `AttachmentsPanel.tsx`, `CommentAttachments.tsx` |
| Armazenamento | Arquivos no **Cloudflare R2** (`attachments/{org}/{uuid}{ext}`); o Postgres guarda só metadados (nome, tipo, tamanho, sha256) | `integrations/storage` |
| Segurança de arquivos | Tipo detectado pelo conteúdo; recusa executáveis, scripts, html/svg, Office antigo e com macro; 10 MB; download com `nosniff` + CSP sandbox; inline só imagem/pdf | `attachment_validation.py`, `api/v1/attachments.py` |
| WhatsApp | Foto/documento com legenda → tarefa com anexo; respondendo a um lembrete → anexa naquela tarefa; sem legenda → tarefa criada nos últimos 30 min | `whatsapp_inbound/service.py`, `whatsapp/embedded.py` |
| Checklist | Itens obrigatórios (bloqueiam concluir; admin pode forçar), data por item, auditoria por item | `services/task.py` |
| Progresso | Derivado do checklist (nunca gravado): cartão, gaveta, Kanban, TV, painel | `enrich_task`, `ProgressBar.tsx` |
| Modelos | Tipo PROJETO/TAREFA, 3 modelos de tarefa prontos, salvar tarefa como modelo, editar, duplicar, arquivar/restaurar, uso idempotente (`request_id`) | `services/project_templates.py`, `TemplatesManager.tsx` |
| Painel | Em andamento, bloqueadas, concluídas hoje (fuso da organização) | `services/dashboard.py` |

## Migrations (todas aditivas, testadas up/down/up)

- `0014_attachments` — colunas novas em `task_attachments` (comentário, projeto, sha256, extensão, `deleted_at`)
- `0015_checklist_advanced` — `due_date` e `is_required` no checklist
- `0016_template_kinds` — `kind` (padrão `PROJECT`) e `archived_at` em `project_templates`

Nenhuma tabela nova sem RLS; nenhuma coluna removida; contratos antigos preservados (ex.: `DELETE` de modelo continua 204, agora arquivando).

## Permissões

- Somente leitura (VIEWER): vê anexos e modelos, não envia nem cria.
- Excluir anexo: quem enviou, ou dono/admin.
- Modelos: usar modelo de tarefa = qualquer membro com escrita; criar/editar/arquivar e criar projeto por modelo = dono/admin.
- Tudo filtrado por organização (testes de isolamento entre espaços).

## Testes

- Backend: **120 passaram** (novos: anexos, checklist/progresso, modelos de tarefa/edição/arquivo/idempotência/isolamento, mídia pelo WhatsApp).
- Frontend: **74 passaram** em 17 arquivos; `tsc` limpo; build ok.
- Navegador (Chrome headless, 360/390/430/768/1024/1280/1440/1920): criar tarefa a partir de modelo, comentário com foto + PDF, salvar como modelo, arquivar/restaurar em Configurações — sem erros de JS e sem rolagem horizontal.
- Corrigido durante o QA: a barra superior rolava 56px na horizontal em 768px (busca agora só ícone abaixo de 1024px); os botões de modelo em telas pequenas quebram linha em vez de ficar escondidos.

## Limites conhecidos

- Pré-visualização inline só para imagens e PDF; demais arquivos baixam.
- Mídia do WhatsApp acima de 10 MB é recusada antes do download (o PULSE avisa).
- Excluir um comentário não apaga os arquivos dele: continuam na aba **Anexos** da tarefa.
