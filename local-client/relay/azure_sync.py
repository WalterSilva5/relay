"""Atualização sob demanda do board remoto (Azure DevOps) para o Relay local.

Antes de montar o "Para Hoje", o app consulta o board remoto (somente leitura
via `az boards query`), aplica as novidades no banco local (criados, mudanças
de coluna, título, responsável, tags) e lê os PRs ativos (`az repos pr list`)
para sugerir o que fazer hoje.

Tudo é best-effort: sem `az` logado, sem URL do board ou timeout, a rotina
apenas retorna o erro e o briefing segue com os dados locais.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import unquote, urlparse

# Ordem do template Azure (mesmo do script de sync manual)
TEMPLATE_ORDER = [
    "To do", "Approved", "Refinement", "Ready for Dev", "Doing",
    "Dev Review", "Dev Box", "In Test", "Rework", "Verified", "Accepted", "Done",
]
_ORDER_INDEX = {n.lower(): i for i, n in enumerate(TEMPLATE_ORDER)}

WIQL_FIELDS = (
    "[System.Id], [System.Title], [System.State], [System.AssignedTo], "
    "[System.Tags], [System.CreatedDate], [System.ChangedDate], "
    "[Microsoft.VSTS.Common.ClosedDate], [Microsoft.VSTS.Common.ResolvedDate]"
)


def parse_board_url(url: str | None) -> tuple[str, str] | None:
    """Extrai (organização_url, projeto) de uma URL de board do Azure DevOps.

    `https://dev.azure.com/GrupoAvenida/VAR%203.0%20-%20Migra%C3%A7%C3%A3o%20GX/_boards/...`
    → (`https://dev.azure.com/GrupoAvenida`, `VAR 3.0 - Migração GX`).
    """
    bruto = (url or "").strip()
    if not bruto:
        return None
    try:
        partes = [unquote(p) for p in urlparse(bruto).path.split("/") if p]
    except Exception:  # noqa: BLE001
        return None
    if len(partes) < 2:
        return None
    host = urlparse(bruto)
    if not host.scheme or not host.netloc:
        return None
    org = f"{host.scheme}://{host.netloc}/{partes[0]}"
    projeto = partes[1]
    if not projeto:
        return None
    return org, projeto


def _az_disponivel() -> bool:
    return shutil.which("az") is not None


def _run_az(args: list[str], timeout: int = 60) -> tuple[bool, object]:
    try:
        proc = subprocess.run(
            ["az", *args], capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        return False, "CLI az não encontrado"
    except subprocess.TimeoutExpired:
        return False, f"az excedeu {timeout}s"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:300]
    if proc.returncode != 0:
        erro = (proc.stderr or proc.stdout or "").strip()
        return False, (erro[:400] or f"az saiu com código {proc.returncode}")
    saida = (proc.stdout or "").strip()
    try:
        return True, json.loads(saida) if saida else []
    except json.JSONDecodeError:
        return False, "resposta do az não é JSON"


def fetch_work_items(org: str, projeto: str, timeout: int = 60) -> tuple[bool, object]:
    wiql = (
        f"SELECT {WIQL_FIELDS} FROM WorkItems WHERE [System.TeamProject] = "
        f"'{projeto.replace(chr(39), chr(39) * 2)}' ORDER BY [System.ChangedDate] DESC"
    )
    return _run_az([
        "boards", "query", "--organization", org, "--project", projeto,
        "--wiql", wiql, "-o", "json",
    ], timeout=timeout)


def fetch_prs(org: str, projeto: str, timeout: int = 45) -> tuple[bool, object]:
    """PRs ativos do projeto no Azure Repos."""
    return _run_az([
        "repos", "pr", "list", "--organization", org, "--project", projeto,
        "--status", "active", "-o", "json",
    ], timeout=timeout)


def _data_conclusao(fields: dict):
    for chave in ("Microsoft.VSTS.Common.ClosedDate",
                  "Microsoft.VSTS.Common.ResolvedDate",
                  "System.ChangedDate"):
        valor = fields.get(chave)
        if not valor:
            continue
        try:
            return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            continue
    return None


def apply_items(session, project, items: list[dict]) -> dict:
    """Aplica os work items remotos no projeto local (idempotente).

    Devolve `{created, updated, ignored, changes:[{code,title,from,to,kind}]}`
    onde `kind` é `moved | created | updated`.
    """
    from relay.db.models import ActivityLog, BoardColumn, Label, Task, get_or_create_member

    # colunas do template (cria as que faltarem e reordena)
    col_by_name = {
        c.name.lower(): c
        for c in session.query(BoardColumn).filter(BoardColumn.project_id == project.id).all()
    }
    estados = {it.get("fields", {}).get("System.State", "To do") for it in items}
    for state in sorted(estados, key=lambda x: _ORDER_INDEX.get(x.lower(), 99)):
        if state.lower() not in col_by_name:
            max_order = max((c.order for c in col_by_name.values()), default=-1)
            col = BoardColumn(
                project_id=project.id, name=state,
                order=_ORDER_INDEX.get(state.lower(), max_order + 1),
                is_done=(state.lower() == "done"),
            )
            session.add(col)
            session.flush()
            col_by_name[state.lower()] = col
    for col in session.query(BoardColumn).filter(BoardColumn.project_id == project.id).all():
        if col.name.lower() in _ORDER_INDEX:
            col.order = _ORDER_INDEX[col.name.lower()]
    session.flush()

    criados = atualizados = ignorados = 0
    changes: list[dict] = []
    for it in items:
        wid = it.get("id")
        f = it.get("fields") or {}
        if wid is None:
            continue
        title = (f.get("System.Title") or "").strip()[:250] or f"GAVAR-{wid}"
        state = f.get("System.State") or "To do"
        assignee = (f.get("System.AssignedTo") or {}).get("displayName")
        col = col_by_name.get(state.lower()) or next(iter(col_by_name.values()))

        raw_tags = (f.get("System.Tags") or "").strip()
        tag_names = [t.strip() for t in raw_tags.split(";") if t.strip()] if raw_tags else []
        vistos: set[str] = set()
        tag_names = [t[:60] for t in tag_names if not (t in vistos or vistos.add(t))]

        local_com_mesmo_numero = session.query(Task).filter(
            Task.project_id == project.id, Task.number == wid, Task.is_local == True,  # noqa: E712
        ).first()
        if local_com_mesmo_numero:
            ignorados += 1
            continue

        task = session.query(Task).filter(
            Task.project_id == project.id, Task.number == wid, Task.is_local == False,  # noqa: E712
        ).first()
        if task:
            changed = False
            old_col = task.column_id
            if task.title != title:
                task.title = title
                changed = True
            if task.column_id != col.id:
                old_name = None
                for c in col_by_name.values():
                    if c.id == old_col:
                        old_name = c.name
                        break
                task.column_id = col.id
                changed = True
                session.add(ActivityLog(
                    entity_type="task", entity_id=task.id, action="moved",
                    detail=f"{old_name or '?'} -> {col.name} (Azure)",
                ))
                changes.append({
                    "kind": "moved", "code": f"{project.key}-{wid}", "title": title,
                    "from": old_name or "?", "to": col.name, "taskId": task.id,
                })
            if col.is_done:
                quando = _data_conclusao(f)
                if quando and (task.done_at is None or abs((task.done_at - quando).days) > 0):
                    task.done_at = quando
                    changed = True
            if (task.assignee or "") != (assignee or ""):
                task.assignee = assignee
                changed = True
                if assignee:
                    get_or_create_member(session, project.id, assignee)
            existing_labels = {lb.name for lb in task.labels}
            if existing_labels != set(tag_names):
                task.labels.clear()
                for tname in tag_names:
                    lb = session.query(Label).filter(Label.name == tname).first()
                    if not lb:
                        lb = Label(name=tname)
                        session.add(lb)
                        session.flush()
                    task.labels.append(lb)
                changed = True
            if changed:
                atualizados += 1
                changes.append({
                    "kind": "updated", "code": f"{project.key}-{wid}",
                    "title": title, "column": col.name, "taskId": task.id,
                })
        else:
            project.task_seq = (project.task_seq or 0) + 1
            task = Task(
                project_id=project.id, column_id=col.id, number=wid, title=title,
                description=f"Importado do Azure #{wid} - {state}", assignee=assignee,
                done_at=_data_conclusao(f) if col.is_done else None,
            )
            session.add(task)
            session.flush()
            if assignee:
                get_or_create_member(session, project.id, assignee)
            for tname in tag_names:
                lb = session.query(Label).filter(Label.name == tname).first()
                if not lb:
                    lb = Label(name=tname)
                    session.add(lb)
                    session.flush()
                task.labels.append(lb)
            criados += 1
            changes.append({
                "kind": "created", "code": f"{project.key}-{wid}",
                "title": title, "column": col.name, "taskId": task.id,
            })
    session.commit()
    return {
        "created": criados, "updated": atualizados, "ignored": ignorados,
        "changes": changes,
    }


def pr_news(session, project, prs: list[dict]) -> list[dict]:
    """PRs ativos que ainda não têm review local (ou mais novos que o review)."""
    from relay.db.models import PrReview

    revisados = {}
    for r in session.query(PrReview).filter(PrReview.project_id == project.id).all():
        if r.pr_number:
            revisados[int(r.pr_number)] = r
    saida = []
    for pr in prs or []:
        if not isinstance(pr, dict):
            continue
        pid = pr.get("pullRequestId")
        if pid is None:
            continue
        local = revisados.get(int(pid))
        if local is not None and (not local.verdict or local.verdict == "DRAFT"):
            continue
        if local is not None:
            # já revisado; só reaparece se criado depois do review
            try:
                criado = datetime.fromisoformat(
                    str(pr.get("creationDate") or "").replace("Z", "+00:00")
                )
                if local.review_date and criado.date() <= local.review_date:
                    continue
            except Exception:  # noqa: BLE001
                continue
        repo = (pr.get("repository") or {}).get("name") or ""
        titulo = (pr.get("title") or "").strip()
        autor = (pr.get("createdBy") or {}).get("displayName") or ""
        saida.append({
            "id": int(pid), "repo": repo, "title": titulo[:200], "author": autor,
            "url": f"{pr.get('url') or ''}",
            "reviewed": local is not None,
        })
    return saida


def _movimentos_para_sugestao(changes: list[dict], project) -> list[dict]:
    """Mudanças de coluna viram sugestões do plano (ex.: entrou em Rework/In Test)."""
    saida = []
    for c in changes:
        if c.get("kind") != "moved":
            continue
        to = (c.get("to") or "").lower()
        # movimento para backlog não pede ação hoje
        if to in ("to do", "todo", "approved", "refinement"):
            continue
        saida.append({
            "key": f"move:{c['code']}",
            "source": "board",
            "code": c["code"],
            "text": c["title"],
            "reason": f"movido: {c.get('from')} → {c.get('to')}",
            "projectId": project.id,
            "projectKey": project.key,
            "time": "",
            "urgent": to in ("rework", "in test", "dev review"),
            "checked": False,
            "taskId": c.get("taskId"),
        })
    return saida


def _prs_para_sugestao(prs: list[dict], project) -> list[dict]:
    saida = []
    for pr in prs:
        titulo = pr["title"] or f"PR #{pr['id']}"
        saida.append({
            "key": f"pr:{pr['repo']}#{pr['id']}",
            "source": "pr",
            "code": f"#{pr['id']}",
            "text": f"Revisar PR {titulo}",
            "reason": "PR já revisado" if pr.get("reviewed") else "PR aberto sem review",
            "projectId": project.id,
            "projectKey": project.key,
            "time": "",
            "urgent": False,
            "checked": False,
            "prUrl": pr.get("url") or "",
        })
    return saida


def refresh_project(session, project, timeout: int = 60) -> dict:
    """Busca novidades no remoto (board + PRs) e aplica/retorna o que mudou."""
    info = parse_board_url(getattr(project, "azure_board_url", "") or "")
    resultado = {
        "ok": False, "configured": bool(info), "org": "", "remoteProject": "",
        "error": "", "sync": None, "prs": [], "suggestions": [],
    }
    if info is None:
        resultado["error"] = "Projeto sem URL de board remoto configurada (boardUrl)."
        return resultado
    org, remoto = info
    resultado["org"], resultado["remoteProject"] = org, remoto
    if not _az_disponivel():
        resultado["error"] = "CLI az não disponível neste ambiente."
        return resultado
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_itens = pool.submit(fetch_work_items, org, remoto, timeout)
            fut_prs = pool.submit(fetch_prs, org, remoto, min(timeout, 45))
            ok_itens, dados_itens = fut_itens.result()
            ok_prs, dados_prs = fut_prs.result()
        erros = []
        sugestoes: list[dict] = []
        if ok_itens and isinstance(dados_itens, list):
            sync = apply_items(session, project, dados_itens)
            resultado["sync"] = sync
            sugestoes.extend(_movimentos_para_sugestao(sync.get("changes") or [], project))
        else:
            erros.append(f"board: {dados_itens}")
        if ok_prs and isinstance(dados_prs, list):
            prs = pr_news(session, project, dados_prs)
            resultado["prs"] = prs
            sugestoes.extend(_prs_para_sugestao(prs, project))
        else:
            erros.append(f"PRs: {dados_prs}")
        resultado["suggestions"] = sugestoes
        resultado["ok"] = ok_itens or ok_prs
        resultado["error"] = "; ".join(erros)
        return resultado
    except Exception as e:  # noqa: BLE001
        session.rollback()
        resultado["error"] = f"falha ao atualizar do remoto: {e}"[:300]
        return resultado
