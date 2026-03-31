Integração real com GoHighLevel

## 1. Objetivo do V2

O V2 deixa de ser apenas “backend conversacional com adapter CRM” e passa a ser uma **plataforma multi-location conectada de verdade ao GHL**, capaz de:

- receber mensagens e eventos reais do CRM via webhook
    
- responder via Conversations API
    
- criar/atualizar contatos
    
- consultar calendários e slots
    
- criar appointments
    
- rotear corretamente cada operação para o **token e `locationId` certos**
    
- suportar **mais de uma operação/unidade/loja** no mesmo backend
    

A documentação oficial confirma que o HighLevel expõe APIs para **Contacts**, **Conversations/Messages** e **Calendars/Calendar Events**, que são exatamente os blocos necessários para esse projeto. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/contacts/contacts/index.html "Contacts | HighLevel API"))

---

## 2. Leitura prática da API atual do CRM

## 2.1 Autenticação disponível

O GHL hoje suporta dois caminhos relevantes para vocês:

### A. PIT por sub-account/location

É o caminho mais simples para integração backend-to-backend. O PIT:

- é gerado na UI
    
- é escopado
    
- não faz auto-refresh
    
- funciona com API v2.0
    
- existe em contexto agency e sub-account/location. ([App Marketplace](https://marketplace.gohighlevel.com/docs/oauth/SandboxPIT/index.html "Private Integration Tokens (PIT) for Sandbox Accounts | HighLevel API"))
    

### B. OAuth 2.0 / Marketplace App

É o caminho mais robusto para produto distribuído, com:

- `POST /oauth/token`
    
- possibilidade de token por company/location
    
- possibilidade de gerar **location access token** a partir de **agency token**
    
- consulta de locations onde o app está instalado. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/oauth/get-access-token/index.html "Get Access Token | HighLevel API"))
    

## 2.2 Recursos da API que importam para o projeto

### Conversas e mensagens

A API de Conversations cobre:

- criar conversa
    
- consultar conversa
    
- atualizar conversa
    
- enviar mensagem
    
- adicionar inbound message
    
- listar mensagens por conversa. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/conversations/conversations/index.html "Conversations | HighLevel API"))
    

### Contatos

A API de Contacts cobre:

- create
    
- update
    
- upsert
    
- get/search/list.  
    A doc também chama atenção para o comportamento do **upsert** e a política de duplicidade por email/telefone no nível da location. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/contacts/contacts/index.html "Contacts | HighLevel API"))
    

### Calendário e agendamento

A API de Calendars cobre:

- listar calendários de uma location
    
- consultar free slots
    
- criar calendário
    
- criar appointment / calendar event. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/calendars/calendars/index.html "Calendars | HighLevel API"))
    

### Webhooks

A documentação recomenda:

- responder rápido
    
- processar assíncrono
    
- armazenar IDs para evitar duplicidade
    
- migrar para verificação de `X-GHL-Signature`, já que `X-WH-Signature` tem depreciação marcada para **1 de julho de 2026**. ([App Marketplace](https://marketplace.gohighlevel.com/docs/webhook/WebhookIntegrationGuide/index.html "Webhook Integration Guide | HighLevel API"))
    

---

## 3. Decisão arquitetural principal do V2

## Recomendação: arquitetura **multi-tenant por location**

Cada conversa no seu backend deve estar sempre vinculada a:

- `tenant_id` interno
    
- `provider = ghl`
    
- `location_id`
    
- `crm_auth_profile_id`
    

Em outras palavras:  
**não existe chamada ao GHL “solta”**.  
Toda chamada deve acontecer dentro de um **contexto de location**.

Isso é importante porque:

- contatos vivem em location
    
- calendários vivem em location
    
- appointments exigem `locationId`
    
- permissões e escopos dependem do token/contexto. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/calendars/create-appointment/index.html "Create appointment | HighLevel API"))
    

---

## 4. Estratégias de autenticação no V2

## 4.1 Estratégia recomendada para começar: **PIT por location**

Para um projeto operacional interno, com locations conhecidas e controladas, o melhor V2 é:

- gerar um **PIT por location**
    
- armazenar cada token de forma segura
    
- mapear cada conversa ao `locationId`
    
- usar sempre o token daquela location
    

### Vantagens

- simples
    
- sem fluxo OAuth
    
- menos moving parts
    
- mais rápido para colocar em produção
    

### Limitações

- rotação manual
    
- onboarding manual de novas locations
    
- menos elegante para distribuição em escala
    

Isso é compatível com a doc, porque PIT funciona em contexto de sub-account/location e não depende de consent flow. ([App Marketplace](https://marketplace.gohighlevel.com/docs/oauth/SandboxPIT/index.html "Private Integration Tokens (PIT) for Sandbox Accounts | HighLevel API"))

## 4.2 Estratégia de evolução: **Hybrid Auth**

Depois, o sistema pode suportar também:

- **PIT mode** para clientes/locations fixas
    
- **OAuth mode** para instalações marketplace ou agency-driven
    

Nesse desenho:

- se houver `auth_mode = PIT_LOCATION`, usa PIT fixo da location
    
- se houver `auth_mode = OAUTH_LOCATION`, usa access token/refresh token daquela instalação
    
- se houver `auth_mode = AGENCY_DERIVED`, usa agency token para gerar/revalidar token da location quando necessário. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/oauth/get-access-token/index.html "Get Access Token | HighLevel API"))
    

---

## 5. Modelo de autenticação V2

## 5.1 Tabela `crm_auth_profiles`

```text
id
provider                    # ghl
auth_mode                   # PIT_LOCATION | OAUTH_LOCATION | AGENCY_DERIVED
company_id                  # se aplicável
location_id                 # principal
pit_token_encrypted         # se auth_mode = PIT_LOCATION
access_token_encrypted      # se oauth
refresh_token_encrypted     # se oauth
token_expires_at            # se oauth
scopes_json
is_active
created_at
updated_at
```

## 5.2 Tabela `tenant_locations`

```text
id
tenant_id
location_id
company_id
location_name
crm_auth_profile_id
default_calendar_id
default_assigned_user_id
default_channel
is_active
```

## 5.3 Regra de resolução de token

Toda chamada ao GHL deve passar por um `TokenResolver`:

```python
def resolve_credentials(location_id: str) -> ResolvedCredentials:
    # 1. encontrar auth_profile da location
    # 2. se PIT_LOCATION -> retorna PIT
    # 3. se OAUTH_LOCATION -> verifica expiração / refresh
    # 4. se AGENCY_DERIVED -> gera ou recupera location token
```

---

## 6. Componentes novos do Blueprint V2

## 6.1 `GHLAuthService`

Responsável por:

- resolver token por location
    
- validar escopos
    
- rotacionar refresh token se OAuth
    
- gerenciar fallback agency → location token
    

## 6.2 `GHLTenantRouter`

Responsável por:

- rotear cada conversa/evento para a location correta
    
- evitar envio com token errado
    
- centralizar multi-location
    

## 6.3 `GHLWebhookIngestionService`

Responsável por:

- receber webhooks do GHL
    
- validar assinatura `X-GHL-Signature`
    
- armazenar `webhookId`
    
- responder 200 rapidamente
    
- empurrar o processamento para fila. ([App Marketplace](https://marketplace.gohighlevel.com/docs/webhook/WebhookIntegrationGuide/index.html "Webhook Integration Guide | HighLevel API"))
    

## 6.4 `GHLConversationGateway`

Responsável por:

- criar conversa
    
- obter conversa
    
- obter mensagens
    
- enviar mensagem
    
- adicionar inbound message. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/conversations/conversations/index.html "Conversations | HighLevel API"))
    

## 6.5 `GHLContactGateway`

Responsável por:

- create/upsert/update/get/search contact
    
- espelhar custom fields relevantes
    
- controlar deduplicação com base em estratégia por location. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/contacts/contacts/index.html "Contacts | HighLevel API"))
    

## 6.6 `GHLCalendarGateway`

Responsável por:

- listar calendários da location
    
- consultar free slots
    
- criar appointment. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/calendars/calendars/index.html "Calendars | HighLevel API"))
    

---

## 7. Blueprint V2 — Fluxos reais com CRM

## 7.1 Fluxo real de mensagem inbound vinda do GHL

1. GHL dispara webhook para seu backend
    
2. backend valida assinatura
    
3. backend registra `webhook_id` e faz dedupe
    
4. backend resolve `location_id`
    
5. backend resolve token da location
    
6. backend sincroniza contato/conversa local
    
7. backend persiste mensagem
    
8. backend roda pipeline IA
    
9. backend gera resposta
    
10. backend envia resposta via `POST /conversations/messages` usando o token da location correta. ([App Marketplace](https://marketplace.gohighlevel.com/docs/webhook/WebhookIntegrationGuide/index.html "Webhook Integration Guide | HighLevel API"))
    

## 7.2 Fluxo real de envio de mensagem pelo frontend

1. usuário interage no frontend
    
2. backend já conhece `conversation_id` e `location_id`
    
3. pipeline processa
    
4. se modo “simulação local”, só devolve ao frontend
    
5. se modo “live CRM”, envia também ao GHL via Conversations API. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/conversations/send-a-new-message/index.html "Send a new message | HighLevel API"))
    

## 7.3 Fluxo real de agendamento

1. Maestro decide iniciar agendamento
    
2. backend identifica `calendar_id` da location
    
3. chama free slots
    
4. apresenta opções ao lead
    
5. ao confirmar, cria appointment com `calendarId`, `locationId`, `contactId`, `startTime`, `endTime`
    
6. persiste retorno no banco local
    
7. opcionalmente atualiza custom fields/tags no CRM. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/calendars/calendars/index.html "Calendars | HighLevel API"))
    

---

## 8. Mapeamento de entidades locais ↔ GHL

## 8.1 Contato

Local:

- `contact.id` interno
    
- `external_contact_id`
    
- `location_id`
    

GHL:

- `contactId` por location
    

### Regra

Nunca assumir que o mesmo lead em duas locations é o mesmo `contactId` externo.  
A chave correta no backend deve ser algo como:

```text
(provider = ghl, location_id, external_contact_id)
```

## 8.2 Conversa

Local:

- `conversation.id`
    
- `external_conversation_id`
    
- `location_id`
    

GHL:

- `conversationId`
    

## 8.3 Agendamento

Local:

- `appointment.id`
    
- `external_appointment_id`
    
- `location_id`
    
- `calendar_id`
    

GHL:

- appointment/calendar event vinculado a `locationId` e `calendarId`. ([App Marketplace](https://marketplace.gohighlevel.com/docs/ghl/calendars/create-appointment/index.html "Create appointment | HighLevel API"))
    

---

## 9. Contratos reais do adapter GHL

Eu estruturaria o adapter assim:

```python
class GHLGateway:
    async def get_or_create_contact(...)
    async def update_contact(...)
    async def create_conversation(...)
    async def get_conversation(...)
    async def list_messages(...)
    async def send_message(...)
    async def add_inbound_message(...)
    async def list_calendars(...)
    async def get_free_slots(...)
    async def create_appointment(...)
```

E por baixo:

```python
class GHLClientFactory:
    async def for_location(self, location_id: str) -> GHLClient:
        # resolve PIT ou OAuth válido
```

Como o SDK Python oficial já é async-first e cobre token automation, webhook helpers e PIT, ele é um bom candidato para essa camada. ([App Marketplace](https://marketplace.gohighlevel.com/docs/sdk/python/index.html "HighLevel Python SDK | HighLevel API"))

---

## 10. Estrutura de dados V2

Além do modelo do V1, o V2 precisa destas tabelas novas:

## `crm_locations`

```text
id
tenant_id
provider                  # ghl
company_id
location_id
name
timezone
default_calendar_id
default_user_id
crm_auth_profile_id
metadata_json
```

## `crm_webhook_events`

```text
id
provider
webhook_id
event_type
location_id
payload_json
signature_verified
processing_status
received_at
processed_at
```

## `crm_resource_links`

```text
id
tenant_id
provider
location_id
resource_type             # contact | conversation | appointment | calendar
internal_id
external_id
created_at
```

## `crm_sync_log`

```text
id
location_id
operation                 # send_message / upsert_contact / create_appointment
request_json
response_json
status_code
success
created_at
```

---

## 11. Multi-location de verdade: regra operacional

O V2 precisa assumir desde o início que você pode ter:

- Loja A → `locationId = L001`, `pit = PIT_A`
    
- Loja B → `locationId = L002`, `pit = PIT_B`
    
- Loja C → `locationId = L003`, `pit = PIT_C`
    

### Regra de ouro

A conversa deve sempre carregar `location_id` como campo obrigatório.

Sem isso, você corre risco de:

- enviar mensagem na location errada
    
- consultar calendário errado
    
- criar agendamento no calendário errado
    
- atualizar contato em unidade errada
    

## Estratégia prática

No momento em que o lead entra, o backend deve descobrir a location por uma destas fontes:

1. webhook já traz contexto da location
    
2. frontend inicia a conversa já informando `location_id`
    
3. link/source/campaign mapeia para uma location padrão
    
4. regra de roteamento por origem/canal
    

Se não houver `location_id`, a conversa não deve entrar em modo live.

---

## 12. Segurança do V2

## 12.1 Segredos

- PITs e refresh tokens devem ficar criptografados em repouso
    
- nunca armazenar em texto puro no banco
    
- usar Vault, Doppler, AWS Secrets Manager ou KMS local
    

## 12.2 Webhooks

- validar `X-GHL-Signature`
    
- tratar `X-WH-Signature` apenas como legado de transição
    
- deduplicar por `webhookId`
    
- responder 200 rápido e processar em fila. ([App Marketplace](https://marketplace.gohighlevel.com/docs/webhook/WebhookIntegrationGuide/index.html "Webhook Integration Guide | HighLevel API"))
    

## 12.3 Escopos mínimos

Gerar PITs com o mínimo de escopos necessário:

- contacts
    
- conversations/messages
    
- calendars/appointments
    
- oauth.readonly/oauth.write só se usar fluxo híbrido OAuth
    

---

## 13. Pastas do projeto no V2

```text
app/
  api/
    routes/
      webhooks_ghl.py
      chat.py
      crm_admin.py
  core/
    config.py
    security.py
    encryption.py
  crm/
    ghl/
      auth_service.py
      token_resolver.py
      client_factory.py
      webhooks.py
      conversations.py
      contacts.py
      calendars.py
      schemas.py
  domain/
    conversations/
    scheduling/
    orchestration/
  infrastructure/
    db/
    queue/
    cache/
  workers/
    process_ghl_webhook.py
    run_conversation_cycle.py
    sync_contact.py
    create_appointment.py
```

---

## 14. Endpoints internos do seu backend no V2

## Webhooks GHL

- `POST /api/v2/webhooks/ghl`
    

## Administração de locations

- `POST /api/v2/admin/locations`
    
- `POST /api/v2/admin/locations/{location_id}/pit`
    
- `GET /api/v2/admin/locations`
    
- `PATCH /api/v2/admin/locations/{location_id}`
    

## Chat/runtime

- `POST /api/v2/chat/{conversation_id}/messages`
    
- `GET /api/v2/chat/{conversation_id}/state`
    
- `GET /api/v2/chat/{conversation_id}/messages`
    

## Scheduling

- `GET /api/v2/locations/{location_id}/slots`
    
- `POST /api/v2/locations/{location_id}/appointments`
    

---

## 15. Blueprint V2 de implementação por fases

## Fase 1 — CRM Connectivity Foundation

- tabela de locations
    
- tabela de auth profiles
    
- criptografia de tokens
    
- `TokenResolver`
    
- `GHLClientFactory`
    
- teste real com 2 `locationId` diferentes
    

## Fase 2 — Contacts + Conversations reais

- upsert de contato
    
- create/get conversation
    
- send/list messages
    
- sincronização inbound via webhook
    

## Fase 3 — Pipeline IA live

- plugar seu Maestro/Comunicador no fluxo real
    
- resposta indo para o GHL de verdade
    
- logs por location
    

## Fase 4 — Calendars + Appointment

- list calendars
    
- free slots
    
- create appointment
    
- confirmação e persistência local
    

## Fase 5 — Hardening

- retries
    
- circuit breaker
    
- fila de dead letters
    
- dashboards por location
    
- fallback PIT/OAuth
    

---

## 16. Minha recomendação de arquitetura final

Para o seu caso, eu recomendo este desenho:

### Agora

**PIT por location** como padrão

### Depois

**Suporte híbrido PIT + OAuth**

Isso entrega:

- velocidade de implantação
    
- simplicidade operacional
    
- compatibilidade com expansão futura
    
- isolamento correto por unidade/location
    

---

## 17. O próximo passo lógico

O próximo passo lógico é **fechar a matriz de tenancy e autenticação**.

Você precisa decidir, para cada unidade/loja:

- qual `locationId` será atendido
    
- qual `calendarId` será usado
    
- qual token será usado
    
- se essa location entra por PIT ou por OAuth
    
- quais escopos essa location realmente precisa
    

Sem isso, o código pode ser bem escrito, mas a integração real continua ambígua.
