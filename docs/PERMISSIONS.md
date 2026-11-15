# PULSE — Matriz de Permissões (`docs/PERMISSIONS.md`)

Todas as permissões são validadas **exclusivamente no backend** via dependências FastAPI (`require_roles` / `PermissionPolicy`) com base no `role` da `Membership` ativa do usuário na organização autenticada.

## Papéis da Organização

| Recurso / Ação | OWNER | ADMIN | MEMBER | VIEWER |
| :--- | :---: | :---: | :---: | :---: |
| Visualizar Dashboard, Projetos, Tarefas, Equipes, Etiquetas | ✅ | ✅ | ✅ | ✅ |
| Criar e editar Tarefas (status, Kanban, checklist, etiquetas, participantes) | ✅ | ✅ | ✅ | ❌ |
| Excluir Tarefas | ✅ | ✅ | Apenas se criador | ❌ |
| Forçar conclusão/movimentação com dependência pendente (exceção auditada) | ✅ | ✅ | ❌ | ❌ |
| Criar e editar Projetos / associar Equipes a Projetos | ✅ | ✅ | ❌ | ❌ |
| Gerenciar Etiquetas (criar, editar, excluir) | ✅ | ✅ | ✅ | ❌ |
| Criar/editar Equipes e gerenciar membros da Equipe | ✅ | ✅ | ❌ | ❌ |
| Gerenciar Convites (criar, reenviar, revogar, listar) | ✅ | ✅ | ❌ | ❌ |
| Adicionar Comentários em tarefas | ✅ | ✅ | ✅ | ❌ |
| Editar/excluir próprio Comentário | ✅ | ✅ | ✅ | ❌ |
| Excluir Comentário de terceiros | ✅ | ✅ | ❌ | ❌ |
| Alterar papel de membros / gestão de ADMINs e configurações da Organização | ✅ | ❌ | ❌ | ❌ |

> **Isolamento Multi-Tenant:** Nenhum papel (nem mesmo `OWNER`) tem acesso a recursos de outra organização. Qualquer tentativa de leitura ou escrita cruzada retorna `404` ou `403`.

