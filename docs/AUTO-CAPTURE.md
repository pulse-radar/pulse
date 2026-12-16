# PULSE — Captura automática de tarefas

Tarefas que chegam sozinhas, sem ninguém digitar:

| Fonte | O que vira tarefa | Tempo real |
|---|---|---|
| **Gmail** | E-mails que recebem o marcador escolhido (padrão `PULSE`), à mão ou por um filtro do Gmail | Pub/Sub (Gmail push) |
| **Google Drive** | Documentos Google, PDFs e textos colocados numa pasta "caixa de entrada" | Canal de push do Drive |
| **Google Meet** | Itens de "Próximas etapas" das anotações do Gemini / transcrições salvas no Drive | Canal de push do Drive |
| **Google Agenda** | Compromissos (opcionalmente só os que têm uma palavra, ex.: `#tarefa`). A tarefa acompanha o evento: remarcou → muda o prazo; cancelou ou recusou → tarefa cancelada | Canal de push da Agenda |
| **Cronogramas IDECAN/IDIB** | Cada etapa do `cronogramas.json` (ou do boletim diário `alertas_2026.csv`) do Repositório IDECAN; um projeto por certame | Canal de push no próprio arquivo |
| **Reuniões de qualquer ferramenta** | Itens de ação enviados por webhook (Zoom, Teams, Fireflies, tl;dv, Read.ai, Zapier, Make…) | Imediato |

Cada pessoa liga em **Perfil → Captura automática de tarefas**. A conexão é pessoal e por espaço de trabalho; leitores (VIEWER) não têm acesso.

## Como funciona

```
Google (push) ─▶ /webhooks/google/{drive,calendar,gmail} ─┐
Ferramenta de reunião ─▶ /webhooks/meetings/<token> ──────┤
Cron /internal/tick (a cada minuto) ─ renova canais + ────┤
   sincronização de segurança                              ▼
                                   app/services/capture/sync.py (incremental, sem duplicar)
        texto livre (e-mail, documento, ata) ─▶ ImportJob (motor de Importação existente)
              └─ após a análise: modo AUTO → confirma sozinho │ modo REVISAR → fica em
                 "Importar tarefas" + notificação no sino
        evento da agenda ─▶ tarefa criada / atualizada / cancelada diretamente
```

- **Reaproveita a Importação inteligente**: o mesmo intérprete (heurística local ou IA opcional com a regra de "não inventar"), a detecção de duplicidade e a tela de revisão.
- **Sem duplicar**: cada item externo é registrado uma vez em `capture_events` (por conexão + fonte + id). No modo AUTO, itens que parecem duplicar uma tarefa existente são descartados.
- **Responsável**: quem conectou, a menos que o texto cite outra pessoa ("responsável: Ana", "@ana", "[Ana Souza] …" das anotações do Gemini).
- **Origem na descrição**: toda tarefa capturada leva "📥 Capturada automaticamente — Gmail “assunto”" e o link para o e-mail, documento ou evento.
- **E-mail sem IA**: o assunto é a tarefa e as listas do corpo viram checklist; frases soltas ("Segue o arquivo…") não viram tarefas extras. Com a IA ligada, o e-mail inteiro é lido.
- **Agenda**: logo após ligar, só entram compromissos das próximas 2 semanas; depois, qualquer evento futuro novo. Uma tarefa apagada no PULSE não volta quando o evento muda.
- **Tempo real com rede de segurança**: os canais de push do Google podem falhar; o tick sincroniza de novo a cada `CAPTURE_SAFETY_POLL_MINUTES` (padrão 15). Sem `PUBLIC_API_URL` (ou sem Pub/Sub, no caso do Gmail), a fonte é consultada a cada minuto pelo tick.
- **Segurança**: o refresh token do Google fica criptografado (Fernet) com `CAPTURE_ENCRYPTION_KEY` ou, se vazio, com chave derivada do `SECRET_KEY`. Trocar o `SECRET_KEY` obriga a reconectar. Webhooks do Google conferem o token do canal (guardado só como hash); o do Gmail confere `GOOGLE_PUBSUB_VERIFICATION_TOKEN`; o de reuniões é um link secreto por pessoa (só o hash fica salvo), com limite de 60 reuniões/hora e 512 KB por chamada.
- **Permissões pedidas ao Google** (somente leitura): `gmail.readonly`, `drive.readonly`, `calendar.readonly`, `openid`, `email`.

## Cronogramas IDECAN/IDIB

A maior parte das tarefas vem dos cronogramas dos certames, que o Repositório IDECAN publica no Drive (`cco@idecan.org.br`):

- **`cronogramas.json`** (recomendado): todos os editais, com todas as etapas e datas.
- **`alertas_2026.csv`**, o boletim diário: só o recorte de hoje e dos próximos 7 dias.

Regras da captura:

- **Um projeto por certame**, com a banca no nome (ex.: "IDECAN · ALECE – Concurso público 2026", "IDIB · Prefeitura de Cruzeta-RN – Ed. 01/2026"), criado sozinho na cor da banca (IDECAN azul, IDIB verde). Se alguém renomear o projeto no PULSE, o nome escolhido é mantido.
- **Uma tarefa por etapa**, com o nome da etapa como título (o certame já é o projeto) e o prazo no último dia do período. O início fica em "início" quando a etapa dura mais de um dia. As tarefas saem **sem responsável** e com etiquetas da banca e da natureza (Publicação, Preliminar, Definitivo, Convocação, Etapa). Na descrição vão o certame, o período, a fase e a última publicação.
- **Quando a tarefa aparece** (padrão): assim que um cronograma novo ou retificado aparece no arquivo, **todas as etapas futuras** viram tarefas. Etapas já encerradas não são criadas. Também dá para escolher criar só 7, 15 ou 30 dias antes de cada etapa (7 é o horizonte do boletim). Uma primeira importação grande entra em lotes: até 150 tarefas na hora e o resto nos minutos seguintes.
- **Retificações**: se mudou a data ou o texto, a tarefa acompanha. Se a etapa sumiu do cronograma, a tarefa é cancelada (só com o `cronogramas.json`, porque o boletim mostra apenas 7 dias). Tarefas concluídas ou apagadas no PULSE nunca são reabertas.
- **Itens "Publicada hoje"** do boletim são publicações já feitas e fora do cronograma, por isso não viram tarefa.
- **Uma pessoa por espaço de trabalho** liga essa fonte, porque os projetos são compartilhados com todos. Para os outros, o card mostra quem já capturou. Quem ligar precisa ter acesso de leitura ao arquivo no Drive.
- **Tempo real**: um canal de push vigia o próprio arquivo. Cada nova versão (o repositório regenera o arquivo várias vezes por dia) é relida na hora. A janela também avança uma vez por dia, mesmo sem mudança no arquivo.

## Configuração (uma vez, pelo administrador)

### 1. Google Cloud — projeto e APIs

1. Em <https://console.cloud.google.com>, crie (ou escolha) um projeto.
2. **APIs e serviços → Biblioteca**: ative **Gmail API**, **Google Drive API**, **Google Calendar API** e **Cloud Pub/Sub API**.

### 2. Tela de consentimento OAuth

- **Google Workspace (domínio da empresa)**: tipo de usuário **Interno**. Não precisa de verificação do Google e os acessos não expiram.
- **Contas @gmail.com**: tipo **Externo**. Enquanto o app estiver em *Teste*, só os e-mails cadastrados como "usuários de teste" (até 100) conseguem conectar, e **o Google expira o acesso a cada 7 dias** (a pessoa precisa clicar em *Reconectar*). Para uso contínuo com contas pessoais, publique o app; `gmail.readonly` e `drive.readonly` são escopos *restritos* e exigem a verificação do Google.
- Adicione os escopos listados acima.

### 3. Credencial OAuth

**Credenciais → Criar credenciais → ID do cliente OAuth → Aplicativo da Web**

- URI de redirecionamento autorizado: `https://pulse.<subdominio>.workers.dev/api/v1/capture/google/callback`, ou seja, **o domínio do frontend** (o Worker repassa `/api/*` ao Render). Assim o retorno do Google chega com o cookie de sessão do PULSE, e o backend confere que quem aceitou é a mesma pessoa que clicou em *Conectar*. Isso impede que alguém envie o próprio link de conexão para outra pessoa e passe a receber os e-mails dela.
- Copie o *Client ID* e o *Client secret*.

### 4. Gmail em tempo real (Pub/Sub) — opcional, recomendado

1. **Pub/Sub → Tópicos → Criar tópico**, ex.: `pulse-gmail`. O nome completo fica `projects/<id-do-projeto>/topics/pulse-gmail`.
2. No tópico, **Permissões → Adicionar principal** `gmail-api-push@system.gserviceaccount.com` com o papel **Publicador do Pub/Sub**.
3. Gere um segredo: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. **Criar assinatura** do tópico, tipo **Push**, endpoint:
   `https://pulse-api.onrender.com/webhooks/google/gmail?token=<SEGREDO>`

Sem o Pub/Sub o Gmail continua funcionando, consultado a cada minuto pelo tick.

### 5. Variáveis no Render (`pulse-api`)

| Variável | Valor |
|---|---|
| `GOOGLE_CLIENT_ID` | Client ID do passo 3 |
| `GOOGLE_CLIENT_SECRET` | Client secret do passo 3 |
| `GOOGLE_OAUTH_REDIRECT_URI` | `https://pulse.<subdominio>.workers.dev/api/v1/capture/google/callback` (domínio do frontend, igual ao cadastrado no passo 3) |
| `PUBLIC_API_URL` | `https://pulse-api.onrender.com` (habilita os canais de push do Drive e da Agenda e monta o link de reuniões) |
| `FRONTEND_URL` | URL do frontend (para onde o Google devolve a pessoa depois de conectar) |
| `GOOGLE_PUBSUB_TOPIC` | `projects/<id>/topics/pulse-gmail` (opcional) |
| `GOOGLE_PUBSUB_VERIFICATION_TOKEN` | o segredo do passo 4 (opcional) |
| `CAPTURE_ENCRYPTION_KEY` | opcional: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |

A migração `0022_auto_capture` roda sozinha no próximo deploy.

> No plano free do Render, o cron do Cloudflare mantém o serviço acordado, então os avisos do Google chegam sem atraso de "cold start".

## Uso (cada pessoa)

1. **Perfil → Captura automática → Conectar conta Google** e aceite as permissões.
2. Ligue as fontes:
   - **Gmail**: crie no Gmail o marcador (padrão `PULSE`). Aplique-o a um e-mail, ou crie um filtro ("De: cliente@… → Aplicar marcador PULSE") para tudo virar tarefa sozinho.
   - **Drive**: cole o link da pasta que será a caixa de entrada.
   - **Anotações do Meet**: ative as anotações do Gemini (ou a transcrição) no Meet. Quando o documento aparecer no seu Drive com "Próximas etapas", os itens viram tarefas.
   - **Cronogramas IDECAN/IDIB**: cole o link do `cronogramas.json` do Repositório IDECAN e, se quiser, mude a antecedência (padrão 7 dias).
   - **Agenda**: `primary` é a agenda principal. Para outra, use o ID dela (Configurações da agenda → Integrar agenda). A palavra-chave é opcional.
3. Escolha **Criar a tarefa na hora** ou **Deixar para eu revisar** (em *Importar tarefas*) e, se quiser, um projeto padrão.
4. **Reuniões de outras ferramentas**: clique em *Gerar link de reuniões* e configure o webhook da ferramenta (ou um Zap/Make) para enviar, ao fim da reunião:

```json
{
  "meeting": {
    "id": "id-unico-da-reuniao",
    "title": "Alinhamento semanal",
    "url": "https://link-da-gravacao-ou-ata",
    "action_items": [
      "Enviar relatório de vendas até 18/12",
      { "text": "Atualizar planilha de custos", "assignee": "Ana", "due": "sexta" }
    ]
  }
}
```

Também são aceitos `title`/`action_items` na raiz, os sinônimos `topic`, `tasks`, `next_steps`, `summary`, `notes`, `transcript` (é usado o trecho de "Próximas etapas"/"Action items") ou texto puro, uma ação por linha. Enviar a mesma reunião (mesmo `id`) de novo não duplica nada.

## Testes

`backend/tests/test_capture.py` simula o Google (`httpx.MockTransport`) e cobre: conexão OAuth com token criptografado, Gmail (inclusive sem duplicar quando webhook e tick se sobrepõem), modo revisão, pasta do Drive + anotações do Meet, Agenda (criar/remarcar/cancelar/não ressuscitar), webhooks com tokens inválidos, renovação de canais, acesso revogado e o webhook de reuniões.
