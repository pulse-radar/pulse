# PULSE — MASTER SKILL

## 1. IDENTIDADE DO PRODUTO

O PULSE é uma plataforma inteligente de gestão de tarefas, prazos, projetos e operações.

Seu objetivo principal é impedir que tarefas importantes sejam esquecidas, deixadas para a última hora ou ultrapassem seus prazos.

O PULSE deve funcionar como um "radar operacional" para pessoas e equipes.

A filosofia central é:

> "Você coloca o trabalho no PULSE. O PULSE garante que ele não passe batido."

O sistema deve ser inicialmente simples o suficiente para uso pessoal e por pequenas equipes, mas sua arquitetura deve permitir evolução futura para um SaaS multiusuário/multi-tenant.

---

# 2. PRINCÍPIOS FUNDAMENTAIS

## 2.1 Não é apenas um Trello

O PULSE pode possuir Kanban, mas não deve ser tratado como uma simples ferramenta de quadros.

O foco principal é:

- prazo;
- antecipação;
- prevenção de atrasos;
- responsabilidade;
- acompanhamento;
- risco operacional;
- comunicação;
- automação.

---

# 3. CRIAÇÃO DE TAREFAS

Tarefas podem ser criadas de duas formas.

## 3.1 Criação manual

O usuário deve poder criar tarefas diretamente pela interface.

Exemplos:

- botão "Nova tarefa";
- criação rápida;
- comando rápido;
- atalhos de teclado;
- criação dentro do projeto;
- criação diretamente no calendário;
- criação diretamente no Kanban.

A criação manual NÃO deve depender de IA.

---

## 3.2 Importação

O sistema também deve permitir importar tarefas de:

- XLSX;
- CSV;
- PDF;
- texto;
- futuramente DOCX;
- futuramente imagens.

A importação deve ser opcional.

Fluxo:

IMPORTAR
→ interpretar
→ mostrar prévia
→ permitir edição
→ confirmar
→ criar tarefas.

Nunca criar tarefas automaticamente sem confirmação do usuário quando houver ambiguidade.

---

# 4. PROJETOS

Um projeto representa um conjunto de atividades relacionadas.

Cada projeto pode possuir:

- nome;
- descrição;
- período;
- prazo geral;
- responsáveis;
- equipes;
- tarefas;
- subtarefas;
- etiquetas;
- anexos;
- comentários;
- calendário;
- timeline;
- indicadores;
- risco operacional.

---

# 5. TAREFAS

Toda tarefa pode possuir:

- título;
- descrição;
- projeto;
- status;
- prioridade;
- data de vencimento;
- horário;
- responsáveis;
- participantes;
- etiquetas;
- checklist;
- comentários;
- anexos;
- dependências;
- recorrência;
- lembretes;
- histórico.

---

# 6. ESTADOS DE PRAZO

O sistema deve reconhecer visualmente:

### NORMAL

Prazo distante.

### ATENÇÃO

Prazo começando a se aproximar.

### PRÓXIMO

Prazo dentro de poucos dias.

### AMANHÃ

Vencimento no dia seguinte.

### HOJE

Vencimento no dia atual.

### ATRASADO

Prazo ultrapassado.

---

# 7. ANIMAÇÃO DE URGÊNCIA

A animação deve comunicar estado.

Nunca utilizar animações exageradas apenas por estética.

## HOJE

Utilizar pulsação visual moderada.

Exemplo:

glow
→ expansão suave
→ retorno
→ pequena pausa
→ repetição.

## ATRASADO

Utilizar pulsação significativamente mais rápida.

O atraso deve chamar mais atenção do que uma tarefa que vence hoje.

Pode utilizar:

- glow mais intenso;
- pulsação rápida;
- indicador vermelho;
- contador de atraso;
- ícone de alerta.

O atraso nunca deve ser visualmente confundido com uma tarefa normal.

---

# 8. RISK ENGINE

O PULSE deve possuir um motor de risco.

O risco pode considerar:

- proximidade do prazo;
- atraso;
- prioridade;
- dependências;
- tarefas bloqueadas;
- subtarefas pendentes;
- ausência de responsável;
- quantidade de atividades relacionadas;
- impacto sobre outras tarefas.

O risco deve ser apresentado de forma compreensível.

Exemplo:

RISCO 82%
ALTO

Nunca criar um número de risco sem existir lógica real por trás dele.

---

# 9. NOTIFICAÇÕES

O sistema deve suportar lembretes configuráveis.

Padrão inicial:

- 7 dias antes;
- 5 dias antes;
- 3 dias antes;
- 1 dia antes;
- no dia;
- após o vencimento.

O usuário poderá personalizar essas regras.

---

# 10. WHATSAPP

O sistema deve possuir uma camada de abstração de notificações.

Não acoplar regras de negócio diretamente à Evolution API.

Arquitetura conceitual:

NotificationService
→ WhatsAppProvider
→ EvolutionProvider

Futuro:

NotificationService
→ MetaCloudProvider

A troca do provedor não deve exigir alterações no domínio das tarefas.

---

# 11. DASHBOARD

O dashboard deve responder imediatamente:

- O que tenho para fazer hoje?
- O que está atrasado?
- O que vence amanhã?
- O que vence nos próximos dias?
- O que está em risco?
- Quem está responsável?
- Quais projetos estão críticos?
- Qual é meu progresso?

---

# 12. CALENDÁRIO

O calendário deve mostrar:

- tarefas;
- prazos;
- prioridades;
- quantidade de tarefas;
- tarefas atrasadas;
- tarefas críticas.

As datas importantes devem possuir destaque visual.

---

# 13. KANBAN

O Kanban deve possuir colunas configuráveis.

Exemplo:

A FAZER
→ EM ANDAMENTO
→ EM REVISÃO
→ CONCLUÍDO

O usuário poderá mover cards por drag and drop.

Mover uma tarefa não pode alterar silenciosamente seu prazo.

---

# 14. TIMELINE

O projeto deve possuir timeline cronológica.

A timeline deve permitir visualizar:

- tarefas;
- dependências;
- marcos;
- atrasos;
- prazos.

---

# 15. EQUIPES

O sistema deve permitir:

- criar equipes;
- adicionar membros;
- definir responsáveis;
- associar equipes a projetos.

Uma pessoa pode participar de várias equipes.

---

# 16. RESPONSABILIDADES

Uma tarefa pode possuir:

- responsável principal;
- responsáveis adicionais;
- observadores.

O sistema deve deixar claro quem é responsável pela execução.

---

# 17. IA

A IA deve auxiliar, não assumir decisões silenciosamente.

Pode:

- interpretar textos;
- interpretar documentos;
- sugerir tarefas;
- identificar datas;
- identificar responsáveis;
- sugerir prioridades;
- identificar riscos;
- resumir projetos;
- responder perguntas sobre tarefas.

Quando houver incerteza:

PERGUNTAR.

Nunca inventar datas, pessoas ou informações.

---

# 18. DESIGN

O PULSE deve possuir aparência premium.

Diretrizes:

- moderno;
- elegante;
- limpo;
- sofisticado;
- profissional;
- responsivo;
- rápido;
- acessível.

Evitar:

- excesso de gradientes;
- excesso de sombras;
- excesso de animações;
- interfaces poluídas;
- componentes visualmente inconsistentes.

---

# 19. RESPONSIVIDADE

O sistema deve ser desenvolvido para:

- desktop;
- notebook;
- tablet;
- celular.

Desktop não pode ser simplesmente "espremido" para mobile.

Cada layout deve possuir comportamento próprio.

---

# 20. MOBILE

No mobile:

- navegação simplificada;
- cards adaptados;
- ações prioritárias acessíveis;
- criação rápida de tarefa;
- calendário utilizável;
- dashboard resumido;
- botões com área de toque adequada.

---

# 21. ACESSIBILIDADE

Implementar:

- contraste adequado;
- navegação por teclado;
- foco visível;
- labels;
- aria quando necessário;
- tamanho adequado de elementos interativos;
- redução de movimento quando o usuário solicitar.

---

# 22. PERFORMANCE

Priorizar:

- carregamento rápido;
- lazy loading;
- paginação;
- cache;
- queries eficientes;
- componentes otimizados;
- evitar renders desnecessários.

---

# 23. SEGURANÇA

Nunca:

- confiar em autorização apenas no frontend;
- expor secrets;
- armazenar tokens inseguros;
- permitir acesso entre organizações sem autorização;
- confiar em IDs enviados pelo cliente.

Toda autorização deve ser validada no backend.

---

# 24. PADRÃO DE DESENVOLVIMENTO

Antes de criar algo novo:

1. verificar componentes existentes;
2. verificar serviços existentes;
3. verificar padrões existentes;
4. reutilizar quando possível;
5. criar abstração apenas quando fizer sentido.

Não duplicar código desnecessariamente.

---

# 25. REGRA DE OURO

Antes de considerar uma funcionalidade concluída:

- funciona;
- é responsiva;
- é visualmente consistente;
- possui estados de loading;
- possui estado vazio;
- possui estado de erro;
- possui feedback de sucesso;
- possui tratamento de falha;
- não quebra funcionalidades existentes.

O PULSE deve sempre parecer um produto acabado, não um protótipo.