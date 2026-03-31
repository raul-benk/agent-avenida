[https://app.clickup.com/9007072151/v/dc/8cdu0wq-127133/8cdu0wq-242793](https://app.clickup.com/9007072151/v/dc/8cdu0wq-127133/8cdu0wq-242793) | Framework Técnico AI

Com esse framework já dá para sair do nível “ideia” e montar um plano técnico bem concreto. O documento descreve um pipeline multiagente maduro, com estado de conversa, fila FIFO de 13 mensagens, sincronização entre agentes, Maestro como orquestrador, Lista Evolutiva por chunks, agendamento e envio por canal.

---

# Tradução do framework atual para arquitetura Python

### Equivalente conceitual:

No GHL hoje vocês têm:

- triggers de entrada
- workflows encadeados
- campos CRM como memória/estado
- módulos GPT como “etapas inteligentes”
- webhooks e ações de saída

Na VPS em Python, isso vira:

- **API backend** para receber eventos do frontend e do CRM
- **orquestrador de conversa** para decidir qual etapa roda
- **store de estado** próprio
- **workers assíncronos** para tarefas paralelas
- **adaptador GHL** para leitura/escrita no CRM
- **adaptador LLM** para Analista Emocional, Coletor, Maestro, Professor, Agendador e Comunicador

### Arquitetura recomendada:

Eu montaria em **camadas**, assim:

1️⃣ API Layer - Responsável por expor endpoints como:

- `POST /webhooks/ghl/message-received`
- `POST /conversations/{id}/messages`
- `POST /webhooks/ghl/status-update`
- `POST /webhooks/ghl/booking-result`
- `GET /conversations/{id}`
- `GET /contacts/{id}/state`

2️⃣ Application Layer - Onde vivem os casos de uso:

- receber mensagem
- empilhar mensagem na FIFO
- atualizar contexto
- disparar análises em paralelo
- aguardar sincronização
- executar Maestro
- acionar comunicador
- iniciar agendamento
- encerrar ou escalar

3️⃣ Domain Layer - Entidades e regras de negócio:

- `Conversation`
- `ContactState`
- `Message`
- `EmotionalStatus`
- `EvolutionList`
- `Command`
- `Channel`
- `AttendancePhase`

4️⃣ Infrastructure Layer - Integrações:

- GHL API client
- banco de dados
- fila/worker
- LLM provider
- logs/observabilidade
- cache/lock distribuído

### Stack sugerida

Para esse caso eu recomendo:

- **FastAPI** para API
- **PostgreSQL** para persistência
- **Redis** para fila leve, lock e cache
- **Celery** ou **RQ/Arq** para processamento assíncrono
- **SQLAlchemy** para ORM
- **Pydantic** para contratos e validação
- **Alembic** para migrations
- **OpenAI SDK** ou gateway próprio para os agentes
- **Structlog** ou logging JSON
- **Docker + Nginx** na VPS

MVP: Se quiser algo mais simples para a v1:

- FastAPI + PostgreSQL + Redis + background tasks / Dramatiq já resolve bem.

## Como mapear os workflows do GHL para serviços Python

### Workflow atual → Serviço backend

**Config / Entrada**

- vira um `ConversationEntryService`
- verifica se a conversa está ativa
- cria ou reabre contexto
- marca controle de IA

**1.0 Atualização de Contexto**

- vira `ContextUpdateService`
- identifica canal
- inicializa estado
- faz o shift da fila FIFO
- normaliza mensagem texto/áudio

**2.1 Analista Emocional**

- vira `EmotionalAnalysisService`
- roda a cada 3 mensagens
- sempre grava flag de conclusão, mesmo sem análise pesada

**2.2 Analista de Dados**

- vira `DataCollectionService`
- atualiza a Lista Evolutiva
- detecta marcos
- injeta chunks
- executa revisão de dados

**3 Maestro**

- vira `OrchestratorService`
- aguarda pré-condições
- roda comando estratégico
- limpa flags
- despacha próxima ação

**Agendador**

- vira `SchedulingService`
- conduz a conversa de agendamento
- chama endpoint externo ou GHL

**Comunicador**

- vira `MessageComposerService`
- gera resposta final
- divide por `|||` se necessário
- envia para o canal correto
- reempilha resposta do agente

Isso respeita quase 1:1 o framework documentado.

## O ponto mais importante: não usar o CRM como banco principal

No framework atual, muitos estados vivem em campos do CRM porque o GHL exige isso. No backend Python, eu recomendo inverter:

Na VPS, o banco principal deve guardar:

- estado da conversa
- fila das 13 mensagens
- status emocional
- Lista Evolutiva completa
- última decisão do Maestro
- histórico de comandos
- auditoria de prompts e outputs
- tentativas de envio/agendamento
- locks de processamento

No GHL, vocês mantêm:

- dados necessários para operação comercial
- campos de espelhamento
- tags úteis para equipe
- eventos necessários para integração

Ou seja:

- **Postgres = source of truth operacional**
- **GHL = source of truth comercial / CRM**

Isso reduz fragilidade, custo de API e dependência de campos espalhados.

## Modelagem de dados recomendada

### Tabelas principais

**contacts**

- `id`
- `ghl_contact_id`
- `name`
- `phone`
- `instagram_id`
- `created_at`
- `updated_at`

**conversations**

- `id`
- `contact_id`
- `channel`
- `phase` (`ATENDIMENTO`, `AGENDAMENTO`, `ENCERRADA`, `ESCALADA`)
- `ai_active`
- `assigned_human`
- `last_message_at`

**messages**

- `id`
- `conversation_id`
- `author` (`CLIENTE`, `AGENTE`, `HUMANO`, `SISTEMA`)
- `channel`
- `content`
- `content_type`
- `transcription`
- `external_message_id`
- `created_at`

**conversation_fifo_snapshot**

- ou derivado de query, ou tabela/JSON com as 13 últimas

**emotional_analysis**

- `id`
- `conversation_id`
- `score_counter`
- `status_json`
- `last_analyzed_at`

**service_flags**

- `conversation_id`
- `score_updated`
- `list_info_updated`
- `processing_lock`
- `updated_at`

**evolution_list**

- `conversation_id`
- `version`
- `data_json`
- `current_chunk_keys`
- `updated_at`

**maestro_outputs**

- `id`
- `conversation_id`
- `command`
- `payload_json`
- `raw_output`
- `created_at`

**appointments**

- `id`
- `conversation_id`
- `status`
- `slot`
- `store`
- `scheduled_for`
- `payload_json`

**integration_events**

- para webhooks recebidos/enviados, retries e auditoria

## Orquestração: síncrono vs assíncrono

Seu framework atual tem uma parte claramente paralela: Analista Emocional + Analista de Dados, e depois o Maestro só executa quando as flags estão prontas. Isso está explícito na documentação.

Em Python eu faria assim:

### Ao receber mensagem:

1. persistir mensagem
2. atualizar contexto/FIFO
3. criar um `processing_cycle_id`
4. enfileirar:
    - `run_emotional_analysis(processing_cycle_id)`
    - `run_data_collector(processing_cycle_id)`

### Depois:

- cada worker marca sua conclusão numa tabela de sincronização
- um terceiro job (`try_run_maestro`) verifica:
    - as duas flags concluídas, ou
    - `phase == AGENDAMENTO`

Isso é mais robusto do que tentar esperar tudo dentro de uma request HTTP.

## Máquina de estados recomendada

O campo `Fase_ai` do framework já é praticamente uma state machine.

Eu formalizaria assim:

### Estados principais

- `IDLE`
- `ATENDIMENTO`
- `AGENDAMENTO`
- `ESCALADO_HUMANO`
- `ESCALADO_SETOR`
- `ENCERRADO`
- `FINANCIAMENTO_ENVIADO`

### Eventos

- `MESSAGE_RECEIVED`
- `MAESTRO_CMD_CONTINUAR`
- `MAESTRO_CMD_INICIAR_AGENDAMENTO`
- `MAESTRO_CMD_ESCALAR_ATENDENTE`
- `MAESTRO_CMD_ESCALAR_OUTROS_SETORES`
- `MAESTRO_CMD_ENVIAR_SIMULACAO_FINANCIAMENTO`
- `AGENDAMENTO_CONFIRMADO`
- `AGENDAMENTO_CANCELADO`

### Benefício

Fica muito mais fácil:

- testar
- logar
- evitar loops
- reprocessar mensagens
- depurar incidentes

## Lista Evolutiva: mantenham exatamente esse conceito

Essa é uma das partes mais valiosas do framework. O documento deixa claro que a `Informações de atendimento` é um JSON dinâmico que cresce por chunks, e que a lógica de adicionar chunks não deve ficar na LLM, mas no workflow/orquestrador.

Eu manteria isso igual, mas implementado assim:

### Estrutura

- `evolution_schema` no repositório
- `chunk_templates/`
- `decision_matrix.yaml` ou JSON
- `guards` por chunk para impedir duplicação

### Exemplo

```
chunks/
  00_cliente_base.json
  01_compra.json
  01_troca.json
  02_compra_joinville_true.json
  02_compra_joinville_false.json
  ...
```

### Regra de ouro no backend

- o coletor **preenche valores**
- o orquestrador **decide qual chunk entra**
- a LLM **não altera a estrutura do processo**

Essa separação está perfeita no framework atual e vale preservar.

## 10. Como integrar com o frontend que já existe

Como o frontend vai simular a conversa, o backend deve expor uma interface limpa e independente do GHL.

### Fluxo ideal

1. frontend envia mensagem para o backend
2. backend persiste
3. backend executa pipeline
4. backend devolve:
    - status da conversa
    - mensagens do agente
    - estado atual
    - se há transição de fase
5. frontend renderiza como chat

### Endpoints mínimos

- `POST /chat/{conversation_id}/message`
- `GET /chat/{conversation_id}/messages`
- `GET /chat/{conversation_id}/state`
- `POST /chat/{conversation_id}/simulate-maestro`
- `POST /chat/{conversation_id}/handoff-human`

### Para homologação

Criem dois modos:

- **simulation mode**: sem mandar nada ao GHL
- **live mode**: sincroniza com CRM real

Isso acelera muito desenvolvimento e QA.

## 11. Contratos entre backend e CRM

Você comentou que vai usar endpoints do CRM como “recebe mensagem, envia mensagem, cria agendamento”. Então vale criar um **adapter layer**.

### Nunca espalhar chamadas GHL pelo código

Criem uma interface tipo:

```
classCRMGateway:
defsend_message(...)
defcreate_appointment(...)
defupdate_contact_fields(...)
defadd_tag(...)
defremove_tag(...)
defget_contact(...)
defrecord_note(...)
```

E uma implementação:

```
classGoHighLevelGateway(CRMGateway):
    ...
```

Assim, se algum endpoint mudar, só o adapter muda.

## 12. Prompts e agentes: manter, mas versionar fora do CRM

O documento mostra uma governança muito boa de prompts, schemas e chunks.

Na VPS eu sugiro:

### Em vez de guardar a versão oficial no CRM:

guardar no repositório:

- `prompts/analista_emocional.json`
- `prompts/analista_de_dados.json`
- `prompts/maestro.json`
- `prompts/professor.json`
- `prompts/agendador.json`
- `prompts/comunicador.txt` ou `.json`

### No banco

salvar por execução:

- prompt_version
- model
- input resumido/hash
- raw output
- parsed output
- tempo de execução
- custo estimado

Isso dá rastreabilidade real.

## 13. Observabilidade e operação

Esse projeto vai precisar de observabilidade desde o início.

### Logs essenciais

- mensagem recebida
- ciclo iniciado
- análises disparadas
- flags marcadas
- Maestro executado
- CMD retornado
- resposta enviada
- erro de integração
- retry agendado

### Métricas essenciais

- tempo por ciclo
- taxa de escalada para humano
- taxa de agendamento
- taxa de erro por endpoint GHL
- quantas vezes cada CMD aparece
- quantos ciclos travam antes do Maestro

### Alertas

- fila parada
- erro no envio de mensagens
- Maestro sem rodar após X segundos
- falha recorrente no agendamento

## 14. Segurança e robustez

Como envolve CRM e mensagens reais:

- autenticação entre frontend e backend
- assinatura/verificação nos webhooks
- idempotência por evento
- retry com backoff
- lock por conversa
- rate limiting
- sanitização de input
- proteção contra prompt injection no histórico
- segregação entre ambiente `sandbox` e `prod`

O próprio framework já tem uma preocupação correta com trust boundary nos prompts. Isso deve continuar no backend.

## Plano de desenvolvimento em fases

### Fase 1 — Fundação

- FastAPI
- Postgres
- Redis
- autenticação
- models
- migrations
- logs
- estrutura de projeto

### Fase 2 — Núcleo conversacional

- conversations/messages
- FIFO 13 mensagens
- phase machine
- flags de sincronização
- ciclo de processamento

### Fase 3 — Agentes

- analista emocional
- analista de dados
- maestro
- comunicador

### Fase 4 — Lista Evolutiva

- chunks em arquivo
- matriz de decisão
- guards
- revisão de dados

### Fase 5 — Integração CRM

- receber mensagem
- enviar mensagem
- atualizar contato/campos
- tags
- notas/oportunidades

### Fase 6 — Agendamento

- agendador
- slots
- webhook de booking
- cancelamento

### Fase 7 — Frontend e simulação

- endpoints de chat
- polling/websocket
- modo simulação
- painel de debug

### Fase 8 — Observabilidade e hardening

- métricas
- retries
- DLQ
- dashboards
- testes de carga

## 16. Estrutura de pastas sugerida

```
app/
  api/
    routes/
  core/
    config.py
    logging.py
    security.py
  domain/
    entities/
    enums/
    services/
    rules/
  application/
    use_cases/
    orchestrators/
    dto/
  infrastructure/
    db/
    repositories/
    crm/
    llm/
    queue/
    cache/
  prompts/
  chunks/
  schemas/
  workers/
  tests/
```

## 17. MVP mais inteligente

Para não ficar grande demais no começo, eu faria o MVP com esse recorte:

- 1 canal apenas
- texto apenas
- FIFO
- Lista Evolutiva
- Analista de Dados
- Maestro
- Comunicador
- transição para Agendamento
- envio/recebimento via CRM
- painel simples de inspeção

Depois adicionaria:

- áudio
- analista emocional
- professor
- múltiplos canais
- follow-up
- dashboards mais completos