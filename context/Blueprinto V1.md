Abaixo está o **Blueprint Técnico V1** para portar o framework atual do CRM para uma aplicação Python em VPS, preservando a lógica central do processo: `Fase_ai`, fila FIFO de 13 mensagens, flags de sincronização, `Informações de atendimento` como JSON evolutivo, Maestro como orquestrador, Agendador para visitas e Comunicador para resposta final. Esses elementos estão explicitamente definidos no framework atual.

# Blueprint Técnico V1

## 1. Objetivo do sistema

Construir um backend Python que receba mensagens do frontend e/ou do CRM, processe a conversa com base no framework atual e devolva a resposta correta do agente virtual, além de operar ações externas como envio de mensagem, atualização de contato e criação de agendamento. O CRM continua como sistema comercial e de canais, mas o estado operacional da IA passa a viver prioritariamente na VPS. Isso reduz a dependência dos campos do CRM, embora o framework atual use esses campos para estado, sincronização e fila.

## 2. Princípios de arquitetura

O backend deve seguir quatro princípios:

**1. O CRM não é o motor da conversa.**  
Hoje o framework depende de campos como `Fase_ai`, `Score Atualizado`, `Lista info atualizada`, `Output Maestro` e da fila `Mensagem recente` até `Mensagem recente 12`. No V1, esses dados devem existir no banco da aplicação e só serem espelhados no CRM quando necessário.

**2. O fluxo é orientado por estado.**  
O framework atual já opera como uma máquina de estados simples, especialmente com `Fase_ai` alternando entre vazio, `Atendimento` e `Agendamento`, além da tag `ia - ativa` para marcar conversa em curso.

**3. O processamento é assíncrono.**  
O Maestro só roda quando as flags necessárias estiverem prontas, ou quando a fase já for `Agendamento`. Isso pede jobs assíncronos e sincronização por ciclo de processamento.

**4. A inteligência é modular.**  
Analista Emocional, Analista de Dados, Maestro, Agendador e Comunicador devem existir como módulos independentes, com contratos de entrada e saída claros. O framework atual já define essas responsabilidades.

## 3. Arquitetura de alto nível

A solução V1 deve ter estes blocos:

### 3.1 API Backend

Responsável por receber:

- mensagens do frontend
    
- webhooks do CRM
    
- callbacks de agendamento
    
- requisições de consulta de estado
    

### 3.2 Orquestrador de Conversa

Responsável por:

- abrir ou continuar um ciclo
    
- atualizar a fila de mensagens
    
- acionar os agentes necessários
    
- aguardar flags
    
- executar o Maestro
    
- disparar resposta ou agendamento
    

### 3.3 Banco principal

Responsável por armazenar:

- contatos
    
- conversas
    
- mensagens
    
- fila lógica
    
- Lista Evolutiva
    
- análises emocionais
    
- outputs dos agentes
    
- eventos de integração
    
- auditoria
    

### 3.4 Fila/Workers

Responsável por executar:

- analista emocional
    
- analista de dados
    
- maestro
    
- comunicador
    
- agendador
    
- retries de integração
    

### 3.5 Adaptador CRM

Responsável por:

- receber mensagem do CRM
    
- enviar mensagem para canal correto
    
- atualizar campos
    
- adicionar/remover tags
    
- criar ou sincronizar agendamentos
    

## 4. Stack sugerida

Para V1, a stack mais equilibrada é:

- **FastAPI** para API
    
- **PostgreSQL** para persistência
    
- **Redis** para lock, cache e fila leve
    
- **Celery** ou **Dramatiq** para jobs
    
- **SQLAlchemy + Alembic** para ORM e migrations
    
- **Pydantic** para contratos
    
- **Docker + Nginx** para deploy
    
- **logging JSON** para observabilidade
    

Essa stack é apropriada para um fluxo com coordenação assíncrona, persistência de estado e integrações externas.

## 5. Mapa funcional do framework atual para o backend

### 5.1 Entrada do pipeline

No framework, quando `Fase_ai` está vazia, a tag `ia - ativa` é adicionada e o fluxo segue para atualização de contexto; caso contrário, nenhuma ação é feita porque o pipeline já está ativo.

No V1 isso vira:

- localizar ou criar a conversa ativa
    
- ativar a IA para aquela conversa
    
- abrir um novo ciclo de processamento
    

### 5.2 Atualização de contexto

No framework, a atualização de contexto alimenta a fila das últimas 13 mensagens e consolida o contexto da conversa. A fila é um histórico rolante de 13 entradas, com autor, mensagem e timestamp.

No V1 isso vira:

- persistir a nova mensagem
    
- recalcular a janela das últimas 13 mensagens
    
- atualizar o snapshot de contexto da conversa
    

### 5.3 Analista Emocional

No framework, existe um contador `count_emotional_score` que dispara análise emocional a cada 3 mensagens. A flag `Score Atualizado` é usada como sincronização.

No V1 isso vira:

- incrementar contador
    
- decidir se roda análise completa ou apenas marca conclusão
    
- persistir `status_emocional`
    
- marcar `score_updated = true`
    

### 5.4 Analista de Dados

No framework, ele recebe 13 mensagens e o template atual do JSON evolutivo, podendo também pular a análise pesada e apenas marcar `Lista info atualizada`. A `Informações de atendimento` é um JSON evolutivo baseado na Lista Evolutiva.

No V1 isso vira:

- ler o JSON atual
    
- extrair novos dados da conversa
    
- decidir quais chunks entram
    
- persistir nova versão da Lista Evolutiva
    
- marcar `list_info_updated = true`
    

### 5.5 Maestro

No framework, o Maestro espera até que `Score Atualizado` e `Lista info atualizada` estejam preenchidos, ou até que `Fase_ai = "Agendamento"`. Em `Atendimento`, ele usa `Informações de atendimento`, `Status emocional` e as 13 mensagens para gerar `Output Maestro`, depois roteia pelo CMD retornado e limpa as duas flags.

No V1 isso vira:

- verificar pré-condições
    
- montar contexto consolidado
    
- executar o Maestro
    
- salvar `command`, `payload` e `raw_output`
    
- resetar flags do ciclo
    
- acionar módulo seguinte
    

### 5.6 Agendador

No framework, se o output retornar `SCHEDULED`, faz POST para o webhook de booking com o JSON completo; se retornar `USER_CANCELLED` ou `CMD_END_CONVERSATION`, remove a tag `ia - ativa`; em conversa ainda em andamento, continua via Comunicador.

No V1 isso vira:

- consultar slots
    
- conduzir conversa de agenda
    
- criar agendamento externo
    
- atualizar estado da conversa
    
- encerrar ou continuar conforme status
    

### 5.7 Comunicador

No framework, o Comunicador recebe a diretriz do Maestro, Professor ou Agendador, os dados do cliente e as 13 mensagens, e devolve texto livre para o cliente.

No V1 isso vira:

- montar prompt final
    
- gerar resposta textual
    
- opcionalmente dividir em múltiplos blocos
    
- enviar ao frontend e/ou CRM
    
- registrar a resposta como mensagem do agente
    

## 6. Máquina de estados V1

### Estados principais

- `NEW`
    
- `ATENDIMENTO`
    
- `AGENDAMENTO`
    
- `HUMAN_HANDOFF`
    
- `SECTOR_HANDOFF`
    
- `FINANCING_FLOW`
    
- `ENDED`
    

### Eventos

- `MESSAGE_RECEIVED`
    
- `CMD_CONTINUE`
    
- `CMD_SCHEDULE_VISIT`
    
- `CMD_HANDOFF_HUMAN`
    
- `CMD_HANDOFF_SECTOR`
    
- `CMD_SEND_FINANCING`
    
- `BOOKING_CONFIRMED`
    
- `BOOKING_CANCELLED`
    
- `CONVERSATION_ENDED`
    

### Regras base

- nova conversa entra em `ATENDIMENTO`
    
- se Maestro mandar iniciar agenda, vai para `AGENDAMENTO`
    
- se houver escalada, remove IA ativa e vai para handoff
    
- se agendamento confirmar, conversa pode ir para `ENDED` ou `POST_BOOKING`
    
- se cliente cancelar, conversa encerra ou volta a atendimento, conforme regra futura
    

Isso formaliza a lógica que hoje já está implícita em `Fase_ai` e nos CMDs.

## 7. Modelo de dados V1

### contacts

- `id`
    
- `external_crm_contact_id`
    
- `name`
    
- `phone`
    
- `instagram_handle`
    
- `created_at`
    
- `updated_at`
    

### conversations

- `id`
    
- `contact_id`
    
- `channel`
    
- `state`
    
- `ai_active`
    
- `current_cycle_id`
    
- `last_message_at`
    
- `created_at`
    
- `updated_at`
    

### messages

- `id`
    
- `conversation_id`
    
- `author` (`CLIENT`, `AI`, `HUMAN`, `SYSTEM`)
    
- `channel`
    
- `content`
    
- `content_type`
    
- `external_message_id`
    
- `created_at`
    

### conversation_context

- `conversation_id`
    
- `fifo_messages_json`
    
- `message_count`
    
- `updated_at`
    

### emotional_analysis

- `id`
    
- `conversation_id`
    
- `counter`
    
- `status_json`
    
- `last_analyzed_at`
    

### evolution_list

- `id`
    
- `conversation_id`
    
- `version`
    
- `data_json`
    
- `active_chunks_json`
    
- `updated_at`
    

### processing_cycles

- `id`
    
- `conversation_id`
    
- `score_updated`
    
- `list_info_updated`
    
- `maestro_ran`
    
- `status`
    
- `created_at`
    
- `finished_at`
    

### maestro_outputs

- `id`
    
- `conversation_id`
    
- `cycle_id`
    
- `command`
    
- `payload_json`
    
- `raw_output`
    
- `created_at`
    

### appointments

- `id`
    
- `conversation_id`
    
- `status`
    
- `scheduled_for`
    
- `store`
    
- `payload_json`
    
- `created_at`
    
- `updated_at`
    

### integration_events

- `id`
    
- `provider`
    
- `direction`
    
- `event_type`
    
- `payload_json`
    
- `status`
    
- `error_message`
    
- `created_at`
    

## 8. Contratos de API V1

### Entrada pelo frontend

`POST /api/v1/chat/{conversation_id}/messages`

Body:

```json
{
  "author": "CLIENT",
  "channel": "webchat",
  "content": "Olá, tenho interesse em um carro",
  "content_type": "text"
}
```

Resposta:

```json
{
  "accepted": true,
  "cycle_id": "uuid",
  "state": "ATENDIMENTO"
}
```

### Consulta de mensagens

`GET /api/v1/chat/{conversation_id}/messages`

### Consulta de estado

`GET /api/v1/chat/{conversation_id}/state`

### Webhook de mensagem do CRM

`POST /api/v1/webhooks/crm/message-received`

### Webhook de booking

`POST /api/v1/webhooks/booking/result`

### Endpoint interno de slots

`GET /api/v1/scheduling/slots?store_id=...`

## 9. Fluxo operacional ponta a ponta

### Fluxo padrão

1. mensagem entra pelo frontend ou CRM
    
2. backend salva a mensagem
    
3. backend atualiza FIFO das últimas 13 mensagens
    
4. backend cria `processing_cycle`
    
5. worker A roda análise emocional
    
6. worker B roda análise de dados / Lista Evolutiva
    
7. ambos marcam suas flags
    
8. job de coordenação verifica prontidão
    
9. Maestro executa
    
10. se CMD for resposta textual, chama Comunicador
    
11. se CMD for agenda, chama Agendador
    
12. resposta é enviada
    
13. conversa permanece ativa ou muda de estado
    

Esse fluxo reflete a pré-condição do Maestro e a separação entre orquestração, agendamento e comunicação final.

## 10. Estrutura de pastas sugerida

```text
app/
  api/
    routes/
    schemas/
  core/
    config.py
    logging.py
    security.py
  domain/
    enums/
    entities/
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
    analista_emocional/
    analista_dados/
    maestro/
    agendador/
    comunicador/
  chunks/
  tests/
  workers/
```

## 11. Regras críticas de implementação

### A. Lock por conversa

Uma conversa não pode processar dois ciclos simultâneos.

### B. Idempotência

Webhooks e envios precisam aceitar repetição segura.

### C. Auditoria

Todo output de agente precisa ser salvo com contexto mínimo, versão de prompt e timestamp.

### D. Prompt versioning

Os prompts não devem ficar “soltos” no CRM. O ideal é versionar no repositório e salvar a versão usada em cada execução.

### E. Lista Evolutiva controlada pelo backend

A LLM não deve inventar estrutura; ela preenche campos e o backend decide chunks ativos. Isso segue a filosofia já descrita no framework.

## 12. Escopo do MVP V1

O V1 deve focar no menor recorte que já prova a arquitetura:

- 1 canal
    
- texto apenas
    
- estado da conversa
    
- FIFO de 13 mensagens
    
- Analista de Dados
    
- Maestro
    
- Comunicador
    
- transição para Agendamento
    
- integração básica com CRM
    
- logs de auditoria
    

O Analista Emocional pode entrar ainda no V1, mas não é o primeiro bloco indispensável para validar o fluxo principal.

## 13. Riscos principais

### Risco 1: portar tudo de uma vez

O framework atual é rico e modular; tentar migrar tudo em um único salto aumenta a chance de travamento.

### Risco 2: deixar o CRM como fonte principal de estado

Isso reproduz a limitação do ambiente antigo.

### Risco 3: não formalizar os CMDs do Maestro

Sem um catálogo fechado de comandos, a integração fica frágil.

### Risco 4: não congelar o contrato da Lista Evolutiva

Sem schema claro, a coleta de dados fica instável.

## 14. O próximo passo lógico

O próximo passo lógico é **transformar o framework de negócio em contratos técnicos fechados**.

Em termos práticos, isso significa definir e congelar quatro coisas antes de começar a codar pesado:

1. **catálogo de estados e transições**
    
2. **catálogo de CMDs do Maestro**
    
3. **schema da Lista Evolutiva v1**
    
4. **contratos dos endpoints do CRM que o backend vai consumir**
    

Sem isso, a implementação anda, mas o domínio continua ambíguo.

## 15. O próximo passo prático

O próximo passo prático deve ser este:

**Montar um “Documento de Contratos V1” e, em seguida, implementar um vertical slice mínimo.**

### Documento de Contratos V1

Esse documento deve ter:

- estados da conversa
    
- eventos
    
- CMDs possíveis do Maestro
    
- schema JSON de `Informações de atendimento`
    
- formato do output de cada agente
    
- payload de entrada e saída dos endpoints CRM
    
- regras de encerramento e escalada
    

### Vertical slice mínimo

Depois disso, implementar apenas este fluxo:

**Mensagem recebida → FIFO atualizada → Lista Evolutiva atualizada → Maestro executa → Comunicador responde**

Sem agendamento no primeiro slice, a menos que ele seja indispensável para a demo inicial.

Esse recorte é o mais saudável porque valida:

- persistência
    
- orquestração
    
- agentes
    
- resposta ao frontend
    
- arquitetura base
    

Sem te obrigar a resolver todos os ramos do processo já no início.

## 16. Minha recomendação objetiva

Se eu tivesse que te orientar em uma única direção, seria esta:

**não comece pelo código do sistema completo; comece pelo congelamento dos contratos do domínio e por um fluxo vertical mínimo funcionando de ponta a ponta.**

Esse é o passo mais lógico porque reduz ambiguidade.  
E é o mais prático porque coloca o projeto em execução real rapidamente.

No próximo passo, eu posso montar para você exatamente esse **Documento de Contratos V1**, já com:  
**estados, CMDs do Maestro, schema da Lista Evolutiva, payloads dos agentes e endpoints do backend/CRM.**