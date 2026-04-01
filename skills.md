# Skill: Avenida (GHL com PIT, sem OAuth)

## Objetivo
Este skill define como executar os comandos do agente da Avenida Veiculos usando apenas `PIT` (Private Integration Token) na HighLevel API.

## Escopo confirmado
- Manter:
  - `CMD_CONTINUAR_CONVERSA`
  - `CMD_RESPONDER_FAQ`
  - `CMD_INICIAR_AGENDAMENTO`
  - `CMD_ESCALAR_VENDEDOR`
  - `CMD_ENCERRAR_CONVERSA`
- Remover do fluxo:
  - `CMD_CONSULTAR_ESTOQUE`
  - `CMD_SUGERIR_ALTERNATIVAS`

## Autenticacao PIT
Headers obrigatorios:
- `Authorization: Bearer <PIT_TOKEN>`
- `Version: 2021-07-28`
- `Accept: application/json`
- `Content-Type: application/json` (quando houver body)

Base URL:
- `https://services.leadconnectorhq.com`

## Parametros operacionais (Avenida)
- `locationId`: `I9mx7teQvrxMQWBwKtlP`
- `timezone`: `America/Sao_Paulo`
- `calendarId_video_chamada`: `xGS10kYiecPS0nOqoTvR`
- `calendarId_visita`: `1o6YCIVY1SopSv4oOK8K`
- `workflowId_escalar_vendedor`: `5cb2749c-cfcc-4ef0-88d6-c39db34bfd51`
- `workflowId_encerrar_conversa`: `aa3fb8d4-f8d4-4340-9279-a4782b820ae4`
- Politica de workflow: `so se nao estiver` (idempotente)
- Regra tecnica sem endpoint de consulta:
  - manter flag interna por conversa (`ghl_actions.*`)
  - se endpoint de inclusao retornar erro de duplicidade, tratar como sucesso

## Mapa comando -> tool/acao -> endpoint

### 1) CMD_CONTINUAR_CONVERSA
Tool/acao:
- Gerar resposta da IA e enviar ao lead.

Endpoints:
- `POST /conversations/messages`

### 2) CMD_RESPONDER_FAQ
Tool/acao:
- Selecionar resposta de FAQ e enviar ao lead.

Endpoints:
- `POST /conversations/messages`

### 3) CMD_INICIAR_AGENDAMENTO
Tool/acao:
- Buscar agendas disponiveis.
- Buscar slots livres.
- Confirmar dia/horario com cliente.
- Criar compromisso no calendario correto (Video Chamada ou Visita).

Endpoints:
- `GET /calendars/`
- `GET /calendars/:calendarId/free-slots`
- `POST /calendars/events/appointments`

Referencia oficial:
- https://marketplace.gohighlevel.com/docs/ghl/calendars/create-appointment

### 4) CMD_ESCALAR_VENDEDOR
Tool/acao:
- Inserir contato no workflow de repasse comercial.

Endpoints:
- `POST /contacts/:contactId/workflow/:workflowId`

Referencia oficial:
- https://marketplace.gohighlevel.com/docs/ghl/contacts/add-contact-to-workflow

### 5) CMD_ENCERRAR_CONVERSA
Tool/acao:
- Gerar resumo final.
- Criar nota no contato com resumo da conversa.
- Adicionar contato no workflow de encerramento/pos-atendimento.
- Observacao: nao ha endpoint nativo para "fechar conversa" por status.

Endpoints:
- `POST /contacts/:contactId/notes`
- `POST /contacts/:contactId/workflow/:workflowId`

Referencia oficial:
- https://marketplace.gohighlevel.com/docs/ghl/contacts/create-note
- https://marketplace.gohighlevel.com/docs/ghl/contacts/add-contact-to-workflow

## Contratos operacionais recomendados

### Agendamento (video/visita)
Entrada minima:
- `contactId`
- `locationId`
- `calendarId` (video ou visita)
- `selectedSlot` (datetime + timezone)
- `appointmentType` (`VIDEO_CALL` ou `VISIT`)

Saida esperada:
- `appointmentId`
- `calendarId`
- `startTime`
- `status`

### Escalonamento
Entrada minima:
- `contactId`
- `workflowId_escalonamento`
- `reason` (simulacao/preco/tato comercial/qualificacao trade)

Saida esperada:
- confirmacao de insercao no workflow

### Encerramento
Entrada minima:
- `contactId`
- `workflowId_encerramento`
- `summaryNote` (texto padrao com:
  - intencao do lead
  - status de qualificacao
  - resultado final
  - proximo passo)

Saida esperada:
- `noteId`
- confirmacao de insercao no workflow

Template padrao sugerido para `summaryNote`:

```text
[Resumo de Encerramento - IA]
- Motivo: {{reason}}
- Interesse principal: {{vehicle_interest}}
- Metodo de negociacao: {{negotiation_method}}
- Agendamento: {{scheduling_status}} {{scheduling_slot}}
- Desfecho: {{outcome}}
- Proximo passo: {{next_step}}
```

Mapeamento de `reason`:
- `ESCALACAO_VENDEDOR`
- `ENCERRAMENTO_SOLICITADO_CLIENTE`
- `ENCERRAMENTO_POS_AGENDAMENTO`
- `ENCERRAMENTO_SEM_INTERESSE`

## Seguranca e resiliencia
- Guardar PIT em secret manager.
- Nao logar token nem payload sensivel.
- Retry com backoff para `429` e `5xx`.
- Tratar `401`, `403`, `422` com logs estruturados.

## Observacao sobre docs
As paginas oficiais acima expõem claramente metodo e path dos endpoints. Campos exatos de payload/resposta podem variar por tenant/versao da doc renderizada. Antes de codar em producao, validar o schema no proprio endpoint "Request" da sua conta.

## Referencias oficiais
- Create appointment: https://marketplace.gohighlevel.com/docs/ghl/calendars/create-appointment
- Add Contact to Workflow: https://marketplace.gohighlevel.com/docs/ghl/contacts/add-contact-to-workflow
- Create Note: https://marketplace.gohighlevel.com/docs/ghl/contacts/create-note
- Authorization/PIT: https://marketplace.gohighlevel.com/docs/Authorization/authorization_doc
- Scopes: https://marketplace.gohighlevel.com/docs/Authorization/Scopes
