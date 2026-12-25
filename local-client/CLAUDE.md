# Relay Local — CLAUDE.md

## Visão geral

Cliente desktop local do Relay. Organiza tarefas e facilita o ciclo de desenvolvimento com GUI (PySide6/Qt) e API REST embutida (FastAPI) para agentes de IA.

> Direção (ADR-0001): a UI oficial migra para o React `webui` no shell Electron; a GUI PySide6 (`gui/`) é o caminho legado (congela após a paridade por view).

## Stack

- **Python 3.10+**
- **PySide6** (Qt 6) — interface gráfica desktop
- **FastAPI + uvicorn** — API REST embutida (thread daemon, porta 9777)
- **SQLAlchemy 2.0 + SQLite** — banco de dados local por workspace
- **Pydantic** — validação de request bodies
- **LangGraph + langchain-openai** — Assistente interno (agente ReAct)
- **faster-whisper + sounddevice/parec** — Transcrições (STT local)

## Estrutura

```
local-client/
  relay/
    __main__.py              # Entry point (init_db -> start_api -> QApplication)
    config.py                # Config JSON (~/.relay/config.json)
    db/models.py             # SQLAlchemy models + get_session/switch_db
    api/
      app.py                 # FastAPI com todos os endpoints
      server.py              # start_api() — roda uvicorn em thread daemon
    ai/                      # Assistente interno (LangGraph + provedores OpenAI-compat)
      providers.py           # Provedores configuráveis (LM Studio, Ollama, OpenAI...)
      tools.py               # Ferramentas internas do agente (board, revisão, TODOs)
      agent.py               # Agente ReAct (LangGraph)
    transcricoes/            # Gravação + transcrição (Whisper) + resumo IA
      audio.py               # Captura Linux via parec/PipeWire
      transcriber.py         # faster-whisper em QThread
      summarizer.py / assistants.py / markdown_gen.py / hotkeys.py
    gui/
      theme.py               # ThemeColors dataclass + LIGHT/DARK + build_stylesheet
      main_window.py         # MainWindow com sidebar + QStackedWidget
      workspace_selector.py  # Seletor de workspace (Obsidian-style)
      widgets/
        pomodoro.py          # Timer Pomodoro (no Dashboard)
        transcricoes_quick.py # Acesso rápido à gravação (sidebar)
      views/
        dashboard_view.py    # Hub em abas: Visão geral, Métricas, TODOs, Labels
        board_view.py        # Kanban board + TaskCard + ColumnWidget + FilterBar
        task_detail_dialog.py # Dialog completo de tarefa (info, checklist, deps, comments)
        chat_view.py         # Assistente (agente de IA interno)
        transcricoes_view.py # Transcrições (gravar/transcrever/resumir)
        projects_view.py     # Lista/criação de projetos
        labels_view.py       # CRUD de labels (aba do Dashboard)
        metrics_view.py      # Métricas (aba do Dashboard)
        todos_view.py        # TODOs simples (aba do Dashboard)
        study_view.py        # Planos de estudo + tópicos + sessões
        daily_view.py        # Diário de trabalho + Obsidian sync
        skills_view.py       # Skills para agentes de IA
        guide_view.py        # Instruções de uso
    skills/
      catalog.py             # Catálogo de 12 skills com prefixo relay-
```

## Executar

```bash
cd local-client
source .venv/bin/activate
python -m relay          # porta padrão 9777
python -m relay -p 8888  # porta customizada
```

## Arquitetura GUI

A GUI usa **property-based CSS selectors** para estilização consistente com troca de tema:
- `setProperty("class", "card")` + `QFrame[class="card"]` no stylesheet global
- Classes disponíveis: `card`, `cardTitle`, `hint`, `sectionLabel`, `secondary`, `mono`, `preview`, `quickMove`
- Tema é aplicado via `build_stylesheet(ThemeColors)` no `MainWindow._apply_theme()`
- Trocar tema chama `set_theme()` + `_apply_theme()` — todos os widgets atualizam automaticamente

Navegação por sidebar com 10 itens (Dashboard, Meu Dia, Estudos, Board, Assistente, Transcrições, Projetos, Skills, Instruções, Configurações). Atalhos `Alt+1` a `Alt+9` + `Alt+0`. **Métricas, TODOs e Labels** deixaram de ser itens de menu e viraram abas dentro do Dashboard. Atalho global `Ctrl+Shift+R` inicia/para a gravação das Transcrições.

### Workspaces
- Cada workspace tem banco SQLite isolado em `~/.relay/workspaces/{id}/maestro.db`
- `switch_db(path)` troca a engine global do SQLAlchemy
- Config persistida em `~/.relay/config.json`

### Dashboard
Hub em abas (`QTabWidget`):
- **Visão geral**: Pomodoro, cards de resumo (ativas, concluídas 7d, vencidas, em progresso), vencidas clicáveis, atividade recente, projetos com progress bar
- **Métricas**, **TODOs**, **Labels** (cada aba recarrega ao ser ativada)
- Sinais: `task_clicked(int)`, `project_clicked(int)`

### Assistente (chat_view)
- Agente de IA interno (LangGraph ReAct) que lê o board, sugere prioridades, solicita revisões, cria TODOs e comenta tarefas
- Usa o provedor ativo em Configurações → Provedores de IA (OpenAI-compat: LM Studio, Ollama, OpenAI, OpenRouter, Groq, etc.)
- Execução em QThread; ferramentas em `ai/tools.py`

### Transcrições (transcricoes_view)
- Grava reuniões/estudos (mic + áudio do sistema via parec/PipeWire), transcreve com faster-whisper (offline) e resume com IA (reusa o provedor do Assistente)
- Histórico no banco do workspace; botão "Salvar no Meu Dia"; modelo do Whisper configurável
- **Importante**: o `TranscriberWorker` força `C.UTF-8` antes de transcrever (o QApplication reseta o LC_CTYPE e o PyAV quebra com locale acentuado)

### Board
- TaskCard com drag-and-drop + botão "Mover →" (quick move para próxima coluna)
- FilterBar com busca, tipo, prioridade e filtro por responsável
- ColumnWidget com WIP limit, contagem, quick-add input
- Code review obrigatório para coluna "Revisão"
- Auto-refresh a cada 5s (hash-based)

### Diário
- Notas markdown com template e preview
- Geração de relatório automático
- Sincronização com Obsidian Vault (manual + auto-sync a cada 5 min)
- Backup do banco de dados

## API

Base URL: `http://127.0.0.1:9777/api`

Sem autenticação. Tarefas identificadas por código (`KEY-NUM`, ex: `DEMO-1`) ou ID numérico.

### Projetos e Tarefas
- `GET /api/health`
- `POST/GET /api/projects` — CRUD de projetos
- `GET /api/projects/{id}/board` — board com colunas e tarefas
- `GET /api/projects/metrics` — métricas agregadas
- `POST/GET /api/tasks` — CRUD de tarefas
- `GET/PATCH/DELETE /api/tasks/{code}` — por código
- `POST /api/tasks/{code}/move` — mover entre colunas; `note` (motivação) é obrigatório e vira comentário `MOVE` no card. Não há movimento em massa: cada card exige seu próprio motivo.
- `POST /api/tasks/{code}/checklist` — checklist
- `POST /api/tasks/{code}/dependencies` — dependências
- `GET /api/tasks/{code}/context` — contexto agregado
- `GET /api/tasks/{code}/flow` — fluxo da tarefa

### Diário
- `GET/POST /api/daily/{date}` — notas do dia
- `PATCH /api/daily/{date}/report` — append ao relatório (não sobrescreve)

### Modelo do dia (vault canônico — ADR-0003)
- Fonte canônica: doc do vault `DD-MM-YYYY - Daily - <tema>.md`; DB (`daily_notes`,
  `project_daily`) é cache/import; derivados (`daily_advance`, briefing, followup,
  bullet list, team report) declaram `engine` (`llm|heuristic|empty`) e regenerar é seguro.
- Nomes na UI: **Doc do dia** (o documento) · **Resumo do dia** (o derivado gerado) ·
  **Acompanhamento** (geral do dia / semanal da equipe).
- Tempo: banco em UTC; dia local via `relay/timeutil` (`day_bounds`/`limites_utc` p/ filtrar,
  `data_local` p/ exibir, `hoje_local()` p/ "hoje"). Exceção: `ai_usage.at` é hora local
  (análise por horário de trabalho).

### Estudos
- `POST/GET /api/study/plans` — planos de estudo
- `GET/PATCH/DELETE /api/study/plans/{id}` — CRUD plano
- `GET/POST /api/study/plans/{id}/topics` — tópicos
- `PATCH/DELETE /api/study/topics/{id}` — CRUD tópico
- `PATCH /api/study/plans/{id}/topics/reorder` — reordenar
- `POST /api/study/sessions` — sessões de estudo
- `GET /api/study/sessions?date=YYYY-MM-DD` — sessões por data
- `GET /api/study/stats` — estatísticas gerais

### Tarefas (histórico)
- `GET /api/tasks/{code}/history` — timeline estruturada (transições, comentários, code reviews, checklist)
- `GET /api/projects/{id}/changelog?days=7` — changelog agregado do projeto

### TODOs
- `GET/POST /api/todos` — listar/criar TODOs simples (filtro `?done=`, `?q=` inclui `code`/`details`). Todo TODO tem `code` público único no formato `RTD-1234XY` (gerado automático, exibido na UI), `details` (texto livre, editável pela UI/API) e `priorityNum` inteiro >= 1 (1 = mais alta; o mesmo número pode repetir; sem informar no POST recebe `max + 1`); a lista ordena por `priorityNum`, depois `sortOrder`/`id`. `priority` (LOW/MEDIUM/HIGH) fica só como compatibilidade.
- `GET/PATCH/DELETE /api/todos/{ref}` — ver/atualizar/remover por `code` (`RTD-XXXXXX`) ou id numérico; `POST /api/todos/{ref}/snooze` também aceita `code`. `/api/today/items/{ref}` opera no mesmo TODO.

### IA por workspace (assinatura/API key independentes)

- Cada workspace tem `<workspace>/ai.json` com `providers` + `active` (chaves não vazam entre trabalho e pessoal).
- Na primeira leitura, o arquivo herda a config global antiga e recebe os provedores padrão.
- Provedor `claude-code` (`kind: claude-cli`): usa a assinatura Claude Code via `claude -p` (sem API key). Requer o CLI instalado e logado (`npm install -g @anthropic-ai/claude-code`).
- Trocar de workspace invalida o cache de modelo/CLI.

### Rotina de início do dia

- `relay/daily_briefing.py`: resumo de ontem por projeto (fatos do banco + IA ou heurística), em `project_daily_briefings`.
- `relay/daily_startup.py`: na primeira abertura do dia (ou troca de workspace), gera o resumo de ontem e o acompanhamento geral de cada projeto, em background; estado em `<workspace>/daily_startup.json`.
- API: `GET /api/daily-briefings?date=`, `GET /api/daily-startup/status`, `POST /api/daily-startup/run` (`{"force": true}`).
- Dashboard mostra "Relatórios do dia" com botão "Gerar agora".

### Shell e navegação (UI React — Hoje + 5 áreas)

- `shell/AppShell.jsx` + `shell/Sidebar.jsx` + `shell/Topbar.jsx` + `shell/CommandPalette.jsx` + `shell/NotificationCenter.jsx`: novo padrão de interface com rail curto de 5 áreas (**Hoje** `/hoje`, **Trabalho** `/board`, **Código** `/reviews`, **Gestão** `/gestao`, **Conhecimento** `/conhecimento`), topbar com contexto persistente (Workspace/Projeto/Sprint via `shell/context.js`, eventos `relay:project-changed`/`relay:sprint-changed`), busca/ações (`Ctrl K`, `/`, `N`, `R`, sequência `g`+área), botão Gravar/Reuniões (azul contornado em repouso, vermelho/pulsando só gravando) e sino da central de notificações. No mobile há gaveta + barra inferior fixa com as 5 áreas e captura rápida de TODO. Rail desktop recolhível (`w-16`/`w-[248px]`) e persistido em `relay.sidebarRail`.
- `pages/Hoje.jsx` + `components/hoje/utils.js`: cockpit diário em `/hoje` (rota inicial `/`): objetivo do dia (`getTodayGoal`), métricas (fechados/abertos/atrasados/total), foco com captura rápida e concluir/adiar/reabrir, agenda com horários, lembretes ativos, reuniões recentes/gravação, pendências de PR/code review, cards em andamento e atalhos. Escuta `TODOS_CHANGED_EVENT`/`TODOS_REFRESH_EVENT`/`focus` e `relay:project-changed`.
- `shell/NotificationCenter.jsx`: substitui os cards flutuantes (`CoachTip`, `PendingTodosReminder`, `ScheduledReminders` não são mais renderizados no `App.jsx`). Agrega `getPendingTodos` (concluir/adiar), `getDueReminders` (dispensar), `getDayClosing` (item pós-horário que dispara `relay:open-day-closing`) e dica do coach sob demanda (guarda de 5 min). `components/DayClosingDialog.jsx` não abre mais sozinho: escuta `relay:open-day-closing`.
- `shell/CommandPalette.jsx`: navegação + ações (novo TODO inline via `addTodo`, abrir Reuniões/Gravar, encerrar dia) e busca global `/api/search`; escuta `relay:quick-todo`.
- `ui/Inspector.jsx`: painel lateral direito para detalhes de card (`components/TaskDetail.jsx`) e TODO (`components/TodoDetailsDialog.jsx`). `Board.jsx` suporta `?task=CODE` e `?view=...`; `Todos.jsx` suporta `?todo=CODIGO|ID`; fechar limpa o parâmetro preservando o resto da URL. O board ganhou a aba **Goals** (`Goals.jsx` embedded com `projectId` fixo) e o sprint do board sincroniza com o seletor da topbar.
- `pages/ConhecimentoHub.jsx`: hub com abas `base`, `memoria`, `biblioteca`, `estudos`, `skills`, `guia`, `ingles`, `traducao`; páginas correspondentes aceitam `embedded`. Rotas antigas redirecionam para `/conhecimento?tab=...`.
- `pages/GestaoHub.jsx`: abas `reviews`, `1a1`, `time` (Reviews, 1:1 e Time embedded); `/um-a-um` → `/gestao?tab=1a1`; `/time` → `/gestao?tab=time`. `Time.jsx` aceita `embedded` e mantém a navegação de semana no topo.
- Rotas: `/` → `/hoje`; `/trabalho` → `/board`; `/codigo` → `/reviews`; `/reviews-pr` → `/reviews?tab=pr`; `/dashboard`, `/todos`, `/calendario`, `/reunioes`, `/assistente`, `/projetos`, `/goals`, `/ferramentas`, `/configuracoes` seguem acessíveis como visões secundárias por Hoje/paleta. `BoardIndex` sem projeto ativo mostra estado explícito + atalho para `/projetos` (não escolhe mais o primeiro projeto).

### TODOs (pendências + nota do dia)

- A antiga tela "Meu Dia" virou a aba **Nota do dia** dentro de `/todos` (nota markdown, relatório do dia e atividade). `/meu-dia` redireciona para `/todos`; item removido da navegação e da paleta.

### Para Hoje (plano do dia)

- Antes do briefing (`GET /api/today/briefing?projectId=`, `refresh=true` por padrão), `relay/azure_sync.py` consulta o board remoto (`az boards query`) e os PRs ativos (`az repos pr list`) a partir do `boardUrl` do projeto, aplica criados/atualizados/movimentos no banco local e transforma movimentos e PRs sem review em sugestões. Falha/tempo esgotado/sem `az` só gera aviso no `remote.error`; o briefing segue com os dados locais.
- O briefing também puxa o dia anterior (`today.sugestoes_do_dia_anterior`): itens abertos do plano de ontem, os "Para amanhã"/"Bloqueios" do fechamento de ontem (histórico em `day_closing_history.json`, `day_closing.get_review`) e bloqueios/pendências da daily de ontem no banco.


- `relay/today.py` + `relay/api/ext_today.py`: briefing na primeira abertura do board do projeto no dia (sugestões do board/TODOs + perguntas). O **objetivo/meta do dia** é gerado uma vez por dia a partir dos 3 TODOs abertos mais prioritários e gravado em `<workspace>/day_goal.json` (`date`, `objetivo`, `generatedAt`, `hasOpen`); `GET /api/today/goal` devolve o arquivo enquanto for do dia (`cached: true`; `?refresh=true` regenera) e o frontend guarda cache do dia em `localStorage` (limpo ao trocar workspace), então o loading só aparece na primeira geração do dia.

Os itens do plano são **TODOs** (tabela `todos`, fonte única): `due_at` = dia+HH:MM (`tags=para-hoje`, `notes=origem=<fonte>[;semhora=1]`) e `priority_num` sequencial na ordem do plano (`priorityNum` na API, empate editável); a visão `Para Hoje` é a dos TODOs que vencem hoje + atrasados; `GET /api/today/due`. Tabela antiga `today_items` é migrada para `todos` no `init_db` e esvaziada.
- `relay/today_reminders.py`: thread que envia `notify-send` uma vez por TODO no horário (`todos.reminded_at`); o aviso no app é o `PendingTodosReminder` existente (Feito / Adiar 10min / Ver).
- UI: diálogo `TodayBriefingDialog` no Board (primeira abertura do dia por projeto). A visão `Para Hoje` (adicionar, horário, concluir, trazer pendências) é a aba **Para Hoje** dentro de `/todos`; `/para-hoje` redireciona para `/todos?tab=hoje`.

### Code Review assistido (aba em Reviews)

- Backend: `relay/code_review.py` (Git somente leitura, branches, working tree com snapshot, diff unificado em hunks, detecção de riscos, revisão incremental/`session_delta`, serializers), `relay/code_review_ai.py` (revisão manual por arquivo com lentes, validação das linhas citadas, cache, perguntas/respostas, relatório consolidado, resumo curto, exportação) e `relay/api/ext_code_review.py`.
- Modelos em `relay/db/models.py`: `CodeReviewSession`, `CodeReviewFile`, `CodeReviewComment`, `CodeReviewQuestion`; `Project.code_review_path` guarda a pasta destino dos `.md` (migração leve incluída).
- Endpoints: `GET /api/projects/{id}/code-review/branches?repo_path=`, `GET/POST /api/projects/{id}/code-review/sessions`, `GET/DELETE/PATCH .../sessions/{sid}`, `POST .../sessions/{sid}/revision`, `GET .../files/{fid}/diff`, `POST .../files/{fid}/review`, `PATCH .../files/{fid}`, CRUD `.../comments` e `.../questions`, `POST .../report`, `GET .../export.md?save=0|1`, `POST .../attach`.
- Sempre usa o provedor de IA do workspace ativo; IA só roda por clique manual (nunca ao abrir ou trocar arquivo). Sessões fixam SHAs (branch) ou snapshot dos patches (working tree), então revisões posteriores não alteram a sessão.
- Frontend: aba **Code Review** em `/reviews?tab=code` (`pages/CodeReview.jsx` + `components/code-review/*`), com setup de repo/branches/working tree, riscos, lista de arquivos, diff com comentários em linha, parecer IA por arquivo (lentes + achados), opinião do revisor, perguntas, relatório editável/resumo curto e ações de exportar/salvar pasta/anexar. O Code Review antigo da Biblioteca redireciona para essa aba. `/reviews` contém apenas reviews técnicos: **Reviews de PR** e **Code Review**; os reviews por pessoa saíram para `/gestao`.

### Gestão de pessoas (`/gestao`)

- `pages/GestaoHub.jsx`: tela única de gestão com abas **Reviews** (avaliação semanal por pessoa, `Reviews.jsx` embedded), **1:1** (`UmAUm.jsx` embedded) e **Time** (`Time.jsx` embedded); `/reviews?tab=semanais` e `/um-a-um` redirecionam para cá e `/time` redireciona para `/gestao?tab=time`. Sidebar usa o item **Gestão** no lugar do antigo 1:1/Time.
- `UmAUm.jsx` e `Time.jsx` aceitam `embedded` (escondem o PageHeader; 1:1 mantém "Nova pessoa" no topo e Time mantém a navegação de semana).

### Sincronização na rede (maestro entre computadores)

- `relay/lan_sync.py` + `relay/sync_server.py`: espelho do **workspace ativo** entre PCs na mesma rede, bidirecional (qualquer um puxa/envia de/para qualquer um). Snapshot = `maestro.db` consistente (backup SQLite) + `settings.json`/estado do workspace; exclui `ai.json`, `recordings/`, `exports/`, `sync_state.json`.
- **Backup automático** `.zip` em `~/.relay/sync-backups/` antes de aplicar (local no pull; no remoto no push). **Espelho, não merge**: substitui o workspace destino pelo snapshot (edições simultâneas não são mescladas).
- **Senha obrigatória** por computador que fornece/recebe sync: `~/.relay/sync.json` (chmod 600) guarda salt + chave PBKDF2 (nunca a senha). Requisições assinadas com HMAC-SHA256 + timestamp (5 min) + nonce; sem senha os endpoints `/sync/*` retornam 403.
- **Servidor de sync** separado em `0.0.0.0:9779` (só `/sync/info`, `/sync/snapshot`, `/sync/apply`; API local continua em 127.0.0.1:9777), iniciado por `lan_sync.start_sync_services()` nos entrypoints.
- **Descoberta UDP** (broadcast porta 45879): beacons anunciam nome, IP, porta, workspace ativo, `hasPassword`, `updatedAt`; peers expiram em 30s. `updatedAt` = mtime mais recente dos arquivos sincronizados.
- API local: `GET /api/sync/status`, `GET /api/sync/peers`, `PUT/DELETE /api/sync/password`, `POST /api/sync/pull`, `POST /api/sync/push`. UI: Configurações → **Sincronização na rede** (`SyncCard.jsx`, com confirmação antes de substituir e senha digitada por peer).

### Lembretes por horário (focados nos TODOs)

- `relay/reminders.py`: lembretes diários configuráveis por workspace (`settings.json` → `reminders`), padrões 09:00 (planejar o dia), 12:00 (pausa/almoço + registrar a manhã) e 17:00 (finalização do dia + planejar amanhã). Janela de 2h após o horário; notificação do sistema (`notify-send`) uma vez por dia por lembrete, com resumo dos TODOs abertos/vencidos e próximo item (`RTD-XXXXXX`).
- Estado diário em `<workspace>/reminders_state.json` (`notified`, `dismissed`). Thread no sidecar/N: `reminders.start_scheduler()`.
- API: `GET/PUT /api/settings/reminders`, `GET /api/reminders/due` (lembretes ativos + resumo dos TODOs), `POST /api/reminders/{id}/dismiss`.
- UI: Configurações → "Lembretes por horário" (editar horário/título/mensagem, ativar, remover, adicionar); os lembretes ativos aparecem no Hoje e na `shell/NotificationCenter.jsx` (cartão flutuante antigo não é mais renderizado) com contagem/lista de TODOs e ações; o sistema continua notificando via `notify-send`.

### Uso de IA e rotina agendada

- `relay/ai/usage.py`: telemetria local em `ai_usage` (feature, modelo, tokens de entrada/saída, duração, hora local). `invoke_text/json/vision` registram sozinhos; o provedor Claude Code devolve `usage` do CLI.
- `relay/daily_routine.py`: agendador da rotina (ações `reports` e `pdf`) nos horários de `settings.daily_routine`, com estado em `<workspace>/daily_routine.json` e teto diário em `settings.ai_budget` (0 = sem teto). Roda em thread nos entrypoints.
- API: `GET /api/ai/usage?days=7`, `GET/PUT /api/settings/daily-routine`, `POST /api/daily-routine/run` (`action: reports|pdf`).
- UI: Configurações → "Rotina do dia" e "Uso de IA"; Dashboard → "Uso de IA hoje".
- Timestamps do banco são UTC; janelas de dia local usam `relay/timeutil.limites_utc` (senão o que acontece à noite cai no dia seguinte).

### 1:1 — pessoas e encontros (fora de projeto)

- `relay/db/models.py`: `Person` (nome, papel, líder/liderado, `doc_dir` por pessoa) e `OneOnOne` (checklist, notas, transcrição, plano, análise, acordos).
- `relay/one_on_one.py`: templates de checklist (quem conduz × entrevistado), leitura do diretório de docs (só `.md`/`.pdf`, sem traversal), gravação de `plano-1-1-*`/`analise-1-1-*` no padrão do vault e prompts de plano/análise.
- `relay/api/ext_one_on_one.py`: CRUD `/api/people`, `/api/people/{id}/one-on-ones`, docs e `POST /one-on-ones/{id}/plan|analyze`.
- UI: aba **1:1** dentro de `/gestao?tab=1a1`, com pessoas, histórico, checklist por fase, notas/transcrição e botões de IA. Não entra em métricas, relatórios nem contexto de projeto.

### Memória agentic (por workspace)
- `GET /api/memory` — listar (`?q&kind&projectId&taskId&tags&limit`)
- `POST /api/memory` — gravar (title, content, kind, tags, importance…)
- `GET/PATCH/DELETE /api/memory/{id}`
- `POST /api/memory/search` — busca híbrida (semântica + keywords) + `agentContext`
- `POST /api/memory/ingest` — ingerir task|comment|document|daily|recording|sprint|kb
- `POST /api/memory/ask` — Q&A sobre memórias
- `POST /api/memory/reembed` — reprocessar embeddings
- `GET /api/memory/stats` · `GET /api/memory/kinds`
- Kinds: `fact|decision|preference|episode|procedure|context`
- Módulo: `relay/memory.py` · GUI: Ferramentas → Memória agentic

### Outros
- `POST/GET /api/labels` — labels
- `GET/POST /api/comments` — comentários
- `PATCH/DELETE /api/comments/{id}` — editar/deletar comentário
- `POST/GET /api/documents` — documentos
- `PUT/DELETE /api/documents/{id}` — editar/deletar documento
- `GET /api/activity` — log de atividade

## Convenções

- App local, single-user, sem autenticação
- Workspaces com bancos SQLite isolados
- Task codes no formato `KEY-NUMBER` (ex: `DEMO-1`)
- Colunas padrão criadas com projeto: Backlog, A fazer, Fazendo, Revisão, Concluído
- Tipos: `FEATURE`, `BUG`, `TECH_DEBT`, `IMPROVEMENT`, `CHORE`
- Prioridades: `LOW`, `MEDIUM`, `HIGH`, `URGENT`
- Comentários: `COMMENT`, `CODE_REVIEW`, `COMMIT_REF`, `DEPLOY_LOG`
- Activity log registra ações em tasks (create, update, move, delete, comment)

## Skills para agentes

18 skills com prefixo `relay-` no catálogo (`skills/catalog.py`):
- `relay-use` — orquestrador: analisa o momento e escolhe skills (`/relay-use`)
- `relay-run` — iniciar a aplicação
- `relay-api-agent` — interagir com a API REST
- `relay-task-workflow` — fluxo completo de trabalho (cria tarefa de revisão obrigatória)
- `relay-project-setup` — criar projeto com colunas e labels
- `relay-sprint-planning` — planejar sprint
- `relay-code-review-log` — registrar code reviews
- `relay-agentic-memory` — memória agentic (buscar, gravar, ingerir, Q&A)
- `relay-bug-triage` — triagem de bugs
- `relay-daily-standup` — standup automático
- `relay-tech-debt-tracker` — dívida técnica
- `relay-documentation-writer` — gerar documentação
- `relay-daily-report` — relatório diário (com PATCH append; suporta modo parcial)
- `relay-context-loader` — carregar contexto do workspace para retomar trabalho
- `relay-project-daily` — registro diário de trabalho do projeto (aba Daily)
- `relay-goals` — objetivos com progresso e contagem regressiva
- `relay-members` — responsáveis, atribuição e métricas por pessoa
- `relay-todos` — TODOs/Para Hoje: prioridade numérica, código `RTD-XXXXXX`, detalhes, ordenação, lembretes e nota do dia

## Módulo de Estudos

- **Planos**: título, categoria (LINGUAGEM/FRAMEWORK/CERTIFICACAO/CONCEITO/CURSO/LIVRO), status (PLANEJADO/EM_ANDAMENTO/PAUSADO/CONCLUIDO/ABANDONADO)
- **Tópicos**: título, peso, estimativa de horas, horas registradas, notas, status (PENDENTE/ESTUDANDO/REVISAO/CONCLUIDO/PULADO)
- **Sessões**: registro de tempo com notas e nível de confiança (1-5)
- **Progresso**: calculado automaticamente (peso dos concluídos / peso total x 100)
