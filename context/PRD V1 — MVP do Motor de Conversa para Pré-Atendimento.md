Como o framework atual já depende de alguns pilares muito claros — `Fase_ai`, fila com 13 mensagens, flags de sincronização, `Informações de atendimento` como JSON evolutivo, e a sequência `Atualização de Contexto → Analista(s) → Maestro → Comunicador/Agendador` — o MVP deve preservar essa espinha dorsal, mas com a **stack mínima possível**.

Minha recomendação para o MVP é:

* **FastAPI**
* **PostgreSQL**
* **SQLAlchemy**
* **Alembic**
* **uma única chave OpenAI** para todos os agentes
* processamento inicialmente **quase síncrono**, com possibilidade de evoluir depois
* sem Redis e sem fila externa na primeira entrega, a menos que vocês já saibam que o volume inicial exige isso

Isso é suficiente para provar o produto sem inflar a arquitetura cedo demais.

---

# PRD V1 — MVP do Motor de Conversa para Pré-Atendimento

## 1. Visão do produto

Construir um backend Python que replique o framework atual de atendimento usado no CRM, permitindo que um frontend converse com um agente virtual de pré-atendimento para revenda de veículos usados e seminovos.

O sistema deve:

* receber mensagens do frontend
* manter o estado da conversa
* atualizar a fila das 13 mensagens recentes
* alimentar a Lista Evolutiva
* decidir o próximo passo com o Maestro
* responder ao lead
* preparar o caminho para agendamento

O framework atual define explicitamente os campos e etapas necessários para isso, incluindo `Fase_ai`, `Score Atualizado`, `Lista info atualizada`, `count_emotional_score`, `Informações de atendimento`, `Status emocional`, `Output Maestro` e as 13 mensagens recentes. 

---

## 2. Objetivo do MVP

O MVP não deve tentar migrar tudo do framework original de uma vez.

O objetivo do MVP é validar, de ponta a ponta:

1. **entrada de mensagem**
2. **persistência da conversa**
3. **atualização do contexto**
4. **coleta de dados para Lista Evolutiva**
5. **orquestração via Maestro**
6. **geração de resposta via Comunicador**
7. **devolução da resposta ao frontend**

Ou seja, o MVP deve comprovar que o backend consegue substituir o “miolo” do workflow atual. Isso está alinhado com a checklist de quickstart do framework, que enfatiza criar campos, prompts, chunks e testar o pipeline inteiro até o Comunicador enviar a resposta. 

---

## 3. O que fica fora do MVP inicial

Para manter escopo controlado, eu deixaria fora da primeira versão:

* integração real com CRM
* PIT / multi-location
* agendamento real por API externa
* áudio
* Instagram/WhatsApp reais
* follow-up automático
* painel administrativo completo
* múltiplos tenants
* fila distribuída
* analista emocional obrigatório

O `count_emotional_score` e o `Status emocional` existem no framework e devem ser previstos no modelo, mas o módulo emocional pode entrar como fase posterior. 

---

# 4. Stack mínima recomendada

## Backend

* **Python 3.11+**
* **FastAPI**
* **Uvicorn**
* **PostgreSQL**
* **SQLAlchemy 2**
* **Alembic**
* **Pydantic**
* **OpenAI SDK**

## Infra mínima

* VPS Linux
* Docker Compose
* Nginx
* `.env` com `OPENAI_API_KEY`, banco e configs do app

## Observabilidade mínima

* logging JSON ou logging padrão estruturado
* tabela de auditoria de execuções dos agentes

## Por que essa stack?

Porque ela entrega:

* API rápida
* persistência robusta
* migrations
* facilidade de evolução
* baixo custo cognitivo

Para MVP, eu **não colocaria Redis/Celery ainda**. Primeiro validem o fluxo. Depois, se necessário, externalizam processamento.

---

# 5. Modelo de agentes com uma única chave OpenAI

Vocês podem usar **uma única chave OpenAI** e ainda assim manter o conceito de “múltiplos agentes”.

Na prática, cada agente será apenas:

* um prompt de sistema diferente
* um schema de saída diferente
* uma função Python diferente

### Agentes do MVP

* **Analista de Dados**
* **Maestro**
* **Comunicador**

### Agentes previstos, mas não obrigatórios no MVP

* Analista Emocional
* Agendador
* Professor

O framework atual já separa essas responsabilidades e recomenda manter prompts distintos por agente.

---

# 6. Fases do produto

## Fase 0 — Descoberta e congelamento de contratos

### Objetivo

Fechar o domínio antes de construir.

### Entregáveis

* catálogo de estados
* catálogo de CMDs do Maestro
* schema v1 da Lista Evolutiva
* contrato de entrada e saída do frontend
* contrato de saída de cada agente
* definição dos campos mínimos do contato/conversa

### Saída prática

Um documento de contratos que congele:

* `Fase_ai`
* eventos de transição
* estrutura do `Output Maestro`
* JSON de `Informações de atendimento`

### Critério de aceite

O time consegue responder:

* quais estados existem?
* quais campos são obrigatórios?
* quais comandos o Maestro pode devolver?
* como o frontend sabe o que renderizar?

---

## Fase 1 — Fundação técnica

### Objetivo

Criar a base executável do projeto.

### Escopo

* repositório backend
* FastAPI no ar
* conexão com Postgres
* migrations
* estrutura de pastas
* healthcheck
* config por ambiente
* autenticação simples interna, se necessário

### Entregáveis

* `GET /health`
* estrutura de projeto pronta
* models iniciais
* docker-compose local
* ambiente de staging na VPS

### Critério de aceite

A aplicação sobe, conecta no banco e roda migration sem intervenção manual.

---

## Fase 2 — Núcleo de conversa

### Objetivo

Persistir conversas e mensagens.

### Escopo

* entidade `Contact`
* entidade `Conversation`
* entidade `Message`
* endpoint para receber mensagem
* endpoint para listar mensagens
* endpoint para consultar estado da conversa

### Regras

* toda conversa tem um estado
* toda mensagem pertence a uma conversa
* toda conversa guarda um snapshot da janela recente

### Critério de aceite

O frontend envia mensagem e consegue recuperar o histórico salvo.

---

## Fase 3 — Atualização de contexto

### Objetivo

Replicar a lógica da fila de 13 mensagens.

O framework atual deixa isso explícito com `Mensagem recente` até `Mensagem recente 12`. 

### Escopo

* função que recalcula a janela das 13 últimas mensagens
* snapshot serializado da conversa
* distinção entre autor e timestamp
* atualização automática a cada mensagem nova

### Entregáveis

* serviço `ContextUpdateService`
* persistência da FIFO
* testes unitários dessa regra

### Critério de aceite

Após cada nova mensagem, a conversa mantém as 13 últimas em ordem correta.

---

## Fase 4 — Lista Evolutiva v1

### Objetivo

Implementar o coração do framework: o JSON evolutivo de atendimento.

O framework define `Informações de atendimento` como um JSON evolutivo alimentado pela Lista Evolutiva e orientado pelas bifurcações do processo. 

### Escopo

* schema inicial da Lista Evolutiva
* chunks estáticos em arquivo
* serviço que decide quais chunks estão ativos
* Analista de Dados preenchendo dados sobre o lead

### Entregáveis

* `evolution_list` no banco
* `chunks/` no projeto
* `DataCollectorService`
* versão v1 do schema

### Critério de aceite

A conversa evolui e o JSON do lead é preenchido sem quebrar estrutura.

---

## Fase 5 — Maestro v1

### Objetivo

Tomar a decisão sobre o próximo passo da conversa.

O framework atual define `Output Maestro` como o campo que recebe CMD ou diretriz do Maestro/Professor/Agendador. 

### Escopo

* prompt do Maestro
* schema de saída fixo
* conjunto pequeno de comandos permitidos
* persistência da decisão

### CMDs iniciais sugeridos

* `CONTINUE_CONVERSATION`
* `ASK_FOR_MISSING_INFO`
* `START_SCHEDULING`
* `HANDOFF_HUMAN`
* `END_CONVERSATION`

### Entregáveis

* `maestro_outputs`
* `MaestroService`
* enum de comandos
* parser robusto do output

### Critério de aceite

Para uma conversa válida, o Maestro sempre devolve um comando previsível e parseável.

---

## Fase 6 — Comunicador v1

### Objetivo

Transformar a decisão em uma resposta natural ao lead.

### Escopo

* prompt do Comunicador
* entrada: FIFO + Lista Evolutiva + decisão do Maestro
* saída: mensagem final
* persistência da resposta gerada

### Entregáveis

* `CommunicatorService`
* tabela/log de respostas
* endpoint que devolve a resposta ao frontend

### Critério de aceite

Uma mensagem do lead gera uma resposta da IA coerente e persistida.

---

## Fase 7 — Orquestração ponta a ponta

### Objetivo

Amarrar o fluxo inteiro.

### Escopo

Ao receber mensagem:

1. salvar mensagem
2. atualizar contexto
3. atualizar Lista Evolutiva
4. executar Maestro
5. executar Comunicador
6. salvar resposta
7. retornar ao frontend

### Entregáveis

* `ConversationPipelineService`
* fluxo completo de processamento
* teste integrado do pipeline

### Critério de aceite

O sistema responde ponta a ponta em uma única execução.

---

## Fase 8 — Agendamento simulado

### Objetivo

Preparar o módulo de agendamento sem depender ainda da integração real.

O framework tem uma fase de `Agendamento` e workflows próprios para isso.

### Escopo

* estado `AGENDAMENTO`
* slots mockados
* resposta de confirmação simulada
* transição de estado

### Entregáveis

* `SchedulingService` mock
* endpoint de slots mock
* fluxo básico de confirmação

### Critério de aceite

O sistema consegue entrar em fase de agendamento e concluir um agendamento fictício.

---

## Fase 9 — Hardening do MVP

### Objetivo

Preparar para uso controlado.

### Escopo

* logs melhores
* auditoria dos prompts
* controle de erro
* retries simples
* métricas básicas
* proteção de timeout nas chamadas OpenAI

### Critério de aceite

O pipeline não falha silenciosamente e os erros ficam rastreáveis.

---

# 7. Backlog funcional do MVP

## Épico 1 — Base

* como time técnico, queremos subir a API e banco para iniciar desenvolvimento
* como time técnico, queremos migrations para evoluir schema com segurança

## Épico 2 — Conversa

* como frontend, quero criar e continuar uma conversa
* como sistema, quero guardar o histórico de mensagens
* como sistema, quero manter a janela das 13 últimas mensagens

## Épico 3 — Inteligência

* como sistema, quero atualizar o JSON evolutivo do lead
* como sistema, quero decidir o próximo passo com o Maestro
* como sistema, quero gerar resposta com o Comunicador

## Épico 4 — Estado

* como sistema, quero refletir `Fase_ai` internamente
* como sistema, quero saber se a conversa está em atendimento ou agendamento

## Épico 5 — Simulação

* como produto, quero simular agendamento sem CRM
* como produto, quero demonstrar o fluxo completo para homologação

---

# 8. Requisitos funcionais do MVP

## RF-01

O sistema deve receber uma mensagem do lead por endpoint HTTP.

## RF-02

O sistema deve persistir a mensagem e associá-la à conversa correta.

## RF-03

O sistema deve recalcular e armazenar a janela das 13 últimas mensagens da conversa. Isso replica a estrutura `Mensagem recente` a `Mensagem recente 12` do framework atual. 

## RF-04

O sistema deve manter um estado de conversa equivalente a `Fase_ai`, com pelo menos:

* `ATENDIMENTO`
* `AGENDAMENTO`
* `ENCERRADA`

## RF-05

O sistema deve manter uma estrutura `Informações de atendimento` em JSON, preenchida progressivamente conforme a conversa evolui. 

## RF-06

O sistema deve executar o Maestro para decidir o próximo passo.

## RF-07

O sistema deve executar o Comunicador para gerar a resposta textual.

## RF-08

O sistema deve devolver a resposta ao frontend.

## RF-09

O sistema deve armazenar auditoria mínima das execuções de agentes.

---

# 9. Requisitos não funcionais do MVP

## RNF-01

Tempo médio de resposta do pipeline: alvo de 3 a 8 segundos no ambiente inicial.

## RNF-02

Logs suficientes para reconstruir qualquer decisão do sistema.

## RNF-03

Prompts versionados em arquivo no projeto, não embutidos no frontend.

## RNF-04

Uso de uma única `OPENAI_API_KEY` configurada por ambiente.

## RNF-05

Estrutura pronta para evoluir depois para processamento assíncrono.

---

# 10. Estrutura mínima de pastas

```text
app/
  api/
    routes/
    schemas/
  core/
    config.py
    db.py
    logging.py
  models/
  repositories/
  services/
    context_update.py
    data_collector.py
    maestro.py
    communicator.py
    conversation_pipeline.py
  prompts/
    analista_dados.md
    maestro.md
    comunicador.md
  chunks/
  tests/
```

---

# 11. Modelo de dados mínimo

## contacts

* `id`
* `name`
* `phone`
* `email`
* `created_at`

## conversations

* `id`
* `contact_id`
* `state`
* `channel`
* `ai_active`
* `last_message_at`

## messages

* `id`
* `conversation_id`
* `author`
* `content`
* `created_at`

## conversation_context

* `conversation_id`
* `fifo_messages_json`
* `message_count`
* `updated_at`

## evolution_list

* `conversation_id`
* `version`
* `data_json`
* `updated_at`

## maestro_outputs

* `conversation_id`
* `command`
* `payload_json`
* `raw_output`
* `created_at`

## agent_runs

* `conversation_id`
* `agent_name`
* `prompt_version`
* `input_snapshot`
* `output_snapshot`
* `status`
* `latency_ms`
* `created_at`

---

# 12. Roadmap em sprints

## Sprint 1

* setup do projeto
* banco
* migrations
* models básicos
* healthcheck

## Sprint 2

* CRUD mínimo de conversa
* endpoint de mensagem
* persistência de mensagens
* listagem de histórico

## Sprint 3

* FIFO de 13 mensagens
* snapshot de contexto
* testes unitários

## Sprint 4

* Lista Evolutiva v1
* chunks iniciais
* Analista de Dados

## Sprint 5

* Maestro v1
* enum de comandos
* parser de saída

## Sprint 6

* Comunicador v1
* pipeline ponta a ponta
* demo integrada com frontend

## Sprint 7

* estado de agendamento mock
* hardening
* homologação interna

---

# 13. O próximo passo lógico

O próximo passo lógico é **congelar a PRD operacional do MVP** antes de escrever o backend inteiro.

Isso significa decidir agora:

* quais estados entram no MVP
* quais CMDs do Maestro existem no MVP
* qual é o schema inicial da Lista Evolutiva
* qual fluxo de conversa vocês querem demonstrar primeiro

---

# 14. O próximo passo prático

O próximo passo prático é montar estes 3 artefatos imediatamente:

## 1. PRD Fechada do MVP

Com:

* escopo
* fora de escopo
* critérios de aceite por fase

## 2. Documento de Contratos V1

Com:

* estados
* comandos
* schema JSON da Lista Evolutiva
* payloads de entrada e saída

## 3. Backlog técnico inicial

Com:

* tasks por sprint
* dependências
* ordem de implementação

---
