# Plano de Integracao Frontend-Backend

## 1. Objetivo

Este documento formaliza como o backend MVP do projeto deve se integrar ao frontend existente em `/Users/raulbehnke/agent-zoi/frontend`, preservando o escopo da `PRD V1`, a logica central do `FRAMEWORK - IA 27.03.2026` e a disciplina de implementacao em fases.

O objetivo da integracao e permitir que o frontend deixe de operar com mocks locais e passe a consumir o backend como fonte de verdade para:

- criacao e continuidade de conversas
- envio de mensagens do lead
- recebimento de respostas da IA
- exibicao do estado da conversa
- exibicao do resumo lateral do lead e do atendimento

## 2. Diagnostico do frontend atual

A analise do diretorio `/Users/raulbehnke/agent-zoi/frontend` mostrou o seguinte:

### 2.1 Stack atual

- `React 18`
- `TypeScript`
- `Vite`
- `React Router`
- `@tanstack/react-query` ja instalado, mas ainda nao usado
- `shadcn/ui` e `Radix`
- testes basicos com `Vitest`

### 2.2 Estrutura funcional observada

Arquivos centrais:

- `src/pages/Index.tsx`
- `src/components/ChatHeader.tsx`
- `src/components/ChatMessage.tsx`
- `src/components/ChatInput.tsx`
- `src/components/ConversationSidebar.tsx`

### 2.3 Comportamento atual

Hoje o frontend funciona como um prototipo visual com estado local:

- as mensagens iniciais sao mockadas em `Index.tsx`
- o envio de mensagem apenas atualiza estado React local
- a resposta do agente e simulada com `setTimeout`
- nao existe camada de API
- nao existe modelo de conversa remoto
- nao existe persistencia
- a sidebar esta 100% hardcoded

### 2.4 Implicacao arquitetural

O frontend atual nao precisa de uma reescrita estrutural. Ele precisa de uma camada de integracao que substitua:

- `initialMessages`
- `handleSend` local
- dados fixos da `ConversationSidebar`

por dados carregados e persistidos pelo backend.

## 3. Principio de integracao

A regra principal da integracao deve ser:

- `backend = source of truth`
- `frontend = camada de interacao e visualizacao`

Isso significa:

- o frontend nao decide estado da conversa
- o frontend nao monta a Lista Evolutiva
- o frontend nao interpreta comandos internos do Maestro para reger fluxo de negocio
- o frontend apenas envia eventos do usuario e renderiza o estado retornado pelo backend

## 4. Modelo de integracao proposto

## 4.1 Fluxo macro

Fluxo desejado para o MVP:

1. frontend abre a tela de chat
2. frontend solicita criacao ou carregamento de conversa
3. backend responde com estado inicial da conversa
4. frontend renderiza mensagens e sidebar
5. usuario envia mensagem
6. frontend chama o endpoint de envio
7. backend processa pipeline
8. backend devolve resposta da IA e estado atualizado
9. frontend atualiza chat e sidebar com os dados retornados

## 4.2 Modo de operacao inicial

Para o MVP, a integracao deve operar em modo sincrono de request-response.

Ou seja:

- o frontend envia uma mensagem
- aguarda a resposta da API
- renderiza a resposta da IA no mesmo fluxo

Racional:

- esta alinhado com a `PRD V1`
- evita websocket e polling na primeira entrega
- simplifica demonstracao e homologacao

Evolucao futura:

- polling por status
- websocket/SSE
- streaming de resposta
- processamento assincrono com fila

## 5. Contratos de API que o frontend precisa

## 5.1 Endpoint 1 - Criar ou retomar conversa

### Proposta

`POST /api/v1/chat/session`

### Request

```json
{
  "conversation_id": null,
  "contact": {
    "name": "Joao Silva",
    "phone": "+5511999999999",
    "email": "joao@email.com"
  },
  "channel": "webchat"
}
```

### Response

```json
{
  "conversation": {
    "id": "uuid",
    "state": "ATENDIMENTO",
    "ai_active": true,
    "channel": "webchat"
  },
  "messages": [
    {
      "id": "msg_1",
      "author": "AI",
      "content": "Ola. Como posso ajudar voce hoje?",
      "created_at": "2026-03-27T17:00:00Z"
    }
  ],
  "sidebar": {
    "lead": {
      "name": "Joao Silva",
      "phone": "+5511999999999",
      "email": "joao@email.com",
      "city": null,
      "state": null
    },
    "status": "em_andamento",
    "journey_stage": "Boas-vindas",
    "interest_summary": null,
    "next_steps": [],
    "stats": {
      "message_count": 1,
      "elapsed_label": "agora",
      "channel_label": "Web"
    }
  }
}
```

## 5.2 Endpoint 2 - Enviar mensagem

### Proposta

`POST /api/v1/chat/messages`

### Request

```json
{
  "conversation_id": "uuid",
  "message": {
    "author": "CLIENT",
    "content": "Procuro um SUV seminovo",
    "content_type": "text"
  }
}
```

### Response

```json
{
  "conversation": {
    "id": "uuid",
    "state": "ATENDIMENTO",
    "ai_active": true,
    "channel": "webchat"
  },
  "appended_messages": [
    {
      "id": "msg_client_10",
      "author": "CLIENT",
      "content": "Procuro um SUV seminovo",
      "created_at": "2026-03-27T17:02:00Z"
    },
    {
      "id": "msg_ai_11",
      "author": "AI",
      "content": "Perfeito. Voce deseja comprar ou trocar seu veiculo atual?",
      "created_at": "2026-03-27T17:02:04Z"
    }
  ],
  "maestro": {
    "command": "CMD_CONTINUAR_CONVERSA",
    "next_state": "ATENDIMENTO"
  },
  "sidebar": {
    "lead": {
      "name": "Joao Silva",
      "phone": "+5511999999999",
      "email": "joao@email.com",
      "city": null,
      "state": null
    },
    "status": "em_andamento",
    "journey_stage": "Identificacao de interesse",
    "interest_summary": "SUV seminovo",
    "next_steps": [
      "Confirmar se a intencao e compra ou troca",
      "Identificar preferencia de modelo"
    ],
    "stats": {
      "message_count": 3,
      "elapsed_label": "2 min",
      "channel_label": "Web"
    }
  }
}
```

## 5.3 Endpoint 3 - Consultar historico

### Proposta

`GET /api/v1/chat/{conversation_id}/messages`

### Uso

- recarregar a tela
- retomar sessao
- suportar futura navegacao entre conversas

## 5.4 Endpoint 4 - Consultar estado consolidado

### Proposta

`GET /api/v1/chat/{conversation_id}/state`

### Uso

- obter estado atual da conversa
- atualizar sidebar sem reenviar historico inteiro
- suportar futuros modos assincronos

## 6. Mapeamento frontend atual -> backend necessario

## 6.1 `Index.tsx`

Hoje:

- guarda mensagens em `useState`
- simula digitacao com `setTimeout`
- insere resposta fake

Integracao proposta:

- carregar sessao inicial ao montar a pagina
- substituir `messages` local por estado vindo da API
- transformar `handleSend` em mutation HTTP
- usar `isPending` para exibir digitacao/carregamento

## 6.2 `ChatMessage.tsx`

Hoje:

- entende apenas `sender: "agent" | "lead"`

Integracao proposta:

- manter o componente simples
- criar adaptador de dados no frontend para mapear:
  - `AI -> agent`
  - `CLIENT -> lead`

Isso evita contaminar os componentes de UI com enums de dominio do backend.

## 6.3 `ChatInput.tsx`

Hoje:

- aciona callback local

Integracao proposta:

- manter a API do componente quase igual
- o container da pagina passa a enviar mutation real
- bloquear submit enquanto a mutation estiver em andamento, se desejado

## 6.4 `ConversationSidebar.tsx`

Hoje:

- recebe apenas `leadName` e `status`
- todo o resto esta hardcoded

Integracao proposta:

A sidebar precisa ser refatorada para receber um objeto completo do backend, por exemplo:

```ts
interface SidebarViewModel {
  lead: {
    name: string | null;
    phone: string | null;
    email: string | null;
    city: string | null;
    state: string | null;
  };
  status: "em_andamento" | "qualificado" | "pendente";
  journeyStage: string;
  phases: Array<{
    label: string;
    done: boolean;
    active?: boolean;
  }>;
  interestSummary: {
    title: string;
    subtitle: string | null;
  } | null;
  nextSteps: string[];
  stats: {
    messageCount: number;
    elapsedLabel: string;
    channelLabel: string;
  };
}
```

Racional:

- a sidebar e parte do contrato funcional do produto, nao apenas decoracao
- ela precisa refletir o estado da conversa e da Lista Evolutiva

## 7. View models recomendados no frontend

Para desacoplar UI do backend, o frontend deve introduzir uma camada de mapeamento.

## 7.1 Chat message view model

```ts
interface ChatMessageViewModel {
  id: string;
  content: string;
  sender: "agent" | "lead";
  timestamp: string;
}
```

## 7.2 Conversation state view model

```ts
interface ConversationViewModel {
  id: string;
  state: "ATENDIMENTO" | "AGENDAMENTO" | "ENCERRADA";
  aiActive: boolean;
}
```

## 7.3 Sidebar view model

O backend nao precisa devolver nomes identicos aos usados na UI, desde que o frontend tenha um mapper central.

Recomendacao:

- criar `src/lib/chat-mappers.ts`
- criar `src/lib/chat-api.ts`
- criar `src/hooks/use-chat-session.ts`
- criar `src/hooks/use-send-message.ts`

## 8. Estrategia de implementacao no frontend

## Fase FE-1 - Preparacao da integracao

Objetivo:

- criar base de API client e tipos sem mudar o comportamento visual

Entregas:

- `src/lib/api.ts`
- `src/lib/chat-api.ts`
- `src/lib/chat-mappers.ts`
- tipos de request/response
- `VITE_API_BASE_URL`

## Fase FE-2 - Sessao inicial do chat

Objetivo:

- trocar o bootstrap mockado por carregamento remoto

Entregas:

- mutation para criar/retomar sessao
- pagina `Index.tsx` usando dados da API
- fallback visual para loading e erro

## Fase FE-3 - Envio real de mensagens

Objetivo:

- substituir `handleSend` com `setTimeout` por chamada real ao backend

Entregas:

- mutation de envio
- indicador de envio em andamento
- append das mensagens retornadas pela API

## Fase FE-4 - Sidebar dinamica

Objetivo:

- tornar a lateral dirigida pelo estado do backend

Entregas:

- refatoracao da `ConversationSidebar`
- mapeamento de fase, status, proximos passos e resumo de interesse

## Fase FE-5 - Robustez de UX

Objetivo:

- tratar falhas e recarregamento de pagina

Entregas:

- reidratar conversa via `conversation_id`
- persistir `conversation_id` em `sessionStorage` ou query param
- mensagens de erro amigaveis
- estado vazio e retry

## 9. Decisoes especificas de UX para o MVP

### 9.1 Identificador de conversa

Decisao proposta:

- armazenar `conversation_id` no frontend durante a sessao
- primeira opcao: `sessionStorage`
- segunda opcao futura: rota `/chat/:conversationId`

### 9.2 Typing indicator

Decisao proposta:

- no MVP, o typing indicator do agente representa `request em processamento`
- ele comeca quando o frontend dispara `POST /chat/messages`
- ele termina quando a resposta HTTP chega

### 9.3 Segmentacao de mensagens

O frontend nao deve lidar com `|||`.

Regra proposta:

- se o backend gerar uma ou varias mensagens do agente, ele devolve isso em `appended_messages`
- o frontend apenas faz render em sequencia

### 9.4 Sidebar como leitura, nao como comando

No MVP, a sidebar deve ser apenas informativa.

Nao entra agora:

- editar lead pela lateral
- avancar fase manualmente
- acionar comandos administrativos

## 10. Contratos visuais que o backend precisa respeitar

Para o frontend atual funcionar bem sem grande refatoracao visual, o backend deve garantir:

- toda mensagem ter `id`, `author`, `content`, `created_at`
- toda resposta de envio retornar as mensagens que devem ser anexadas no chat
- toda resposta relevante retornar um snapshot de sidebar
- toda conversa retornar `state` e `ai_active`

## 11. Erros e estados excepcionais

O frontend deve prever estes cenarios:

### 11.1 Falha ao abrir sessao

Renderizar:

- mensagem de erro
- CTA de tentar novamente

### 11.2 Falha ao enviar mensagem

Renderizar:

- toast ou alerta inline
- nao duplicar mensagem do lead localmente se a API falhar antes de persistir

### 11.3 Conversa encerrada

Comportamento proposto:

- input fica desabilitado
- header ou sidebar indica `ENCERRADA`
- opcionalmente oferecer `Iniciar nova conversa`

### 11.4 Agendamento

Quando `state = AGENDAMENTO`:

- a UI continua sendo o mesmo chat
- a diferenca fica na sidebar, no rotulo de fase e nos proximos passos
- nao criar tela separada no MVP

## 12. Testes recomendados de integracao

## 12.1 Frontend

- teste do mapper de mensagens backend -> UI
- teste do mapper de sidebar backend -> UI
- teste da pagina em loading inicial
- teste de envio com sucesso
- teste de envio com erro

## 12.2 Backend + frontend

Cenarios minimos para homologacao:

1. abrir pagina e criar conversa
2. enviar primeira mensagem e receber resposta da IA
3. recarregar pagina e recuperar historico
4. observar a sidebar mudando conforme o estado retorna do backend
5. receber `AGENDAMENTO` e manter a experiencia no mesmo chat
6. receber `ENCERRADA` e bloquear envio

## 13. Riscos de integracao

- acoplar a UI diretamente aos enums internos do backend
- fazer o frontend inferir estado de negocio por texto de mensagem
- devolver payloads incompletos e obrigar multiplas chamadas desnecessarias
- manter a sidebar hardcoded por mais tempo do que o necessario
- introduzir websocket cedo demais sem validar o fluxo sincrono

## 14. Recomendacao objetiva

A integracao deve comecar por um contrato sincrono simples, com dois endpoints principais:

- `POST /api/v1/chat/session`
- `POST /api/v1/chat/messages`

Esses dois endpoints ja permitem remover os mocks principais do frontend e validar a jornada completa do MVP.

Os endpoints de consulta (`GET /messages` e `GET /state`) entram em seguida para robustez, recarregamento e evolucao futura.

## 15. Ordem recomendada de execucao

1. congelar os payloads de `session` e `send message`
2. implementar backend da `Fase 1`
3. implementar backend da `Fase 2` e `Fase 7` em vertical slice minimo
4. plugar o frontend primeiro em `session`
5. plugar o frontend em `send message`
6. refatorar sidebar para payload dinamico
7. adicionar recuperacao por `conversation_id`

## 16. Conclusao

O frontend existente e uma boa base visual para o MVP. Ele ja possui a estrutura de chat, componentes reutilizaveis e uma sidebar que comunica bem o progresso do atendimento.

O trabalho principal de integracao nao esta em redesenhar a interface, mas em criar uma fronteira clara entre UI e dominio:

- backend decide
- frontend renderiza
- contratos fazem a ponte

Essa abordagem preserva o escopo do MVP, evita contaminacao com V2 e reduz risco de retrabalho.
