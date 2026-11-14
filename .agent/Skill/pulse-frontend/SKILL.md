# PULSE — FRONTEND & PREMIUM UI SKILL

## 1. OBJETIVO

Criar uma interface premium, moderna, responsiva e altamente intuitiva.

O usuário deve sentir que está utilizando um produto profissional e sofisticado.

O visual deve chamar atenção sem prejudicar produtividade.

---

# 2. STACK

- React
- TypeScript
- Vite
- Tailwind CSS
- React Router
- TanStack Query
- Motion
- Lucide
- React Hook Form
- Zod

---

# 3. PRINCÍPIO VISUAL

O PULSE deve combinar:

- produtividade;
- sofisticação;
- clareza;
- movimento;
- hierarquia visual.

Referências conceituais:

- Linear;
- Notion;
- Trello;
- Raycast;
- dashboards SaaS modernos.

Não copiar interfaces.

Criar identidade própria.

---

# 4. DESIGN SYSTEM

Criar tokens centralizados para:

- cores;
- espaçamento;
- radius;
- sombras;
- tipografia;
- animações;
- breakpoints;
- z-index.

Nunca espalhar valores arbitrários pelo projeto sem necessidade.

---

# 5. TEMAS

Suportar:

LIGHT
DARK

O tema deve ser persistido.

Respeitar preferência do sistema quando apropriado.

---

# 6. TIPOGRAFIA

Utilizar hierarquia clara.

Título:

grande e forte.

Informações secundárias:

menores e discretas.

Datas:

devem possuir destaque suficiente para serem identificadas rapidamente.

---

# 7. CORES DE ESTADO

Utilizar cores semanticamente consistentes.

NORMAL
→ verde

ATENÇÃO
→ amarelo

PRÓXIMO
→ âmbar

HOJE
→ vermelho

ATRASADO
→ vermelho crítico

CONCLUÍDO
→ verde positivo

As cores não devem ser o único indicador do estado.

Utilizar também:

- ícone;
- texto;
- posição;
- animação.

---

# 8. ANIMAÇÕES

Usar Motion para animações.

Priorizar:

- entrada;
- saída;
- mudança de estado;
- drag and drop;
- feedback;
- transições;
- microinterações.

Nunca animar tudo ao mesmo tempo.

---

# 9. PULSAÇÃO

## HOJE

Pulsação moderada.

Exemplo:

glow
→ scale muito pequeno
→ glow
→ pausa.

## ATRASADO

Pulsação mais rápida.

Atrasado deve ser visualmente mais urgente.

A animação deve permanecer elegante.

Nunca utilizar flashing agressivo que prejudique acessibilidade.

---

# 10. REDUCED MOTION

Se o usuário ativar preferência de movimento reduzido:

desativar ou reduzir drasticamente animações.

A informação deve continuar clara sem movimento.

---

# 11. DASHBOARD

Dashboard deve priorizar:

1. hoje;
2. atrasadas;
3. próximas;
4. risco;
5. projetos;
6. produtividade.

Evitar dashboards cheios de gráficos inúteis.

Cada elemento deve responder uma pergunta.

---

# 12. CARD DE TAREFA

O card deve mostrar rapidamente:

- título;
- prazo;
- prioridade;
- responsável;
- projeto;
- estado.

Exemplo:

┌─────────────────────────────┐
│ 🔴 Confirmar transporte    │
│                             │
│ Hoje • 18:00                │
│ 👤 João                     │
│ 🏷️ Concurso X              │
│                             │
│ ███████░░░ 70%              │
└─────────────────────────────┘

---

# 13. CRIAÇÃO RÁPIDA

Sempre existir uma forma rápida de criar tarefa.

Atalho:

N

ou:

Ctrl/Cmd + K

→ Nova tarefa

A criação deve ser extremamente rápida.

---

# 14. COMMAND PALETTE

Criar Command Palette.

Permitir:

- criar tarefa;
- abrir projeto;
- pesquisar;
- concluir tarefa;
- abrir calendário;
- navegar;
- alterar tema.

---

# 15. KANBAN

Drag and drop fluido.

Ao mover card:

- feedback visual;
- animação;
- atualização otimista;
- rollback se falhar.

---

# 16. CALENDÁRIO

Suportar:

- mês;
- semana;
- dia;
- agenda.

No mobile:

priorizar agenda/lista quando necessário.

Não tentar reproduzir literalmente o calendário desktop em uma tela pequena.

---

# 17. TIMELINE

Timeline responsiva.

Desktop:

visual horizontal.

Mobile:

visual vertical.

---

# 18. RESPONSIVIDADE

Breakpoints devem ser tratados como estados de layout.

Desktop:

sidebar + conteúdo.

Tablet:

sidebar reduzida.

Mobile:

bottom navigation ou drawer.

Não simplesmente diminuir tudo.

---

# 19. MOBILE FIRST

Toda funcionalidade importante deve funcionar no celular.

Especialmente:

- criar tarefa;
- concluir;
- alterar prazo;
- ver hoje;
- ver atrasadas;
- abrir projeto;
- receber feedback.

---

# 20. TOUCH

Elementos interativos devem possuir tamanho adequado para toque.

Evitar controles minúsculos.

---

# 21. LOADING

Toda tela assíncrona deve possuir:

- skeleton;
- loading contextual;
- feedback de processamento.

Evitar tela branca.

---

# 22. EMPTY STATES

Empty state deve explicar:

- o que está vazio;
- por que está vazio;
- o que o usuário pode fazer.

Exemplo:

"Nenhuma tarefa para hoje 🎉"

Botão:

"Ver próximas tarefas"

---

# 23. ERROS

Erros devem ser compreensíveis.

Exemplo:

"Não conseguimos salvar sua tarefa."

Ações:

"Tentar novamente"

Nunca mostrar erro técnico bruto.

---

# 24. FEEDBACK

Toda ação importante deve possuir feedback.

Exemplos:

Tarefa concluída:

microanimação + toast.

Prazo alterado:

feedback imediato.

Importação:

progress indicator.

WhatsApp:

status de envio.

---

# 25. IMPORTAÇÃO

Tela visualmente clara:

ARRASTE SEU ARQUIVO

ou

SELECIONE

Depois:

ANALISANDO...

Depois:

"17 tarefas encontradas"

Mostrar preview editável.

---

# 26. IA

Interface de IA deve parecer integrada ao produto.

Não criar simplesmente uma tela genérica de chatbot.

Permitir comandos contextuais:

"Quais tarefas estão em risco?"

"Mostre minhas tarefas de hoje."

"Por que este projeto está em risco?"

---

# 27. RESPONSIVIDADE DE COMPONENTES

Componentes devem se adaptar.

Exemplo:

TaskCard desktop:
informações completas.

TaskCard mobile:
prioridade + título + prazo + responsável.

Informações secundárias podem aparecer no detalhe.

---

# 28. ACESSIBILIDADE

Implementar:

- keyboard navigation;
- focus states;
- labels;
- contraste;
- aria;
- reduced motion;
- semântica HTML.

---

# 29. PERFORMANCE

Priorizar:

- code splitting;
- lazy loading;
- memoização quando necessária;
- virtualização de listas grandes;
- imagens otimizadas;
- queries cacheadas.

Não otimizar prematuramente.

Medir antes.

---

# 30. RESPONSIVIDADE REAL

Antes de considerar uma página concluída, testar:

360px
390px
430px
768px
1024px
1280px
1440px
1920px

Nenhuma página deve depender exclusivamente de desktop.

---

# 31. MICROINTERAÇÕES

Utilizar:

- hover;
- press;
- focus;
- drag;
- completion;
- status changes;
- toast;
- progress.

As microinterações devem reforçar a sensação de qualidade.

---

# 32. PRINCÍPIO DE HIERARQUIA

O usuário deve identificar imediatamente:

1. o que está atrasado;
2. o que precisa ser feito hoje;
3. o que está próximo;
4. o que está tranquilo.

Se o usuário precisar "procurar" a informação importante, o design falhou.

---

# 33. REGRA DE OURO

Cada página deve responder:

"O que eu preciso saber?"

e:

"O que eu preciso fazer?"

O design deve reduzir a carga mental do usuário.

PULSE não deve apenas armazenar trabalho.

PULSE deve tornar o trabalho visualmente compreensível.