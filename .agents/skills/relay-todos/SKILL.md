---
name: relay-todos
description: Use TODOs, prioridade numerica, Para Hoje (briefing/plano/lembretes) e Nota do dia no Relay Local.
---

# TODOs e Para Hoje

A tela `/todos` tem tres abas: **TODOs**, **Para Hoje** e **Nota do dia** (a antiga tela Meu Dia foi integrada aqui). Base API: `http://127.0.0.1:9777/api`.

## Modelo do TODO (fonte unica)

- `id` (numerico interno) e `code` publico no formato `RTD-1234XY` (4 digitos + 2 letras, unico, exibido na tela); use o `code` para ajustar itens pela API.
- `text`, `details` (texto livre: contexto, criterios, links, proximos passos; exibido na UI e editavel por `details`), `done`, `priorityNum` (inteiro >= 1, 1 = mais alta; **varios itens podem ter o mesmo numero**)
- `dueAt` (ISO local, "horario de entrega"), `recurrence` (`NONE|DAILY|WEEKLY|MONTHLY`)
- `projectId`, `tags` (ex.: `para-hoje`), `notes` (`origem=<board|todo|ontem|manual|pr>[;semhora=1]`)
- `snoozedUntil`, `createdAt`, `completedAt`
- `priority` (`LOW|MEDIUM|HIGH`) e legado de compatibilidade; use `priorityNum`.
- Sem `priorityNum` no POST, o TODO recebe `max(priorityNum) + 1`.
- `GET /api/todos` ordena por `priorityNum`, `sortOrder`, `id`. Na UI a tabela ordena por **Prior.** (asc/desc) ou **Entrega** (`dueAt`, asc/desc; sem data fica no fim). No Para Hoje o horario vem primeiro e a prioridade desempata.
- `priorityNum` invalido (`< 1`) -> `400`; empate e permitido.

## API de TODOs

```bash
# listar (filtros opcionais: done, projectId, q, tags)
curl -s "http://127.0.0.1:9777/api/todos?done=false"
curl -s "http://127.0.0.1:9777/api/todos/pending"     # ja venceu e nao foi feito/adiado
curl -s "http://127.0.0.1:9777/api/todos/summary"     # contagem/urgencia
curl -s "http://127.0.0.1:9777/api/todos/unassigned"  # sem projeto

# criar (priorityNum opcional; vazio = proximo; o mesmo numero pode repetir)
curl -s -X POST "http://127.0.0.1:9777/api/todos" -H 'Content-Type: application/json' -d '{"text":"Revisar PR 123","details":"Conferir o diff e anexar evidencia","priorityNum":1,"dueAt":"2026-12-21T14:00:00","tags":"para-hoje","notes":"origem=manual"}'

# buscar um TODO pelo codigo publico (ou id numerico)
curl -s "http://127.0.0.1:9777/api/todos/RTD-4821QK"

# editar (inclusive priorityNum, done, dueAt, recurrence, projectId, tags, notes)
# todas as rotas aceitam o code (RTD-XXXXXX) ou o id numerico no mesmo lugar
curl -s -X PATCH "http://127.0.0.1:9777/api/todos/RTD-4821QK" -H 'Content-Type: application/json' -d '{"priorityNum":2}'
curl -s -X PATCH "http://127.0.0.1:9777/api/todos/RTD-4821QK" -H 'Content-Type: application/json' -d '{"done":true}'

# adiar, remover, limpar concluidos
curl -s -X POST "http://127.0.0.1:9777/api/todos/RTD-4821QK/snooze" -H 'Content-Type: application/json' -d '{"minutes":10}'
curl -s -X DELETE "http://127.0.0.1:9777/api/todos/RTD-4821QK"
curl -s -X POST "http://127.0.0.1:9777/api/todos/clear-completed"
```

- `code` e gerado automaticamente (formato `RTD-1234XY`), nunca muda no PATCH e aparece na lista de TODOs e nos cards do Para Hoje. `?q=` tambem busca por `code`.
- `/api/todos/pending`, `/summary` e `/unassigned` retornam `code` em cada item.

- Concluir TODO recorrente reagenda para a proxima ocorrencia em vez de marcar `done`.
- `POST /api/todos` sem `priorityNum` -> proximo numero; `PATCH {"priorityNum": n}` troca mantendo o item.

## Para Hoje (mesma tabela `todos`)

```bash
# briefing de abertura do dia (por padrao refresh=true: consulta board remoto Azure + PRs ativos)
curl -s "http://127.0.0.1:9777/api/today/briefing?projectId=1"
curl -s "http://127.0.0.1:9777/api/today/briefing?projectId=1&refresh=false"  # so dados locais
# resposta: { projectId, projectName, date, shouldAsk, suggestions, questions, remote }
# suggestions: { key, source: board|todo|ontem|pr, text, reason, time, urgent, checked, ... }
# tambem puxa itens de ontem (plano aberto, "Para amanha"/"Bloqueios" do fechamento, daily BLOCKER/PENDING)

curl -s -X POST "http://127.0.0.1:9777/api/today/briefing/seen" -H 'Content-Type: application/json' -d '{"projectId":1}'

# montar plano: cria TODOs (tags=para-hoje; numeracao sequencial na ordem do plano)
curl -s -X POST "http://127.0.0.1:9777/api/today/plan" -H 'Content-Type: application/json' -d '{"projectId":1,"items":[{"text":"Revisar PR","time":"09:00","source":"board","taskCode":"MIG-1"}]}'

# visao do dia (TODOs que vencem hoje + pendencias anteriores)
curl -s "http://127.0.0.1:9777/api/today/items"
curl -s "http://127.0.0.1:9777/api/today/items?date=2026-12-21"
curl -s "http://127.0.0.1:9777/api/today/due"      # horario chegou e nao foi feito
curl -s -X POST "http://127.0.0.1:9777/api/today/items" -H 'Content-Type: application/json' -d '{"text":"Ligar para DBA","time":"15:30"}'
curl -s -X PATCH "http://127.0.0.1:9777/api/today/items/RTD-4821QK" -H 'Content-Type: application/json' -d '{"priorityNum":1,"time":"16:00","done":false}'
curl -s -X DELETE "http://127.0.0.1:9777/api/today/items/RTD-4821QK"
```

- Item sem horario vence 23:59 (`notes` contem `semhora=1`); com horario vira lembrete (`notify-send` + aviso no app).
- Se o remoto falhar/timeout/sem `az`, `remote.ok=false` e o briefing continua com dados locais.
- `/api/today/items/{code}` e `/api/todos/{code}` apontam para o mesmo TODO (aceitam `code` ou `id` numerico); nao existe mais tabela separada `today_items`.

## Lembretes por horário (focados nos TODOs)

```bash
curl -s http://127.0.0.1:9777/api/settings/reminders
curl -s -X PUT http://127.0.0.1:9777/api/settings/reminders -H 'Content-Type: application/json' -d '{"enabled":true,"items":[{"id":"almoco","time":"12:00","title":"Pausa para o almoço","message":"Registre a manhã e veja os TODOs da tarde.","enabled":true}]}'
curl -s http://127.0.0.1:9777/api/reminders/due       # lembretes ativos agora + resumo dos TODOs
curl -s -X POST http://127.0.0.1:9777/api/reminders/almoco/dismiss
```

- Padrões: 09:00 planejar o dia, 12:00 almoço/registrar a manhã, 17:00 finalização do dia/planejar amanhã. O lembrete vale por até 2h depois do horário e a notificação do sistema inclui "TODOs abertos hoje", vencidos e o próximo item (`RTD-XXXXXX`).

## Nota do dia e fechamento

- A nota global do dia continua em `GET/PUT/PATCH /api/daily/{date}` e aparece na aba **Nota do dia** dentro de `/todos` (com relatorio e atividade do dia). A tela antiga "Meu Dia" nao existe mais.
- Fechamento do dia: `GET /api/day-closing` (estado), `POST /api/day-closing/questions` (doc de daily -> perguntas), `POST /api/day-closing/review` (doc + respostas -> sintese) e `POST /api/day-closing` (encerra o dia). "Para amanha"/"Bloqueios" do fechamento alimentam o briefing do dia seguinte.

## Boas praticas para agentes

- Antes de sugerir plano/prioridades, ler `GET /api/today/items` e `GET /api/todos?done=false` (cada item traz `code`).
- Para ajustar um item existente use o `code` (`RTD-XXXXXX`) na rota; confirme o codigo antes de alterar.
- Numerar prioridades com `priorityNum` inteiro >= 1; repetir o numero apenas quando realmente empatar.
- Confirmar com o usuario antes de escrever/altear TODOs quando o pedido nao for explicito.
- Para tarefas do board (cards), usar `relay-task-workflow`/`relay-api-agent`; TODO nao e card.
