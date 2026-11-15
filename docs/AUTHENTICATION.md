# PULSE — Arquitetura de Autenticação e Segurança (`docs/AUTHENTICATION.md`)

## Estratégia de Sessão (HttpOnly Cookies + Bearer Fallback)

Para evitar exposição de tokens a scripts (XSS) via `localStorage`, o PULSE adota **cookies `HttpOnly` + `SameSite=Lax`** de ponta a ponta entre o frontend React e o backend FastAPI:

1. **Emissão (`POST /api/v1/auth/register` e `POST /api/v1/auth/login`):**
   - O backend define dois cookies `HttpOnly`:
     - `pulse_access_token`: validade curta (`ACCESS_TOKEN_EXPIRE_MINUTES`, padrão 30 min), `path="/"`.
     - `pulse_refresh_token`: `path="/api/v1/auth"`.
       - Quando `remember_me=true`: cookie persistente (`max_age=REFRESH_TOKEN_EXPIRE_DAYS * 86400`).
       - Quando `remember_me=false`: cookie de sessão (`max_age=None`), expirando ao fechar o navegador.
   - Em desenvolvimento local HTTP (`COOKIE_SECURE=false`), `Secure=False` permite tráfego em `localhost`; em produção HTTPS (`COOKIE_SECURE=true`), `Secure=True` é obrigatório.
   - O payload JSON também retorna os tokens para compatibilidade com clientes de API/testes automatizados via `Authorization: Bearer`.

2. **Validação (`get_current_auth`):**
   - Extrai o JWT do cabeçalho `Authorization: Bearer` (se presente) ou do cookie `pulse_access_token`.
   - Valida assinatura (`HS256`), expiração (`exp`) e tipo (`type == "access"`).
   - Se o Redis estiver disponível, verifica se o `jti` do token foi revogado no logout.
   - Verifica no PostgreSQL se `User`, `Membership` e `Organization` estão ativos.
   - O `organization_id` vem **exclusivamente** do token/membership autenticado — nunca de parâmetros enviados pelo cliente.

3. **Renovação Automática (`POST /api/v1/auth/refresh`):**
   - O frontend envia `credentials: "include"`. Ao receber `401`, o `apiRequest` tenta uma única renovação via `/api/v1/auth/refresh` (lendo o cookie `pulse_refresh_token`) e repete a requisição original.

4. **Logout (`POST /api/v1/auth/logout`):**
   - Remove os cookies `pulse_access_token` e `pulse_refresh_token` e, quando o Redis está disponível, adiciona o `jti` à lista de revogação até a expiração natural do token.

5. **Recuperação de Senha:**
   - Ainda não implementada nesta fase; a interface informa claramente que o recurso está em roadmap futuro, sem botões simulados.

