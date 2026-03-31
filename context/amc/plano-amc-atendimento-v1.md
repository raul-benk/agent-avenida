# Plano AMC - Atendimento IA V1

## 1. Objetivo

Adaptar o motor conversacional do Agent ZOI para o contexto real da AMC Veiculos, com foco em:

- pre-qualificacao do lead
- resposta a duvidas com base em FAQ oficial
- consulta ao estoque atualizado
- sugestao consultiva de veiculos
- agendamento de visita
- escalonamento para vendedor quando o lead estiver qualificado ou quando a conversa sair do escopo

Este plano considera o estoque JSON e o FAQ como fontes de verdade operacionais do agente.

## 2. Fontes analisadas

- Processo comercial: `/Users/raulbehnke/agent-zoi/context/amc/processo-atendimento.md`
- FAQ oficial: `/Users/raulbehnke/agent-zoi/context/amc/faq/faq-amc-veiculos.txt`
- Estoque atual: `/Users/raulbehnke/agent-zoi/context/amc/estoque/base-veiculos-amc.json`

## 3. Escopo do atendimento AMC V1

Entra no V1:

- identificar e confirmar o interesse do lead
- descobrir metodo de negociacao
- responder FAQ oficial sem inventar informacao
- consultar o estoque atualizado
- sugerir veiculos por modelo, faixa de preco ou categoria
- sugerir alternativas quando o modelo desejado nao existir
- agendar visita
- escalar para vendedor humano no momento correto

Fica fora desta fase:

- negociacao complexa fora do FAQ
- promessas comerciais nao documentadas
- integracoes externas alem do estoque JSON local
- cotacao financeira real com banco
- precificacao dinamica

## 4. Regras de negocio congeladas ate aqui

- O agente nao pode inventar dados ausentes no FAQ ou no estoque.
- O FAQ unico da AMC e a fonte de verdade para perguntas comerciais e operacionais.
- O estoque JSON atualizado sera a fonte de verdade para disponibilidade e atributos do veiculo.
- O agente deve perguntar o nome do lead de forma natural, por exemplo "Como posso te chamar?", mas nao deve insistir se o lead nao responder.
- O agente deve priorizar primeiro:
  - confirmar o veiculo de interesse
  - confirmar o metodo de negociacao
- Dados essenciais minimos para qualificacao:
  - veiculo de interesse
  - metodo de negociacao
- O agente deve escalar para vendedor:
  - depois de tentar conduzir para uma visita
  - quando o lead recusar a visita apos qualificacao
  - quando o lead insistir em algo fora do escopo do FAQ e do estoque

## 5. Fluxo proposto de atendimento

### 5.1 Abertura

Objetivo:

- cumprimentar de forma humanizada
- entender a intencao do lead
- identificar se o lead ja informou veiculo de interesse

Exemplos de entrada:

- "Quero um Onix"
- "Vocês tem SUV ate 80 mil?"
- "Estou procurando carro automatico"
- "Tenho interesse no HB20 do anuncio"

### 5.2 Confirmacao do interesse

Se o veiculo vier pre-preenchido de origem externa:

- confirmar se o interesse principal continua sendo esse veiculo
- abrir opcao para conhecer alternativas semelhantes

Se nao vier:

- identificar modelo exato, faixa de preco, marca, categoria ou necessidade de uso

### 5.3 Qualificacao comercial

Objetivo:

- descobrir como o lead pretende comprar

Metodos iniciais aceitos:

- financiamento
- consorcio
- a vista
- cartao de credito
- troca

### 5.4 Consulta de estoque

Quando houver intencao suficiente, o agente deve:

- verificar se existe veiculo compativel no JSON
- responder somente com os campos permitidos:
  - disponibilidade
  - preco
  - ano
  - km
  - versao
  - cor

Se o modelo exato nao existir:

- sugerir similares com base em marca, faixa de preco ou categoria

### 5.5 Resposta de FAQ

Perguntas do lead devem ser respondidas apenas com base no FAQ oficial.

Se a resposta nao estiver clara ou nao existir:

- o agente deve dizer que nao tem confirmacao dessa informacao
- tentar manter o fluxo
- escalar se houver insistencia

### 5.6 Fechamento do pre-atendimento

Quando ja houver:

- interesse registrado
- metodo de negociacao definido
- contexto suficiente para avancar

o agente deve:

- propor visita
- caso o lead aceite, encaminhar para agendamento
- nesta fase, o agente apenas sinaliza o vendedor apos o aceite, sem consultar calendario externo
- caso o lead recuse a visita, escalar para vendedor com resumo do atendimento
- apos o agendamento concluido, o fluxo pode seguir para atendimento humano ou confirmacao posterior, dependendo da fase de integracao

## 6. Comportamento consultivo esperado

O agente AMC nao deve atuar apenas como FAQ bot. Ele deve:

- entender intencao vaga do lead
- transformar necessidade em sugestao de estoque
- apresentar opcoes quando o cliente nao souber o modelo
- oferecer alternativas quando o modelo desejado estiver indisponivel

Consultas que devem ser suportadas:

- por modelo: "Tem Onix?"
- por faixa de preco: "Quero algo ate 60 mil"
- por categoria: "Tem SUV?"
- por caracteristica: "Quero automatico"
- por semelhanca: "Nao tem HB20? O que voces tem parecido?"

Regras de sugestao:

- se o lead citar um modelo especifico, apresentar esse modelo primeiro, se existir
- se nao existir, sugerir alternativas proximas a partir da categoria inferida desse modelo e, quando necessario, refinar por faixa de preco
- se o lead pedir uma categoria, listar opcoes disponiveis dentro dessa categoria
- se o lead pedir uma faixa de preco, listar opcoes compativeis com essa faixa
- limitar a exibicao a no maximo 4 veiculos por resposta
- a apresentacao deve ser visualmente atraente no frontend
- a resposta deve sempre ter tom consultivo, ajudando o lead a decidir
- apos apresentar opcoes, o agente deve concluir com pergunta que conduza a proxima etapa do atendimento

## 7. Fontes de conhecimento no projeto

### 7.1 Fontes brutas

Devem permanecer em:

- `/Users/raulbehnke/agent-zoi/context/amc/processo-atendimento.md`
- `/Users/raulbehnke/agent-zoi/context/amc/faq/faq-amc-veiculos.txt`
- `/Users/raulbehnke/agent-zoi/context/amc/estoque/base-veiculos-amc.json`

### 7.2 Fontes estruturadas para o agente

Recomendacao de artefatos derivados:

- FAQ normalizada:
  - `/Users/raulbehnke/agent-zoi/backend/chunks/amc/faq/faq-amc-normalized.json`
- Estoque normalizado:
  - `/Users/raulbehnke/agent-zoi/backend/chunks/amc/stock/estoque-amc-normalized.json`
- Metadados de atendimento AMC:
  - `/Users/raulbehnke/agent-zoi/backend/chunks/amc/config/amc-rules.json`

## 8. Normalizacao recomendada do estoque

O estoque atual tem valor operacional, mas precisa de normalizacao para consulta confiavel.

Campos desejados por veiculo:

- `id`
- `marca`
- `modelo_base`
- `versao`
- `ano`
- `km`
- `preco_avista_brl`
- `cor`
- `categoria`
- `combustivel`
- `disponivel`
- `tags`

Observacoes sobre a base atual:

- o campo `modelo` mistura modelo, versao e cor
- o campo `ano_fabricacao_modelo` vem unido
- o campo `p` esta ambiguo e nao deve ser usado sem definicao
- nao existe campo explicito de disponibilidade
- nao existe campo explicito de categoria

Conclusao:

- o agente nao deve consultar a base crua diretamente no prompt
- primeiro deve existir um passo de normalizacao

## 9. FAQ e estoque no processo de decisao

### 9.1 Analista de Dados

Responsabilidades AMC:

- extrair interesse do lead
- detectar se a busca e por modelo, faixa de preco, categoria ou comparacao
- capturar metodo de negociacao
- registrar aceite ou nao de visita
- registrar insistencia em duvida fora de escopo

### 9.2 Maestro

Novas responsabilidades AMC:

- decidir se deve continuar qualificando
- decidir se deve consultar estoque
- decidir se deve responder FAQ
- decidir se deve sugerir similares
- decidir se deve iniciar agendamento
- decidir se deve escalar

Comandos recomendados para AMC:

- `CMD_CONTINUAR_CONVERSA`
- `CMD_CONSULTAR_ESTOQUE`
- `CMD_SUGERIR_ALTERNATIVAS`
- `CMD_INICIAR_AGENDAMENTO`
- `CMD_ESCALAR_VENDEDOR`
- `CMD_ENCERRAR_CONVERSA`

Observacao:

- o catalogo do Maestro pode ser ampliado para refletir melhor o processo AMC

### 9.3 Comunicador

Responsabilidades AMC:

- responder em tom humano e consultivo
- nunca afirmar dado nao suportado
- citar apenas atributos permitidos do estoque
- manter foco em avancar a conversa

## 10. Dados recomendados para a Lista Evolutiva AMC

Campos novos ou adaptados:

- `lead_name`
- `interest_type`
- `vehicle_query_raw`
- `vehicle_interest_confirmed`
- `desired_brand`
- `desired_model`
- `desired_category`
- `desired_price_min`
- `desired_price_max`
- `desired_features`
- `negotiation_method`
- `has_trade_in`
- `trade_in_pre_interest`
- `visit_interest`
- `suggested_vehicle_ids`
- `selected_vehicle_id`
- `faq_topics_asked`
- `unknown_topic_attempts`
- `ready_for_handoff`

## 11. Contrato funcional minimo para o agente AMC

Entradas relevantes:

- mensagem do lead
- contexto recente da conversa
- Lista Evolutiva atual
- FAQ normalizada
- estoque normalizado

Saidas esperadas:

- resposta textual ao lead
- decisao do Maestro
- eventuais veiculos sugeridos
- sinalizacao de escalonamento

## 12. Riscos e ambiguidades ainda abertas

### 12.1 Nome do lead

Decisao congelada:

- o agente deve pedir o nome, mas nome nao bloqueia o fluxo
- se o lead nao responder, o agente segue sem insistencia

### 12.2 Momento exato do escalonamento

Decisao congelada:

- qualificar -> tentar visita
- se aceitar, entrar em agendamento
- nesta fase, o aceite gera sinalizacao para o vendedor
- se recusar, escalar para vendedor

### 12.3 Categorias de veiculos

O agente deve sugerir por categoria, mas a base atual nao define isso.

Recomendacao:

- inferir categoria automaticamente com um mapa inicial por palavra-chave:
  - hatch
  - sedan
  - SUV
  - pickup
  - utilitario

### 12.4 Similaridade entre modelos

Decisao congelada:

- priorizar o que o lead esta buscando
- se houver modelo especifico e ele nao existir, inferir a categoria desse modelo e sugerir opcoes compativeis
- usar faixa de preco quando o cliente informar limite ou quando ajudar a refinar a sugestao
- manter postura consultiva, e nao apenas listar itens

### 12.5 Cartao de credito

O FAQ diz que parcela em ate 18x, mas nao detalha restricoes.

Recomendacao:

- permitir o agente mencionar somente o que esta expresso no FAQ
- qualquer aprofundamento deve escalar

## 13. Fase tecnica recomendada para AMC

### Fase AMC-0

- congelar processo e regras
- aprovar campos da Lista Evolutiva AMC
- aprovar politica de escalonamento

### Fase AMC-1

- normalizar FAQ e estoque em artefatos estruturados
- implementar servico de consulta ao estoque

### Fase AMC-2

- adaptar Analista de Dados para intencao comercial AMC
- adaptar Lista Evolutiva para AMC

### Fase AMC-3

- adaptar Maestro para FAQ, estoque, similares e escalonamento AMC

### Fase AMC-4

- adaptar Comunicador para tom consultivo humanizado

### Fase AMC-5

- validar ponta a ponta com casos reais da AMC

## 14. Proximas decisoes que precisam de confirmacao

1. Definir o payload visual ideal para cards de veiculo no frontend AMC.
2. Definir se o agente deve sempre sugerir visita apos apresentar estoque ou apenas quando perceber intencao madura.
3. Definir a prioridade de filtros quando o lead trouxer pedido ambiguo com varios criterios ao mesmo tempo.

## 15. Escopo tecnico proposto para AMC-1

Objetivo:

- preparar as bases de conhecimento e os contratos para o agente AMC operar com FAQ e estoque reais

Entregaveis:

- normalizador do FAQ AMC para JSON estruturado
- normalizador do estoque AMC para JSON estruturado
- inferencia automatica de categoria
- parser inicial de consulta comercial:
  - modelo
  - categoria
  - faixa de preco
  - metodo de negociacao
- contrato de resposta com vitrine de ate 4 veiculos
- definicao dos novos comandos do Maestro para AMC

Arquivos/modulos impactados:

- `/Users/raulbehnke/agent-zoi/backend/chunks/amc/faq/`
- `/Users/raulbehnke/agent-zoi/backend/chunks/amc/stock/`
- `/Users/raulbehnke/agent-zoi/backend/app/services/`
- `/Users/raulbehnke/agent-zoi/backend/app/api/schemas/`
- `/Users/raulbehnke/agent-zoi/frontend/src/components/`
- `/Users/raulbehnke/agent-zoi/frontend/src/lib/`

Critérios de aceite:

- o agente consulta FAQ estruturado sem inventar resposta
- o agente consulta estoque estruturado e retorna ate 4 opcoes
- o agente consegue responder por modelo, categoria e faixa de preco
- o agente conclui a mensagem com CTA conversacional
- o agente sinaliza corretamente quando deve continuar, sugerir opcoes, iniciar visita ou escalar
