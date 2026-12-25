> 🇬🇧 [English version](README.en.md)

# Relay

Aplicação desktop para gestão de projetos, diário de trabalho e estudos — shell **Tauri v2** (Electron como fallback) sobre a web UI **React** (`local-client/webui`) e um **sidecar Python** (FastAPI + SQLite + IA + transcrição) — com API REST embutida para integração com agentes de IA.

> 🖼️ As capturas de tela são da UI React no app (Tauri/Electron), em 1440×900 — ver [Capturas de tela](#capturas-de-tela).

## O que é

O Relay é uma ferramenta local para desenvolvedores que querem organizar seu trabalho diário, gerenciar tarefas em kanban, acompanhar estudos e integrar agentes de IA no fluxo de desenvolvimento. Tudo roda localmente — sem servidor externo, sem conta, sem dependência de internet.

O produto tem duas camadas (ver [ADR-0001](docs/adr/0001-electron-unificacao.md)):

- **Tauri v2** (`desktop-tauri/`) — shell desktop principal; **Electron** (`electron/`) é o fallback: janela, tray, instância única, autostart, atalho global, notificações e auto-update. Nenhum dos dois reimplementa produto.
- **Python** (`local-client/`) — dono da API, do SQLite, do assistente, da transcrição (parec + faster-whisper), do sync Obsidian/LAN e do backup. Roda como sidecar do shell ou sozinho (headless).

### Principais diferenciais

- **Tudo local**: dados em SQLite, GUI desktop, sem cloud
- **Assistente**: agente de IA interno (LangGraph) com provedor configurável (LM Studio, opencode) que age sobre o board
- **Cronista**: grava reuniões/estudos, transcreve local com Whisper e resume com IA (ex-projeto wsi-cronista integrado)
- **API para agentes**: agentes de IA criam tarefas, movem no board, registram code reviews e geram relatórios — tudo via REST
- **Skills prontas**: 18 skills instaláveis que ensinam agentes a usar o Relay (inclui `relay-todos`)
- **TODOs com foco no dia**: prioridade numérica, códigos `RTD-XXXXXX`, detalhes, Para Hoje, lembretes e nota do dia no mesmo lugar
- **Lembretes e rotina**: lembretes por horário (almoço, finalização do dia), fechamento guiado do dia e notificações com resumo dos TODOs
- **Sincronização LAN**: espelhe o workspace entre computadores da mesma rede, com descoberta automática, senha por computador e backup antes de sobrescrever
- **Workspaces isolados**: cada workspace tem seu próprio banco, permitindo separar projetos pessoais de profissionais
- **Obsidian sync**: sincroniza notas diárias e tarefas com seu vault do Obsidian
- **Pomodoro integrado (GUI PySide legada)**: timer no Dashboard para sessões de foco

## Como rodar hoje

Três caminhos, em ordem de prioridade:

| Caminho | Status | Comando |
|---|---|---|
| **Tauri v2** (shell + web UI) | **principal** | `cd desktop-tauri && ./relay-tauri.sh` |
| **Electron** (shell + web UI) | fallback até a paridade total | `cd electron && npm run dev` |
| **API + web no navegador** | principal para headless/servidor | `cd local-client && ./run-web.sh` |
| **GUI PySide6** | legado em transição | `cd local-client && ./run.sh` (ou `python -m relay`) |

### 1. Shell desktop (Tauri v2 principal · Electron fallback)

```bash
# 1ª vez: cria o .venv, instala as deps Python e builda a web UI
cd local-client && ./install.sh

# Tauri v2 (principal)
cd ../desktop-tauri && npm install && ./relay-tauri.sh

# Electron (fallback)
cd ../electron && npm install && npm run dev
```

Sem `ELECTRON_URL` e sem servidor rodando, o `npm run dev` sobe o sidecar Python sozinho a partir do `.venv` de dev. Para apontar a um servidor ou ao vite já rodando:

```bash
ELECTRON_URL=http://127.0.0.1:9777 npm run dev
```

Variáveis (`RELAY_PORT`, `RELAY_PYTHON`, `RELAY_AUTOSTART`, `ELECTRON_DEV`), atalhos e limites do shell: [electron/README.md](electron/README.md).

Empacotamento (Linux):

```bash
cd electron
npm run pack   # pasta dist/ sem instalador (fumaça)
npm run dist   # AppImage + .deb
```

O `npm run dist` espera `local-client/dist-sidecar/relay-server`, gerado por `local-client/build-sidecar.sh` (PyInstaller one-file, CPU-only). Runbook completo de release e auto-update: [docs/e3-packaging.md](docs/e3-packaging.md).

### 2. API + web (headless)

```bash
cd local-client
./run-web.sh                # builda a webui se faltar e sobe API + web
# ou
python -m relay.webmain --port 9777
# ou, pelo entry point clássico:
python -m relay --headless  # alias: --no-gui
```

API em `http://127.0.0.1:9777/api`; web UI na raiz `http://127.0.0.1:9777/`.

### 3. GUI PySide6 (legado)

```bash
cd local-client
./run.sh          # ou: python -m relay
```

A GUI Qt está congelada após a paridade por view (E2) e sai depois de um release com aviso. O mapeamento do que falta migrar para HTTP está em [docs/e2-parity-matrix.md](docs/e2-parity-matrix.md).

### Documentos de arquitetura

- [ADR-0001 — Unificação no Electron](docs/adr/0001-electron-unificacao.md)
- [E2 — Matriz de paridade GUI PySide → HTTP](docs/e2-parity-matrix.md)
- [E3 — Empacotamento e release](docs/e3-packaging.md)
- [electron/README.md](electron/README.md) — variáveis, atalhos, checklist do shell
- [ADR-0002 — Tema Polymarket Desk + Tauri v2](docs/adr/0002-tauri-desk-ui.md)
- [Migração para Tauri](docs/tauri-migration.md)
- [UI — plano de reconstrução e design system](docs/ui-rebuild-plan.md)
- [UI — guia de migração das páginas](docs/ui-migration-guide.md)
- [docs/prints/](docs/prints/) — capturas de tela atuais (Electron)

## Instalação com agente de IA

Você pode pedir a um agente de IA (Claude Code, Cursor, etc.) para instalar o Relay de ponta a ponta. Esta seção tem tudo que o agente precisa: os pré-requisitos a instalar e os passos exatos. Um prompt de uma linha para começar:

> Leia a seção "Instalação com agente de IA" do README em https://github.com/WalterSilva5/relay.git, instale os pré-requisitos para o meu SO, clone o repositório, execute o `local-client/install.sh`, rode `npm install` e `npm run dev` dentro de `electron/`, e me explique como usar a aplicação.

### Pré-requisitos que o agente deve instalar

Instale estes **pacotes de sistema** primeiro. As bibliotecas Python são tratadas pelo `install.sh` dentro de um virtualenv — **não** as instale globalmente.

| Dependência | Para quê | Obrigatório |
| --- | --- | --- |
| **git** | clonar o repositório | sim |
| **Python 3.10+** (com o módulo `venv`) | sidecar: API, IA, transcrição | sim |
| **Node.js 18+ e npm** | build da web UI e shell Electron | sim (shell Electron) |
| **pulseaudio-utils** (`parec` / `pactl`) | captura do áudio do sistema em Reuniões / Transcrições | Linux, para reuniões |

Instalação por SO:

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install -y git python3 python3-venv python3-pip pulseaudio-utils nodejs npm

# Arch / Manjaro
sudo pacman -S --needed git python nodejs npm libpulse

# Fedora
sudo dnf install -y git python3 python3-pip nodejs npm pulseaudio-utils

# macOS (Homebrew)
brew install git python node

# Windows (winget) — instalação nativa; gravar reuniões exige Linux/WSL2
winget install Git.Git Python.Python.3.12 OpenJS.NodeJS
```

> **Reuniões / Transcrições** capturam o áudio do sistema via `parec` do PulseAudio — recurso **Linux**. Sem o `pulseaudio-utils` o resto da aplicação continua funcionando; só a gravação fica desabilitada.
>
> **Recursos de IA** (assistente, copiloto de reunião, contexto por imagem/tela) precisam de um provedor compatível com OpenAI configurado em **Configurações** (ex.: LM Studio local ou um endpoint pago). Ler imagens/capturas de tela como contexto exige um modelo **com visão**.

### Passos

O agente deve:

1. Instalar os pré-requisitos acima para o SO do usuário.
2. Clonar o repositório: `git clone https://github.com/WalterSilva5/relay.git`
3. Rodar o instalador dentro de `local-client/`: **`./install.sh`** (Linux/macOS) ou **`.\install.ps1`** (Windows/PowerShell) — cria um `.venv`, instala as dependências Python (`pip install -e .`), valida e builda a web UI quando o `npm` está presente.
4. Instalar o shell: `cd desktop-tauri && npm install` (Tauri; requer Rust/WebKitGTK).
5. Rodar: `./relay-tauri.sh` em `desktop-tauri/`. O Tauri sobe o sidecar Python e abre a web UI; a API fica em `http://127.0.0.1:9777/api`.
   - Fallback: `cd electron && npm install && npm run dev`.
6. Abrir **Configurações** e configurar um provedor de IA (base URL, modelo, API key) para habilitar o assistente e o copiloto de reunião.
7. Na aba **Skills**, instalar as skills no diretório do projeto do usuário — elas ensinam o agente a usar a API do Relay para criar tarefas, documentar progresso e gerar relatórios.
8. *(Opcional)* Empacotar: `cd electron && npm run dist` (AppImage + .deb) — ver [docs/e3-packaging.md](docs/e3-packaging.md).

## Funcionalidades

### Interface e navegação (Hoje + 5 áreas)

O app abre em `/hoje`, um cockpit diário, em vez de uma tela de menu. O shell tem um rail curto com cinco áreas:
- **Hoje** (`/hoje`): objetivo do dia, métricas de TODOs (fechados/abertos/atrasados/total), foco com captura rápida e conclusão/adiamento, agenda do dia, lembretes, reuniões recentes, pendências de código e cards em andamento do projeto ativo.
- **Trabalho** (`/board`): board do projeto ativo com abas Board, Métricas, Roadmap, **Goals**, Daily e Planejamento de Sprints. O sprint ativo é escolhido na topbar e sincronizado com o board. `/trabalho` redireciona para `/board`; sem projeto ativo a tela orienta selecionar um projeto em vez de abrir o primeiro silenciosamente.
- **Código** (`/reviews`): Reviews de PR + Code Review. `/codigo` redireciona para `/reviews`.
- **Gestão** (`/gestao`): Reviews por pessoa + 1:1 + Time. `/time` redireciona para `/gestao?tab=time`.
- **Conhecimento** (`/conhecimento`): Base, Memória, Biblioteca, Estudos, Skills, Guia, Inglês e Tradução em abas; as rotas antigas (`/base`, `/memoria`, `/biblioteca`, `/estudos`, `/skills`, `/guia`, `/ingles`, `/traducao`) redirecionam para a aba correspondente.

A **topbar** carrega o contexto persistente: Workspace, Projeto e Sprint (o projeto ativo é lembrado por workspace e a troca não força sair da tela atual), busca/ações (`Ctrl K`), botão **Gravar/Reuniões** (azul contornado em repouso, vermelho/pulsando só durante gravação), sino da **Central de notificações** e tema. No mobile, workspace/projeto/sprint ficam numa linha compacta e há barra inferior com as 5 áreas + captura rápida de TODO.

- **Paleta de comandos** (`Ctrl K`, `/`, `N`): navegação, busca global e ações rápidas — criar TODO inline, abrir Reuniões/Gravar e Encerrar o dia. Atalhos `g` + `h/t/c/g/k` vão para Hoje/Trabalho/Código/Gestão/Conhecimento; `R` abre Reuniões.
- **Central de notificações** substitui os cards flutuantes: agrega TODOs para agora (concluir/adiar), lembretes por horário (dispensar), fechamento do dia (abre o diálogo só por ação do usuário) e dica do coach (buscada sob demanda ao abrir o painel). O modal de fechamento do dia não abre mais sozinho.
- **Inspector lateral**: cards do board e detalhes de TODO abrem num painel à direita mantendo board/lista/filtros/scroll atrás; hrefs profundos `?task=CODE` e `?todo=CODIGO` reabrem o painel e fecham limpando a query. O detalhe de card continua com comentários, checklist, campos e dependências; o de TODO mantém detalhes/salvar/excluir.
- **Legado acessível**: `/dashboard` (visão geral/métricas), `/todos`, `/calendario`, `/reunioes`, `/assistente`, `/projetos`, `/goals`, `/ferramentas`, `/configuracoes` continuam funcionando por links do Hoje, paleta e atalhos.

### TODOs, Para Hoje e Nota do dia (`/todos`)
A antiga tela "Meu Dia" foi integrada aqui; `/todos` é a central do dia de trabalho, com 3 abas:
- **TODOs**: lista ordenável por **prioridade** (`priorityNum` inteiro ≥ 1; menor vem primeiro; o mesmo número pode repetir em vários itens) ou por **entrega** (data + hora; sem data fica no fim). Cada TODO tem **código público** `RTD-XXXXXY` (aleatório, exibido na tela e aceito pela API para ajuste por agentes), **detalhes livres** (contexto, critérios, links) e campos separados de **data** e **hora** de entrega, coloridos pela proximidade do prazo (vermelho ≤ 1 dia, amarelo ≤ 4 dias, azul claro > 4 dias). Linhas e cards são coloridos pela prioridade (1 vermelho, 2–3 amarelo, 4+ azul claro). Inclui filtro para **ocultar fechados há mais de X dias** (padrão 7), botões explícitos de Concluir/Reabrir, Detalhes e Excluir, e lembretes para itens com horário já vencido.
- **Para Hoje**: visão dos TODOs que vencem hoje + pendências anteriores, com horário, prioridade, detalhes e lembretes. O briefing de abertura do dia (ao abrir o board do projeto pela primeira vez no dia) atualiza o board remoto/O PRs, puxa pendências de ontem (plano, fechamento e daily) e monta o plano criando TODOs. Itens com horário disparam lembrete.
- **Nota do dia**: nota em markdown, relatório do dia e atividade do dia (a API `/api/daily/{date}` continua a mesma).
- No topo, um card de **Objetivo do dia** em texto simples (3 TODOs mais prioritários em sequência) e métricas rápidas: **Fechados hoje**, **Em aberto hoje**, **Atrasados** e **Total de hoje**. O contador de pendências aparece no item **Hoje** do rail e no sino da central de notificações, atualizando na hora a cada alteração.

### Dashboard
Abas **Visão geral** e **Métricas do workspace** (`/dashboard`; `/metricas` redireciona para a aba de métricas), acessível como visão secundária pelo Hoje e pela paleta. A visão geral traz KPIs de tarefas/entregas/lead time/cycle time, digest do standup por IA, bullet list de registro, relatórios de ontem por projeto, uso de IA do dia, atividade recente e projetos. A aba de métricas reúne throughput semanal, distribuição por tipo/prioridade e ranking por projeto. Os dados vêm de `/api/projects/metrics`, `/api/activity`, `/api/projects` e `/api/ai/usage`.

### Board Kanban e Roadmap
Board horizontal com colunas customizáveis por projeto, filtros por prioridade/épico/tag/origem/responsável, seletor de sprint sincronizado com a topbar, WIP limits, quick-add e botão **Mover →** para avançar tarefas. Colunas grandes mostram um lote inicial de cards e liberam o restante em **Mostrar mais**. Clicar no card abre o detalhe no **inspector lateral** (com descrição, checklist, comentários e dependências) sem perder o board; o card fica linkável por `?task=CODE`. A aba **Goals** permite criar/acompanhar objetivos do projeto dentro do próprio board. Agentes sempre criam tarefas de revisão (`requiresHuman: true`).

A aba **Roadmap** do board apresenta o projeto como **mapa mental/fluxograma SVG** (projeto → Módulos → Fases/sprints → Marcos → Próximos), com progresso por módulo/entrega, status coloridos, zoom e tooltips; os mesmos filtros de métricas (`exclude`, `excludeDeprioritized`) valem para tela, PDF e API. As abas do board aceitam `?view=board|metrics|roadmap|goals|daily|planning`.

### Reviews de código
`/reviews` reúne os reviews técnicos em duas abas:
- **Reviews de PR**: monta o documento de review a partir do diff do PR (base `merge-base`, conflito via `merge-tree`), com veredito e checagens (escopo do card, testes, paridade/contrato, multi-tenant, IDs longos); exporta `.md` e envia para o destino configurado. `/reviews-pr` redireciona para `/reviews?tab=pr`.
- **Code Review assistido**: compara duas branches locais ou o working tree (`merge-base` ou ponta a ponta), fixa os SHAs/snapshot, lista arquivos com status e `+/-`, exibe diff estruturado com comentários em linha, destaca riscos determinísticos (testes, migração/DDL, segredos, binários, lockfiles), permite revisão manual por arquivo com IA (lentes padrão/segurança/desempenho/testes/arquitetura, cache, validação das linhas citadas), opinião do revisor, perguntas/respostas sobre o diff, revisão incremental entre rodadas, vínculo com card/TODO, relatório consolidado editável com resumo curto para PR e exportação `.md` (download ou pasta configurada). Toda chamada de IA é manual e usa o provedor do workspace ativo. `relay/code_review.py`, `relay/code_review_ai.py` e `relay/api/ext_code_review.py`.
- API: `/api/projects/{id}/pr-reviews` (+ `/diff`, `/export.md`, `/send`, `/reopen`), `/api/projects/{id}/reviews` (+ `/export.md`, `/send`, `/reopen`) e `/api/projects/{id}/code-review` (+ `/branches`, `/sessions`, `/sessions/{sid}`, `/revision`, `/files/{fid}/diff|review`, `/comments`, `/questions`, `/report`, `/export.md`, `/attach`).

### Gestão de pessoas
`/gestao` unifica o acompanhamento do time em três abas:
- **Reviews**: avaliação semanal por pessoa no formato do vault (competências técnicas/comportamentais, comentário e evidências), com comparação entre semanas. `/reviews?tab=semanais` redireciona para cá.
- **1:1**: pessoas, encontros, checklist por fase, notas/transcrição, documentos e análises/planos por IA. `/um-a-um` redireciona para `/gestao?tab=1a1`.
- **Time**: relatório semanal por membro a partir do board + anotações, navegação de semanas e exportação. `/time` redireciona para `/gestao?tab=time`.
- API: `/api/people`, `/api/people/{id}/one-on-ones` (+ docs, plano, análise), `/api/projects/{id}/reviews` e `/api/projects/{id}/team-weekly`.

### Assistente e Coach proativo
Assistente de IA interno com provedor configurável por workspace (LM Studio, opencode, Claude Code CLI ou qualquer API compatível com OpenAI), construído com LangGraph e ferramentas internas. Lê o board, sugere prioridades, cria TODOs e comenta tarefas.

**Coach proativo:** dicas curtas ao longo do dia exibidas sob demanda na **Central de notificações** (sem cards flutuantes cobrindo a tela). O contexto considera apenas o **fluxo ativo** (Doing/Dev Review/Dev Box/In Test/Rework), o **plano de hoje (TODOs)** e vencidos; itens de backlog/refinamento/prontos e já testados/verificados são trabalho futuro e não são tratados como parados, evitando dicas genéricas de limpeza de WIP. Configurável em Configurações → Coach proativo; `GET /api/coach/tip`.

### Lembretes por horário e fechamento do dia
- **Lembretes por horário** (Configurações → Lembretes por horário): padrões **09:00** (planejar o dia), **12:00** (pausa para almoço + registrar o período da manhã) e **17:00** (finalização do dia + planejar amanhã), editáveis/adicionáveis por workspace. Cada um vale por 2h após o horário e dispara notificação do sistema + item na central de notificações/Hoje com o resumo dos TODOs (abertos, vencidos e próximos).
- **Fechamento do dia**: após as 18h, o Hoje mostra um aviso e a central de notificações um item para abrir o diálogo (não abre sozinho); reflexão guiada em 3 passos (colar doc de daily → perguntas → síntese) e histórico por dia alimentando o briefing do dia seguinte.
- API: `GET/PUT /api/settings/reminders`, `GET /api/reminders/due`, `POST /api/reminders/{id}/dismiss`, `GET /api/day-closing`, `POST /api/day-closing/questions|review`.

### Sincronização na rede (maestro entre computadores)
Configurações → **Sincronização na rede**: espelhe o workspace ativo entre computadores na mesma rede, de qualquer um para qualquer um:
- **Descoberta automática** via beacons UDP broadcast (`45879`): os peers aparecem com nome, IP, workspace ativo, se têm senha e **quando os dados foram atualizados por último** (TTL 30s).
- **Senha obrigatória** no computador que fornece/recebe: guardada como salt + chave PBKDF2 em `~/.relay/sync.json` (chmod 600); requisições assinadas com HMAC-SHA256 + timestamp + nonce. Computadores sem senha retornam 403 e não podem ser sincronizados.
- **Snapshot do workspace** (`maestro.db` consistente + configurações/estado, sem `ai.json`, gravações/áudio ou exports), servido por um servidor separado em `0.0.0.0:9779` (só `/sync/*`); a API local segue em loopback. **Puxar dados** ou **Enviar dados** substitui o workspace destino pelo snapshot depois de criar um backup `.zip` automático em `~/.relay/sync-backups/`. É espelho, não merge de edições simultâneas.
- API local: `GET /api/sync/status|peers`, `PUT/DELETE /api/sync/password`, `POST /api/sync/pull|push`.

### Transcrições (Reuniões)### Transcrições (Reuniões)
Grava reuniões e sessões de estudo (microfone e/ou áudio do sistema via PipeWire/PulseAudio), transcreve localmente com faster-whisper e gera resumos estruturados com IA — reuniões viram pontos-chave/decisões/ações; estudos viram conceitos/exercícios/tópicos relacionados.

A tela segue um fluxo explícito: **📁 Destino → 1 Preparar → 2 Gravar → 3 Resultado**.

- **📁 Destino** — workspace e projeto de destino ficam no topo: é para lá que a reunião e as tarefas geradas vão. Trocar de workspace pede confirmação.
- **1 Preparar** — pauta/objetivos e contexto anexado (arquivos, PDFs, imagens ou uma captura de tela; imagens/telas são lidas por um modelo com visão), para o copiloto já iniciar sabendo do que se trata.
- **2 Gravar** — fontes de áudio num bloco recolhível (o botão Gravar fica em destaque). Com o **copiloto ao vivo**, plano, dicas, ações, decisões e perguntas & respostas aparecem em tempo real, além do campo "perguntar à reunião".
- **3 Resultado** — transcrição + resumo e uma barra de ações agrupada: `↻ Analisar com IA │ Documento: Exportar/Copiar │ Enviar para: Criar tarefas/Nota do dia`. O resumo alterna entre **código Markdown e visualização formatada**.
- **Análise automática** — ao terminar a transcrição o relatório é gerado sozinho (havendo provedor de IA); não é preciso clicar em "Analisar".
- **Transcrição editável** — corrija o texto a qualquer momento e o agente **revisa os itens** automaticamente.
- **Respostas manuais** — responda as perguntas do agente nos próprios cards; ele trata as respostas como informação confirmada e não as descarta ao reprocessar.
- **Tudo salvo automaticamente** — plano/dicas/ações/decisões/perguntas ficam gravados com a reunião; ao reabrir, ela volta exatamente como estava.
- **Ver um monitor** — deixe o assistente ver periodicamente uma tela escolhida para ajudar a resolver tarefas na tela; ativável/desativável durante a reunião.
- **Importar de transcrições externas** — crie uma reunião a partir de uma exportação do Meet/Teams (texto, VTT/SRT, PDF, DOCX) e rode a mesma análise.
- **Histórico** — pesquisável; **➕ Nova reunião** (começa do zero), excluir, arquivar e reordenar; reuniões nomeadas com prefixo de data/hora.
- Atalho global **Ctrl+Shift+R**.

Funcionalidades migradas do projeto wsi-cronista.

### Projetos
Criar e gerenciar projetos com chave única (ex: DEMO). Cada projeto tem suas colunas de board, tarefas, labels e métricas próprias.

### Labels
Criar labels com cores da paleta, aplicar em tarefas para categorizar e filtrar. Labels são compartilhadas entre projetos do mesmo workspace.

### Métricas
Indicadores do workspace na aba **Métricas do workspace** do Dashboard (total, concluídas 7/30 dias, lead/cycle time, throughput semanal e distribuição por tipo/prioridade/projeto) e indicadores por projeto na aba **Métricas** do Board (contrato único `/api/projects/{id}/metrics/summary`, legenda de estágios e export PDF).

### Calendário
Grade mensal de dias úteis por workspace: meta mensal de horas, feriados cadastrados e ritmo diário necessário. Clique num dia para ver os lançamentos e registrar/editar/excluir horas (soma com o cronômetro da Biblioteca). API `/api/calendar`, `/api/calendar/settings`, `/api/calendar/holidays`, `/api/timelogs`; tela `/calendario`.

### Estudos
Planos de estudo com roadmap visual, categorias (Linguagem, Framework, Certificação, Conceito, Curso, Livro), tópicos ponderados, sessões com tracking de horas e nível de confiança (1-5).

### Base de conhecimento
Notas/wiki (reusa `Document` type=KB) com backlinks `[[título]]` e Q&A da IA sobre as notas (RAG-lite: recuperação por palavras-chave + resposta com citações). API `/api/kb/notes`, `/api/kb/ask`; tela `/base`.

### Skills
Catálogo de 18 skills para agentes de IA (inclui `relay-todos`). Cada skill é um arquivo SKILL.md; na web/Electron você visualiza, copia ou baixa o conteúdo, e a instalação em `.claude/skills/` é feita pela GUI PySide legada (botão "Instalar todas") ou manualmente.

### Instruções
Guia de uso da aplicação com 12 seções, incluindo explicações de cada tela, fluxo de trabalho, o papel dos agentes e tarefas de revisão.

### Configurações
- **Aparência**: tema claro/escuro/sistema/automático por horário (18h/6h padrão, configurável).
- **Provedores de IA por workspace**: provedores OpenAI-compatíveis (LM Studio, Ollama, opencode, Claude Code CLI etc.), modelo e chave isolados por workspace (`ai.json`, chmod 600).
- **Rotina do dia**: horários para gerar relatórios de ontem e PDFs de métricas; teto diário de tokens de IA.
- **Lembretes por horário**: editar/adicionar/remover lembretes com resumo dos TODOs.
- **Sincronização na rede**: senha deste computador + lista de peers descobertos + Puxar/Enviar dados.
- **Coach proativo**: ativar/intervalo das dicas.
- **Uso de IA**, backup do banco (incluindo download) e demais preferências (PDFs/`daily_routine`, transcrição etc.).

### Recursos gerais
- Tema dark/light/sistema/automático com toggle no Topbar
- Central de notificações no sino (TODOs para agora, lembretes, fechamento do dia e dica do coach), sem overlays flutuantes cobrindo o conteúdo
- Gravar/Reuniões em destaque na topbar e no rail: azul contornado em repouso, vermelho e pulsando durante gravação ao vivo
- Paleta de comandos/ações (`Ctrl K`, `/`, `N`, atalhos `g`+área) e barra inferior de navegação no mobile
- Inspector lateral com deep links (`?task=`, `?todo=`) preservando o contexto da lista/board
- Workspaces isolados com bancos separados; backup do banco (com cópia e restauração)
- Sincronização com Obsidian vault por workspace e sincronização LAN do maestro entre computadores
- Nota do dia, fechamento guiado e rotina agendada de relatórios/PDF

## Início Rápido (instalação automatizada)

Os dois scripts do `local-client` fazem o mesmo: encontram o Python 3.10+, criam a `.venv`, instalam as dependências, validam a instalação e buildam a web UI quando há `npm`.

**Linux / macOS**

```bash
cd local-client
./install.sh    # cria venv + instala dependências + valida + builda a webui
./run.sh        # GUI Qt (legado)
./run-web.sh    # API + web (headless)
```

**Windows (PowerShell)**

```powershell
cd local-client
.\install.ps1   # cria venv + instala dependências + valida
.\run.ps1       # executa a aplicação (opcional: --port 8888)
```

> Se o PowerShell bloquear o script, rode:
> `powershell -ExecutionPolicy Bypass -File .\install.ps1`
>
> **Nota Windows:** a *gravação* de reuniões usa o `parec` do PulseAudio e é
> exclusiva do Linux. O resto funciona no Windows (board, assistente de IA,
> importar transcrições do Meet/Teams, web UI); só a captura de áudio ao vivo
> fica indisponível.

Ou manualmente:

```bash
cd local-client
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
python -m relay.webmain        # API + web
# ou: python -m relay          # GUI Qt (legado)
```

### Porta customizada

```bash
./run.sh --port 8888              # GUI Qt (legado)
python -m relay.webmain --port 8888
RELAY_PORT=8888 npm run dev       # Electron (em electron/)
```

## API REST para agentes

A API roda em `http://127.0.0.1:9777/api` sem autenticação. Endpoints principais:

| Recurso | Endpoints |
|---|---|
| Health | `GET /api/health` |
| Projetos | `POST/GET /api/projects`, `GET /api/projects/metrics` |
| Tarefas | `POST/GET /api/tasks`, `GET/PATCH/DELETE /api/tasks/{code}`, `POST /api/tasks/{code}/move` |
| Checklist | `POST /api/tasks/{code}/checklist`, `PATCH/DELETE /api/tasks/checklist/{id}` |
| Labels | `POST/GET /api/labels`, `POST/DELETE /api/labels/{id}/tasks/{task_id}` |
| Comentários | `GET/POST /api/comments`, `PATCH/DELETE /api/comments/{id}` |
| Diario | `GET/POST /api/daily/{date}`, `PATCH /api/daily/{date}/report` |
| TODOs | `GET/POST /api/todos`, `GET/PATCH/DELETE /api/todos/{code|id}`, `POST /api/todos/{code|id}/snooze`, `/api/todos/pending|summary|unassigned` |
| Para Hoje | `GET /api/today/briefing`, `POST /api/today/briefing/seen|plan`, `GET/POST /api/today/items`, `PATCH/DELETE /api/today/items/{code|id}`, `GET /api/today/due` |
| Lembretes | `GET/PUT /api/settings/reminders`, `GET /api/reminders/due`, `POST /api/reminders/{id}/dismiss` |
| Rotina e fechamento | `GET/POST /api/day-closing`, `POST /api/day-closing/questions|review`, `GET/PUT /api/daily-routine` |
| Sync LAN | `GET /api/sync/status|peers`, `PUT/DELETE /api/sync/password`, `POST /api/sync/pull|push` |
| Estudos | `POST/GET /api/study/plans`, `PATCH/DELETE /api/study/plans/{id}` |
| Reviews | `POST/GET /api/projects/{id}/reviews`, `POST/GET /api/projects/{id}/pr-reviews`, `GET/POST /api/projects/{id}/code-review/sessions` (+ branches, revision, diff, review, comments, questions, report, export.md, attach) |
| Histórico | `GET /api/tasks/{code}/history` |
| Changelog | `GET /api/projects/{project_id}/changelog?days=7` |
| Atividade | `GET /api/activity` |

## Skills para agentes de IA

| Skill | O que faz |
|---|---|
| `relay-use` | Orquestrador: analisa o momento e escolhe quais skills usar |
| `relay-run` | Iniciar a aplicação (GUI + API) |
| `relay-api-agent` | Ensina o agente a usar a API REST |
| `relay-task-workflow` | Fluxo completo: pegar task, implementar, mover, documentar |
| `relay-project-setup` | Criar projeto com colunas e labels padrão |
| `relay-sprint-planning` | Planejar sprint com estimativas e priorização |
| `relay-code-review-log` | Registrar code reviews como comentários |
| `relay-bug-triage` | Triagem de bugs com prioridade e reprodução |
| `relay-daily-standup` | Gerar relatório de standup automático |
| `relay-tech-debt-tracker` | Registrar e priorizar dívida técnica |
| `relay-documentation-writer` | Gerar documentação a partir do código |
| `relay-daily-report` | Relatório diário com notas, atividade e resumo (suporta modo parcial) |
| `relay-context-loader` | Carregar contexto completo do workspace para retomar trabalho de onde parou |
| `relay-agentic-memory` | Memória agentic do workspace: buscar, gravar, ingerir e consultar decisões |
| `relay-project-daily` | Ler, filtrar, criar e editar o registro diário do projeto |
| `relay-goals` | Acompanhar objetivos com progresso e contagem regressiva |
| `relay-members` | Gerenciar responsáveis, atribuir cards e ver métricas por pessoa |
| `relay-todos` | TODOs, prioridade numérica, ordenação, Para Hoje, código `RTD-XXXXXX`, detalhes, lembretes e nota do dia |

## Capturas de tela

Capturas reais do app (shell + web UI), 1440×900, **tema Polymarket Desk (dark navy + verde)**, workspace **Exemplo** (projeto fictício **Portal do Cliente**, 26 tarefas e TODOs de demonstração — **nenhum dado do workspace GAV**), em **25/12/2026**:

![Hoje](docs/prints/hoje.png?v=20261225)
![Dashboard](docs/prints/dashboard.png?v=20261225)
![Board kanban](docs/prints/board.png?v=20261225)
![Roadmap em mapa mental](docs/prints/roadmap.png?v=20261225)
![TODOs](docs/prints/todos.png?v=20261225)
![Para Hoje](docs/prints/para-hoje.png?v=20261225)
![Métricas do workspace](docs/prints/metricas.png?v=20261225)
![Reviews de PR](docs/prints/reviews-pr.png?v=20261225)
![Reuniões](docs/prints/reunioes.png?v=20261225)
![Gestão](docs/prints/gestao.png?v=20261225)

As capturas antigas da GUI Qt (legado) continuam em `local-client/docs/screenshots/`

<details>
<summary>Capturas antigas (GUI Qt, legado)</summary>

![Dashboard](local-client/docs/screenshots/dashboard-light.png)
![Board com sprints](local-client/docs/screenshots/board-light.png)
![Reuniões](local-client/docs/screenshots/reunioes-light.png)

</details>

## Estrutura do projeto

```
relay/
├── electron/                  # Shell desktop (Electron): janela, tray, hotkey, update
├── desktop-tauri/             # Shell Tauri v2 (padrão atual; Electron é fallback)
│   ├── main.js                # processo principal + ciclo de vida do sidecar
│   ├── preload.js
│   ├── assets/                # ícone
│   └── README.md
│
├── local-client/              # Produto Python (FastAPI + SQLite + IA + áudio)
│   ├── relay/                 # Código fonte
│   │   ├── api/               # FastAPI (endpoints)
│   │   ├── db/                # SQLAlchemy + SQLite
│   │   ├── ai/                # Assistente (LangGraph)
│   │   ├── transcricoes/      # Gravação + Whisper
│   │   ├── gui/               # GUI PySide6 (legado; congela após E2)
│   │   └── skills/            # Catálogo de skills
│   ├── webui/                 # Web UI React + Vite (UI oficial no Electron/Tauri)
│   ├── install.sh             # Instalação (venv + deps + webui)
│   ├── run.sh                 # GUI Qt (legado)
│   ├── run-web.sh             # API + web (headless)
│   ├── build-sidecar.sh       # PyInstaller one-file (E3)
│   ├── pyproject.toml         # Dependências Python
│   └── docs/screenshots/      # Capturas antigas (GUI Qt)
│
├── web-client/                # Web client (NestJS + Angular) — CONGELADO (ADR-0001)
├── mcp/                       # Servidor MCP para integração
├── docs/
│   ├── adr/0001-electron-unificacao.md
│   ├── e2-parity-matrix.md
│   ├── e3-packaging.md
│   └── prints/                # Capturas atuais do app Electron
├── CLAUDE.md                  # Guia para agentes de IA
└── README.md
```

## Dados

Os dados ficam em `~/.relay/`:

```
~/.relay/
├── config.json                # Configurações (workspaces, vault paths, tema)
└── workspaces/
    ├── default/
    │   └── maestro.db         # Banco SQLite do workspace padrão
    └── {workspace-id}/
        └── maestro.db         # Banco SQLite de cada workspace
```

## Requisitos

- Python 3.10+ (com o módulo `venv`)
- Node.js 18+ e npm — build da web UI e shell Electron
- git
- Sistema operacional: Linux, macOS ou Windows (Windows via WSL2)
- Qt 6 (instalado automaticamente com PySide6) — necessário apenas para a GUI legada
- `pulseaudio-utils` (`parec` / `pactl`) — só Linux, para gravação em Reuniões/Transcrições
- Provedor de IA compatível com OpenAI — opcional, para habilitar o assistente e o copiloto de reunião (modelo com visão é necessário para ler imagens/telas como contexto)
- App empacotado: **Linux** (X11 + Wayland) nesta fase; Windows depois (ADR-0001)

Veja [Instalação com agente de IA](#instalação-com-agente-de-ia) para os comandos de instalação por SO.

## Licença

Licença Privada. Copyright (c) 2026 WalterSilva5. Todos os direitos reservados. Consulte o arquivo [LICENSE](LICENSE) para detalhes.
