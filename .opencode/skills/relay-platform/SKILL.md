# Relay Platform — Skill para Agentes

## Visão Geral
O **Relay** é uma plataforma de gestão de projetos que usa um board kanban. Agentes de IA podem interagir com ela via ferramentas customizadas do opencode para criar, mover, revisar e documentar tarefas.

Disponível no app desktop (shell Electron/Tauri + sidecar) e na **web UI React** servida pela mesma API local (`http://127.0.0.1:9777`); a GUI PySide6 é legado.

## Recursos do board
- **Sprints** (por projeto): nome, meta, status (PLANEJADA/ATIVA/CONCLUIDA), datas e **capacidade** (homem-dia). O board filtra por sprint e cada tarefa tem `sprintId` (nulo = backlog). Endpoints em `/api/projects/{id}/sprints` e `/api/sprints/{id}` — ver a skill **api-agent**.
- **Arquivamento**: cards concluídos podem ser arquivados (somem do board, vão para um board à parte) e cards concluídos **há mais de 3 dias são arquivados automaticamente**. Endpoints `/api/tasks/{code}/archive` · `/unarchive` · `/api/projects/{id}/archived`.
- **Assistentes de IA** (na GUI): assistente de **reunião ao vivo** (Transcrições) e assistente de **estudo sob demanda** (Estudos), além do chat interno — todos usam o provedor de IA configurado.

## Dia de trabalho (web UI)

- **TODOs** (`/todos`): abas **TODOs · Para Hoje · Nota do dia**. Todo TODO tem `priorityNum` inteiro ≥ 1 (1 = mais alta; **empate permitido**); sem número no POST recebe `max + 1`. A tabela ordena por **Prior.** ou **Entrega** (`dueAt`, sem data no fim), crescente/decrescente. A antiga tela “Meu Dia” virou a aba **Nota do dia** (nota markdown, relatório e atividade).
- **Para Hoje**: briefing na primeira abertura do board do dia por projeto (`GET /api/today/briefing?projectId=`, `refresh=true` consulta board remoto Azure + PRs ativos e puxa pendências de ontem; falha remota só gera aviso). Itens do plano são TODOs (`tags=para-hoje`); horário opcional dispara lembrete (`notify-send` + aviso no app). `POST /api/today/plan`, `GET /api/today/items`, `GET /api/today/due`.
- **Fechamento do dia**: lembrete após 18h a cada 10 min até confirmar; reflexão guiada em 3 passos (colar doc de daily → perguntas → síntese): `GET/POST /api/day-closing`, `POST /api/day-closing/questions`, `POST /api/day-closing/review`.
- **Roadmap** (aba do Board): mapa mental/fluxograma SVG gerado do board (projeto → Módulos/Fases/Marcos/Próximos), com zoom e filtros das métricas.
- **Navegação** enxuta: Dashboard com abas Visão geral/Métricas do workspace; Reviews com abas Semanais/Reviews de PR; Ferramentas concentra Testador de API, TechLinks, Labels e Tradução.
- **Skills**: `relay-todos` cobre TODO/Para Hoje/prioridade/nota do dia; `relay-api-agent` traz o contrato REST.

## Ferramentas Disponíveis
Todas as ferramentas estão no namespace `relay_*`:

### Consulta
- `relay_listProjects` — lista projetos
- `relay_board` — consulta o board (colunas + tarefas)
- `relay_getTask` — detalhes de uma tarefa
- `relay_listTasks` — lista tarefas com filtros
- `relay_getFlow` — fluxo da tarefa em mermaid

### Escrita
- `relay_createTask` — cria tarefa
- `relay_updateTask` — edita tarefa
- `relay_moveTask` — move entre colunas
- `relay_deleteTask` — exclui tarefa
- `relay_addSubtask` — adiciona subtarefa (só título)
- `relay_addComment` — posta comentário (code review, commits)
- `relay_createDocument` — cria documento (spec, ADR, plano)

## Orquestrador

Quando não souber o que fazer no Relay, ou após várias ações no chat, use a skill/comando **`relay-use`** (`/relay-use [foco]`): classifica o momento (boot, executar, revisar, memorizar, diário…) e aciona no máximo 3 skills certas.

## Fluxo de Trabalho Esperado

### Ao receber uma solicitação do usuário:
1. **Antes de codificar**: crie uma tarefa no board (Backlog ou A fazer) com `relay_createTask`
2. **Enquanto trabalha**: mova a tarefa para "Fazendo" com `relay_moveTask`
3. **Code Review**: ao terminar, poste um comentário com `relay_addComment` contendo:
   - Resumo do que foi implementado
   - Decisões técnicas importantes
   - Mensagem de commit sugerida
4. **Finalização**: mova a tarefa para "Revisão" ou "Concluído"

### Subtarefas:
- Subtarefas têm **apenas título** (sem descrição, sem comentários)
- Toda a documentação e discussão fica na tarefa principal
- Use `relay_addSubtask` para decompor tarefas grandes

### Documentação:
- Use `relay_createDocument` para criar specs (SPEC), plans (PLAN), ADRs ou notas
- Associe documentos a tarefas ou projetos conforme o contexto

## API Key
As ferramentas usam a variável de ambiente `RELAY_API_KEY` e `RELAY_API_URL`.
