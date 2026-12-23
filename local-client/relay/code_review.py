"""Fundação do Code Review assistido.

Responsável por validar repositórios Git, resolver refs, montar sessões de
review (branch ou worktree), parsear diffs unificados, detectar riscos e
serializar os modelos para a API/UI. Toda chamada ao Git é feita via
subprocess sem shell, somente leitura.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from relay.db.models import (
    CodeReviewComment,
    CodeReviewFile,
    CodeReviewQuestion,
    CodeReviewSession,
    Project,
    Task,
    Todo,
)

_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-~^@{}]{0,200}$")
_GIT_TIMEOUT = 60

_BASE_PREFERENCE = ["main", "master", "develop", "integration", "feature/integracao"]

_LOCK_BASENAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Cargo.lock",
    "go.sum",
}


# ---------------------------------------------------------------------------
# Git / validação
# ---------------------------------------------------------------------------

def _run_git(repo: Path, args: list[str], *, timeout: int = _GIT_TIMEOUT, cwd: Path | None = None,
             ok_returncodes: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
    """Executa um comando git sem shell, capturando stdout/stderr."""
    cmd = ["git", "-C", str(repo), *args] if cwd is None else ["git", *args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Git não encontrado no ambiente.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Tempo esgotado ao executar comando Git.") from exc
    if proc.returncode not in ok_returncodes:
        msg = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(msg or f"Comando Git falhou (código {proc.returncode}).")
    return proc


def validate_repo_path(repo_path: str) -> Path:
    """Valida o caminho de um repositório Git e devolve o Path resolvido."""
    if not repo_path or not str(repo_path).strip():
        raise ValueError("Caminho do repositório não informado.")
    raw = str(repo_path).strip()
    expanded = Path(raw).expanduser()
    if not expanded.is_absolute():
        raise ValueError("O caminho do repositório deve ser absoluto.")
    try:
        root = expanded.resolve()
    except OSError as exc:
        raise ValueError("Caminho do repositório inválido.") from exc
    if not root.exists():
        raise ValueError("Caminho do repositório não existe.")
    if not root.is_dir():
        raise ValueError("O caminho do repositório não é um diretório.")
    if not (root / ".git").exists():
        raise ValueError("O diretório informado não é um repositório Git.")
    return root


def resolve_ref(repo_path: str, ref: str) -> str:
    """Valida o nome da ref e devolve o SHA completo do commit apontado."""
    root = validate_repo_path(repo_path)
    if ref is None or not str(ref).strip():
        raise ValueError("Ref não informada.")
    name = str(ref).strip()
    if name.startswith("-") or not _REF_RE.match(name):
        raise ValueError(f"Ref inválida: {name}")
    target = f"{name}^{{commit}}"
    proc = _run_git(
        root,
        ["rev-parse", "--verify", "--end-of-options", target],
        ok_returncodes=(0, 1, 128, 129),
    )
    # Git antigo pode não suportar --end-of-options.
    if proc.returncode != 0 and "unknown option" in (proc.stderr or "").lower():
        proc = _run_git(
            root,
            ["rev-parse", "--verify", target],
            ok_returncodes=(0, 1, 128, 129),
        )
    if proc.returncode != 0:
        raise ValueError(f"Não foi possível resolver a ref: {name}")
    sha = (proc.stdout or "").strip().splitlines()
    if not sha or len(sha[0]) < 7:
        raise ValueError(f"Não foi possível resolver a ref: {name}")
    return sha[0]


def list_branches(repo_path: str) -> dict:
    """Lista as branches locais com SHA e indica a atual e a base sugerida."""
    root = validate_repo_path(repo_path)
    proc = _run_git(
        root,
        ["for-each-ref", "--format=%(refname:short)\t%(objectname)\t%(HEAD)", "refs/heads"],
    )
    branches = []
    for line in (proc.stdout or "").splitlines():
        line = line.rstrip("\r")
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        name, sha, head_mark = parts[0], parts[1], parts[2]
        branches.append({"name": name, "sha": sha, "isCurrent": head_mark.strip() == "*"})
    branches.sort(key=lambda b: b["name"])

    current_branch = ""
    try:
        cur = _run_git(
            root,
            ["rev-parse", "--abbrev-ref", "HEAD"],
            ok_returncodes=(0, 1, 128),
        )
        if cur.returncode == 0:
            value = (cur.stdout or "").strip()
            if value and value != "HEAD":
                current_branch = value
    except RuntimeError:
        current_branch = ""

    names = {b["name"] for b in branches}
    suggested = ""
    for candidate in _BASE_PREFERENCE:
        if candidate in names:
            suggested = candidate
            break

    return {
        "repoPath": str(root),
        "currentBranch": current_branch,
        "branches": branches,
        "suggestedBase": suggested,
    }


# ---------------------------------------------------------------------------
# Parsing de diff
# ---------------------------------------------------------------------------

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")


def parse_patch(patch_text: str) -> dict:
    """Parseia um diff unificado em hunks com linhas numeradas nos dois lados."""
    hunks: list[dict] = []
    new_lines: list[int] = []
    old_lines: list[int] = []
    if not patch_text:
        return {"hunks": hunks, "newLines": new_lines, "oldLines": old_lines}

    lines = patch_text.splitlines()
    i = 0
    total = len(lines)
    while i < total:
        line = lines[i]
        m = _HUNK_RE.match(line)
        if not m:
            i += 1
            continue
        old_start = int(m.group(1))
        old_count = int(m.group(2)) if m.group(2) is not None else 1
        new_start = int(m.group(3))
        new_count = int(m.group(4)) if m.group(4) is not None else 1
        hunk = {
            "header": line,
            "oldStart": old_start,
            "oldLines": old_count,
            "newStart": new_start,
            "newLines": new_count,
            "lines": [],
        }
        cur_old = old_start
        cur_new = new_start
        old_seen = 0
        new_seen = 0
        i += 1
        while i < total:
            raw = lines[i]
            # Fora do consumo esperado, só continua se for continuação técnica
            # ("\ No newline at end of file") ou um novo hunk/arquivo.
            if old_seen >= old_count and new_seen >= new_count:
                if raw.startswith("\\"):
                    hunk["lines"].append({
                        "kind": "meta", "oldLine": None, "newLine": None, "text": raw,
                    })
                    i += 1
                    continue
                break
            if raw.startswith("\\"):
                hunk["lines"].append({
                    "kind": "meta", "oldLine": None, "newLine": None, "text": raw,
                })
                i += 1
                continue
            if raw.startswith("@@"):
                break
            if raw.startswith("diff --git "):
                break
            prefix = raw[:1]
            text = raw[1:] if raw else ""
            if prefix == " ":
                hunk["lines"].append({
                    "kind": "context", "oldLine": cur_old, "newLine": cur_new, "text": text,
                })
                old_lines.append(cur_old)
                new_lines.append(cur_new)
                cur_old += 1
                cur_new += 1
                old_seen += 1
                new_seen += 1
                i += 1
            elif prefix == "+":
                hunk["lines"].append({
                    "kind": "add", "oldLine": None, "newLine": cur_new, "text": text,
                })
                new_lines.append(cur_new)
                cur_new += 1
                new_seen += 1
                i += 1
            elif prefix == "-":
                hunk["lines"].append({
                    "kind": "del", "oldLine": cur_old, "newLine": None, "text": text,
                })
                old_lines.append(cur_old)
                cur_old += 1
                old_seen += 1
                i += 1
            else:
                # Cabeçalho inesperado encerra o hunk.
                break
        hunks.append(hunk)

    return {"hunks": hunks, "newLines": new_lines, "oldLines": old_lines}


# ---------------------------------------------------------------------------
# Patch de arquivo
# ---------------------------------------------------------------------------

def _sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _diff_paths_args(path: str, old_path: str | None = None) -> list[str]:
    args = ["--", path]
    if old_path and old_path != path:
        args.append(old_path)
    return args


def file_patch_dict(s: Session, file: CodeReviewFile) -> dict:
    """Devolve o patch e os hunks parseados de um arquivo da sessão."""
    base = {
        "fileId": file.id,
        "path": file.path,
        "oldPath": file.old_path or "",
        "status": file.status,
        "binary": bool(file.is_binary),
    }
    if file.is_binary:
        return {
            **base,
            "patch": "",
            "hunks": [],
            "notice": "Arquivo binário — diff não exibido.",
        }

    patch_text = file.patch_text or ""
    if not patch_text:
        session = s.get(CodeReviewSession, file.session_id)
        if session is None:
            raise ValueError("Sessão de code review não encontrada.")
        repo = validate_repo_path(session.repo_path)
        if session.target_kind == "branch":
            if session.compare_mode == "two":
                base_sha = session.base_sha
            else:
                base_sha = session.merge_base_sha or session.base_sha
            head_sha = session.head_sha
            args = [
                "--no-pager", "diff", "--no-color", "--unified=3",
                base_sha, head_sha, *_diff_paths_args(file.path, file.old_path),
            ]
            proc = _run_git(repo, args)
            patch_text = proc.stdout or ""
        else:
            # Worktree deveria ter snapshot; fallback recalcula contra a base.
            if session.compare_mode == "two":
                base_sha = session.base_sha
            else:
                base_sha = session.merge_base_sha or session.base_sha
            args = [
                "--no-pager", "diff", "--no-color", "--unified=3",
                base_sha, *_diff_paths_args(file.path, file.old_path),
            ]
            proc = _run_git(repo, args)
            patch_text = proc.stdout or ""

    parsed = parse_patch(patch_text)
    return {
        **base,
        "patch": patch_text,
        "hunks": parsed["hunks"],
    }


# ---------------------------------------------------------------------------
# Detecção de riscos
# ---------------------------------------------------------------------------

def _is_test_path(path: str) -> bool:
    p = (path or "").lower()
    if not p:
        return False
    if "__tests__" in p or "/tests/" in p or p.startswith("tests/"):
        return True
    if "test" in p or "spec" in p:
        return True
    return False


def _is_config_env_secret(path: str) -> bool:
    p = (path or "").lower()
    name = p.rsplit("/", 1)[-1]
    if name == ".env" or name.startswith(".env.") or name.endswith(".env"):
        return True
    if "secret" in p or "credential" in p:
        return True
    if name.endswith(".pem") or name.endswith(".key"):
        return True
    if (name.startswith("application") and (name.endswith(".yml") or name.endswith(".yaml") or name.endswith(".properties"))):
        return True
    if name.startswith("settings") and (name.endswith(".py") or name.endswith(".json")):
        return True
    return False


def _is_migration_ddl(path: str) -> bool:
    p = (path or "").lower()
    if "migration" in p or "ddl" in p or p.endswith(".sql"):
        return True
    return "/migrations/" in p or p.startswith("migrations/")


def _is_lock_generated(path: str) -> bool:
    p = (path or "").lower()
    name = p.rsplit("/", 1)[-1]
    if name in {n.lower() for n in _LOCK_BASENAMES}:
        return True
    if "/dist/" in p or "/build/" in p or p.startswith("dist/") or p.startswith("build/"):
        return True
    if name.endswith(".min.js") or name.endswith(".map"):
        return True
    return False


def detect_risks(files: list[dict]) -> list[dict]:
    """Detecta riscos determinísticos nos metadados dos arquivos do diff."""
    files = files or []
    risks: list[dict] = []

    def add(code: str, severity: str, title: str, detail: str, paths: list[str]) -> None:
        risks.append({
            "code": code,
            "severity": severity,
            "title": title,
            "detail": detail,
            "paths": paths[:10],
        })

    binaries = [f for f in files if f.get("is_binary")]
    if binaries:
        paths = [f.get("path", "") for f in binaries]
        add(
            "binary", "warning", "Arquivos binários alterados",
            f"{len(binaries)} arquivo(s) binário(s) no diff.", paths,
        )

    removed_tests = [f for f in files if (f.get("status") or "").startswith("D") and _is_test_path(f.get("path", ""))]
    if removed_tests:
        paths = [f.get("path", "") for f in removed_tests]
        add(
            "tests_removed", "danger", "Testes removidos",
            f"{len(removed_tests)} arquivo(s) de teste removido(s).", paths,
        )

    changed_tests = [
        f for f in files
        if (f.get("status") or "")[:1] in ("A", "M") and _is_test_path(f.get("path", ""))
    ]
    if changed_tests:
        paths = [f.get("path", "") for f in changed_tests]
        add(
            "tests_changed", "info", "Testes alterados",
            f"{len(changed_tests)} arquivo(s) de teste adicionado(s) ou modificado(s).", paths,
        )

    migrations = [f for f in files if _is_migration_ddl(f.get("path", "")) or _is_migration_ddl(f.get("old_path", ""))]
    if migrations:
        paths = [f.get("path", "") for f in migrations]
        add(
            "migration_ddl", "warning", "Migração ou DDL alterada",
            f"{len(migrations)} arquivo(s) de migração/DDL no diff.", paths,
        )

    configs = [f for f in files if _is_config_env_secret(f.get("path", ""))]
    if configs:
        paths = [f.get("path", "") for f in configs]
        add(
            "config_env_secrets", "danger", "Configuração/segredo alterado",
            f"{len(configs)} arquivo(s) de configuração ou potencial segredo no diff.", paths,
        )

    locks = [f for f in files if _is_lock_generated(f.get("path", ""))]
    if locks:
        paths = [f.get("path", "") for f in locks]
        add(
            "lock_generated", "info", "Lockfile ou arquivo gerado",
            f"{len(locks)} lockfile(s)/arquivo(s) gerado(s) no diff.", paths,
        )

    total_changes = sum(int(f.get("additions") or 0) + int(f.get("deletions") or 0) for f in files)
    if total_changes > 500 or len(files) > 50:
        add(
            "large_diff", "warning", "Diff extenso",
            f"Diff com {len(files)} arquivo(s) e {total_changes} linha(s) alteradas.",
            [f.get("path", "") for f in files][:10],
        )

    deleted = [f for f in files if (f.get("status") or "").startswith("D")]
    if deleted:
        paths = [f.get("path", "") for f in deleted]
        add(
            "deleted_files", "warning", "Arquivos removidos",
            f"{len(deleted)} arquivo(s) removido(s).", paths,
        )

    renamed = [f for f in files if (f.get("status") or "").startswith("R")]
    if renamed:
        paths = [f.get("path", "") for f in renamed]
        add(
            "renamed_files", "info", "Arquivos renomeados",
            f"{len(renamed)} arquivo(s) renomeado(s).", paths,
        )

    return risks


# ---------------------------------------------------------------------------
# Coleta de arquivos do diff
# ---------------------------------------------------------------------------

def _parse_name_status_z(raw: str) -> list[dict]:
    tokens = [t for t in (raw or "").split("\0")]
    out: list[dict] = []
    i = 0
    while i < len(tokens):
        status = tokens[i]
        if not status:
            i += 1
            continue
        code = status[:1]
        if code in ("R", "C"):
            if i + 2 >= len(tokens):
                break
            old_path = tokens[i + 1]
            new_path = tokens[i + 2]
            out.append({"status": status, "old_path": old_path, "path": new_path})
            i += 3
        else:
            if i + 1 >= len(tokens):
                break
            path = tokens[i + 1]
            out.append({"status": status, "old_path": "", "path": path})
            i += 2
    return out


def _parse_numstat_z(raw: str) -> dict[str, dict]:
    tokens = (raw or "").split("\0")
    out: dict[str, dict] = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if not tok:
            i += 1
            continue
        parts = tok.split("\t")
        if len(parts) < 3:
            i += 1
            continue
        add_s, del_s = parts[0], parts[1]
        path = "\t".join(parts[2:])
        if path == "" and i + 2 < len(tokens):
            old_path = tokens[i + 1]
            new_path = tokens[i + 2]
            out[new_path] = {"additions": add_s, "deletions": del_s, "old_path": old_path}
            i += 3
        else:
            out[path] = {"additions": add_s, "deletions": del_s}
            i += 1
    return out


def _numstat_numbers(entry: dict | None) -> tuple[int, int, bool]:
    if not entry:
        return 0, 0, False
    a, d = entry.get("additions"), entry.get("deletions")
    binary = a == "-" or d == "-"
    try:
        add = 0 if a == "-" else int(a)
    except (TypeError, ValueError):
        add = 0
    try:
        dele = 0 if d == "-" else int(d)
    except (TypeError, ValueError):
        dele = 0
    return add, dele, binary


def _count_patch_lines(patch: str) -> tuple[int, int]:
    adds = dels = 0
    for line in (patch or "").splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            adds += 1
        elif line.startswith("-") and not line.startswith("---"):
            dels += 1
    return adds, dels


def _is_binary_content(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            chunk = fh.read(8192)
    except OSError:
        return False
    return b"\x00" in chunk


def _collect_branch_files(repo: Path, base_for_diff: str, head_sha: str) -> list[dict]:
    ns_proc = _run_git(repo, ["diff", "--name-status", "-z", f"{base_for_diff}..{head_sha}"])
    num_proc = _run_git(repo, ["diff", "--numstat", "-z", f"{base_for_diff}..{head_sha}"])
    entries = _parse_name_status_z(ns_proc.stdout or "")
    numstat = _parse_numstat_z(num_proc.stdout or "")
    files: list[dict] = []
    for entry in entries:
        path = entry["path"]
        old_path = entry.get("old_path") or ""
        status = entry["status"]
        stat = numstat.get(path) or (numstat.get(old_path) if old_path else None)
        additions, deletions, binary = _numstat_numbers(stat)
        diff_args = [
            "--no-pager", "diff", "--no-color", "--unified=3",
            f"{base_for_diff}..{head_sha}", *_diff_paths_args(path, old_path),
        ]
        patch_proc = _run_git(repo, diff_args)
        patch = patch_proc.stdout or ""
        if "Binary files " in patch and " differ" in patch:
            binary = True
        files.append({
            "path": path,
            "old_path": old_path,
            "status": status[:1] if status[:1] not in ("R", "C") else status[:1],
            "status_raw": status,
            "additions": additions,
            "deletions": deletions,
            "is_binary": binary,
            "patch": patch,
            "patch_hash": _sha256_text(patch),
            "patch_text": "",
        })
    files.sort(key=lambda f: f["path"])
    return files


def _collect_worktree_files(repo: Path, base_sha: str) -> list[dict]:
    ns_proc = _run_git(repo, ["diff", "--name-status", "-z", base_sha])
    num_proc = _run_git(repo, ["diff", "--numstat", "-z", base_sha])
    entries = _parse_name_status_z(ns_proc.stdout or "")
    numstat = _parse_numstat_z(num_proc.stdout or "")
    files: list[dict] = []
    seen: set[str] = set()
    for entry in entries:
        path = entry["path"]
        old_path = entry.get("old_path") or ""
        status = entry["status"][:1]
        stat = numstat.get(path) or (numstat.get(old_path) if old_path else None)
        additions, deletions, binary = _numstat_numbers(stat)
        diff_args = [
            "--no-pager", "diff", "--no-color", "--unified=3",
            base_sha, *_diff_paths_args(path, old_path),
        ]
        patch_proc = _run_git(repo, diff_args)
        patch = patch_proc.stdout or ""
        if "Binary files " in patch and " differ" in patch:
            binary = True
        files.append({
            "path": path,
            "old_path": old_path,
            "status": status,
            "additions": additions,
            "deletions": deletions,
            "is_binary": binary,
            "patch": patch,
            "patch_hash": _sha256_text(patch),
            "patch_text": patch,
        })
        seen.add(path)

    untracked_proc = _run_git(repo, ["ls-files", "--others", "--exclude-standard", "-z"])
    for path in [p for p in (untracked_proc.stdout or "").split("\0") if p]:
        if path in seen:
            continue
        full = repo / path
        binary = _is_binary_content(full)
        patch = ""
        additions = 0
        if not binary:
            proc = _run_git(
                repo,
                ["diff", "--no-color", "--no-index", "--", "/dev/null", path],
                cwd=repo,
                ok_returncodes=(0, 1),
            )
            patch = proc.stdout or ""
            if "Binary files " in patch and " differ" in patch:
                binary = True
                patch = ""
                additions = 0
            else:
                additions, _dels = _count_patch_lines(patch)
                if additions == 0 and full.is_file():
                    try:
                        additions = len(full.read_text(encoding="utf-8", errors="replace").splitlines())
                    except OSError:
                        additions = 0
        files.append({
            "path": path,
            "old_path": "",
            "status": "A",
            "additions": additions,
            "deletions": 0,
            "is_binary": binary,
            "patch": patch,
            "patch_hash": _sha256_text(patch),
            "patch_text": patch,
        })
        seen.add(path)

    files.sort(key=lambda f: f["path"])
    return files


def _worktree_head_sha(files: list[dict]) -> str:
    payload = "\n".join(
        f"{f['path']}:{f['patch_hash']}" for f in sorted(files, key=lambda x: x["path"])
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Criação de sessão / revisão
# ---------------------------------------------------------------------------

def _validate_links(s: Session, project_id: int, linked_task_id: int | None,
                    linked_todo_id: int | None, parent_session_id: int | None) -> None:
    if linked_task_id is not None:
        task = s.get(Task, int(linked_task_id))
        if task is None or task.project_id != project_id:
            raise ValueError("Tarefa vinculada não pertence ao projeto.")
    if linked_todo_id is not None:
        todo = s.get(Todo, int(linked_todo_id))
        if todo is None:
            raise ValueError("TODO vinculado não encontrado.")
        todo_project = getattr(todo, "project_id", None)
        if hasattr(Todo, "project_id") and todo_project is not None and todo_project != project_id:
            raise ValueError("TODO vinculado não pertence ao projeto.")
    if parent_session_id is not None:
        parent = s.get(CodeReviewSession, int(parent_session_id))
        if parent is None:
            raise ValueError("Sessão pai não encontrada.")
        if parent.project_id != project_id:
            raise ValueError("Sessão pai não pertence ao projeto.")


def _build_session(
    s: Session,
    project_id: int,
    repo_path: str,
    base_ref: str,
    head_ref: str | None,
    compare_mode: str,
    target_kind: str,
    linked_task_id: int | None,
    linked_todo_id: int | None,
    parent_session_id: int | None,
    *,
    base_sha_override: str | None = None,
    merge_base_sha_override: str | None = None,
    round_no_override: int | None = None,
) -> CodeReviewSession:
    project = s.get(Project, project_id)
    if project is None:
        raise ValueError("Projeto não encontrado.")
    if compare_mode not in ("three", "two"):
        raise ValueError("Modo de comparação inválido (use 'three' ou 'two').")
    if target_kind not in ("branch", "worktree"):
        raise ValueError("Tipo de alvo inválido (use 'branch' ou 'worktree').")
    _validate_links(s, project_id, linked_task_id, linked_todo_id, parent_session_id)

    repo = validate_repo_path(repo_path)
    repo_str = str(repo)

    base_ref_str = (base_ref or "").strip()
    head_ref_str = (head_ref or "").strip()

    if target_kind == "branch":
        if not base_ref_str:
            raise ValueError("Ref base não informada.")
        if not head_ref_str:
            raise ValueError("Ref head não informada.")
        if base_sha_override:
            base_sha = base_sha_override
        else:
            base_sha = resolve_ref(repo_str, base_ref_str)
        try:
            head_sha = resolve_ref(repo_str, head_ref_str)
        except ValueError:
            if base_sha_override:
                # Em revisão incremental sem head_ref válido, mantém a base.
                head_sha = base_sha
            else:
                raise
        if merge_base_sha_override:
            merge_base_sha = merge_base_sha_override
        else:
            mb_proc = _run_git(
                repo,
                ["merge-base", base_sha, head_sha],
                ok_returncodes=(0, 1, 128),
            )
            if mb_proc.returncode != 0 or not (mb_proc.stdout or "").strip():
                raise ValueError("Não foi possível calcular o ancestral comum (merge-base).")
            merge_base_sha = (mb_proc.stdout or "").strip().splitlines()[0]
        base_for_diff = merge_base_sha if compare_mode == "three" else base_sha
        collected = _collect_branch_files(repo, base_for_diff, head_sha)
        if not collected:
            raise ValueError("Nenhuma alteração encontrada para revisar.")
        patch_text_stored = ""
    else:
        if not base_ref_str:
            raise ValueError("Ref base não informada.")
        if base_sha_override:
            base_sha = base_sha_override
        else:
            base_sha = resolve_ref(repo_str, base_ref_str)
        merge_base_sha = merge_base_sha_override or base_sha
        head_ref_str = ""
        collected = _collect_worktree_files(repo, base_sha)
        if not collected:
            raise ValueError("Nenhuma alteração encontrada para revisar.")
        head_sha = _worktree_head_sha(collected)
        patch_text_stored = None

    meta_list = [
        {
            "path": f["path"],
            "old_path": f.get("old_path", ""),
            "status": f["status_raw"] if f.get("status_raw") else f["status"],
            "additions": f["additions"],
            "deletions": f["deletions"],
            "is_binary": f["is_binary"],
            "patch": f.get("patch", ""),
        }
        for f in collected
    ]
    risks = detect_risks(meta_list)

    if round_no_override is not None:
        round_no = round_no_override
    elif parent_session_id is not None:
        parent = s.get(CodeReviewSession, int(parent_session_id))
        round_no = (parent.round_no or 1) + 1 if parent else 1
    else:
        round_no = 1

    session = CodeReviewSession(
        project_id=project_id,
        repo_path=repo_str,
        target_kind=target_kind,
        base_ref=base_ref_str,
        head_ref=head_ref_str,
        base_sha=base_sha,
        head_sha=head_sha,
        merge_base_sha=merge_base_sha,
        compare_mode=compare_mode,
        parent_session_id=parent_session_id,
        round_no=round_no,
        linked_task_id=linked_task_id,
        linked_todo_id=linked_todo_id,
        risk_flags_json=json.dumps(risks, ensure_ascii=False),
    )
    s.add(session)
    s.flush()

    for f in collected:
        stored_patch = f.get("patch_text", "") if target_kind == "worktree" else ""
        row = CodeReviewFile(
            session_id=session.id,
            path=f["path"],
            old_path=f.get("old_path", "") or "",
            status=f["status"],
            additions=f["additions"],
            deletions=f["deletions"],
            is_binary=bool(f["is_binary"]),
            patch_hash=f["patch_hash"],
            patch_text=stored_patch,
        )
        s.add(row)
    s.flush()
    return session


def create_session(
    s: Session,
    project_id: int,
    repo_path: str,
    base_ref: str,
    head_ref: str | None = None,
    compare_mode: str = "three",
    target_kind: str = "branch",
    linked_task_id: int | None = None,
    linked_todo_id: int | None = None,
    parent_session_id: int | None = None,
) -> CodeReviewSession:
    """Cria uma sessão de code review a partir de branch ou worktree."""
    session = _build_session(
        s,
        project_id,
        repo_path,
        base_ref,
        head_ref,
        compare_mode,
        target_kind,
        linked_task_id,
        linked_todo_id,
        parent_session_id,
    )
    s.commit()
    s.refresh(session)
    return session


_AI_RESET_FIELDS = {
    "ai_status": "idle",
    "ai_lens": "default",
    "ai_verdict": "",
    "ai_opinion": "",
    "ai_summary": "",
    "ai_findings_json": "[]",
    "ai_suggestions_json": "[]",
    "ai_model": "",
    "ai_prompt_version": "",
    "ai_generated_at": None,
    "ai_error": "",
}
_AI_COPY_FIELDS = [
    "ai_status",
    "ai_lens",
    "ai_verdict",
    "ai_opinion",
    "ai_summary",
    "ai_findings_json",
    "ai_suggestions_json",
    "ai_model",
    "ai_prompt_version",
    "ai_generated_at",
    "ai_error",
]


def create_revision(s: Session, session_id: int) -> CodeReviewSession:
    """Cria nova rodada comparando o estado atual com a mesma base da sessão pai."""
    parent = s.get(CodeReviewSession, session_id)
    if parent is None:
        raise ValueError("Sessão de code review não encontrada.")

    if parent.target_kind == "worktree":
        new_session = _build_session(
            s,
            parent.project_id,
            parent.repo_path,
            parent.base_ref,
            "",
            parent.compare_mode,
            "worktree",
            parent.linked_task_id,
            parent.linked_todo_id,
            parent.id,
            base_sha_override=parent.base_sha,
            merge_base_sha_override=parent.merge_base_sha or parent.base_sha,
        )
    else:
        new_session = _build_session(
            s,
            parent.project_id,
            parent.repo_path,
            parent.base_ref,
            parent.head_ref,
            parent.compare_mode,
            "branch",
            parent.linked_task_id,
            parent.linked_todo_id,
            parent.id,
            base_sha_override=parent.base_sha,
            merge_base_sha_override=parent.merge_base_sha,
        )

    parent_files = {f.path: f for f in parent.files}
    for new_file in list(new_session.files):
        old_file = parent_files.get(new_file.path)
        if old_file is None:
            continue
        new_file.ignored = bool(old_file.ignored)
        new_file.user_opinion = old_file.user_opinion or ""
        if old_file.patch_hash == new_file.patch_hash:
            new_file.reviewed_by_user = bool(old_file.reviewed_by_user)
            new_file.reviewed_at = old_file.reviewed_at
            for field in _AI_COPY_FIELDS:
                setattr(new_file, field, getattr(old_file, field))
            for comment in old_file.session.comments:
                if comment.file_id != old_file.id:
                    continue
                new_comment = CodeReviewComment(
                    session_id=new_session.id,
                    file_id=new_file.id,
                    side=comment.side or "new",
                    line=comment.line,
                    body=comment.body or "",
                    resolved=bool(comment.resolved),
                )
                s.add(new_comment)
        else:
            new_file.reviewed_by_user = False
            new_file.reviewed_at = None
            for field, value in _AI_RESET_FIELDS.items():
                setattr(new_file, field, value)

    new_session.round_no = (parent.round_no or 1) + 1
    s.commit()
    s.refresh(new_session)
    return new_session


# ---------------------------------------------------------------------------
# Delta e serialização
# ---------------------------------------------------------------------------

def session_delta(s: Session, session: CodeReviewSession) -> dict | None:
    """Compara os arquivos da sessão atual com os da sessão pai (rodada anterior)."""
    if not session.parent_session_id:
        return None
    parent = s.get(CodeReviewSession, session.parent_session_id)
    if parent is None:
        return None
    parent_map = {f.path: f for f in parent.files}
    current_map = {f.path: f for f in session.files}

    unchanged: list[str] = []
    changed: list[str] = []
    added: list[str] = []
    removed: list[str] = []
    delta_by_path: dict[str, str] = {}

    for path in sorted(current_map):
        cur = current_map[path]
        old = parent_map.get(path)
        if old is None:
            added.append(path)
            delta_by_path[path] = "added"
        elif old.patch_hash == cur.patch_hash:
            unchanged.append(path)
            delta_by_path[path] = "unchanged"
        else:
            changed.append(path)
            delta_by_path[path] = "changed"
    for path in sorted(parent_map):
        if path not in current_map:
            removed.append(path)

    return {
        "fromSessionId": parent.id,
        "fromRound": parent.round_no,
        "unchangedPaths": unchanged,
        "changedPaths": changed,
        "addedPaths": added,
        "removedPaths": removed,
        "deltaByPath": delta_by_path,
    }


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def _json_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def serialize_file(f: CodeReviewFile) -> dict:
    return {
        "id": f.id,
        "sessionId": f.session_id,
        "path": f.path,
        "oldPath": f.old_path or "",
        "status": f.status,
        "additions": f.additions or 0,
        "deletions": f.deletions or 0,
        "isBinary": bool(f.is_binary),
        "patchHash": f.patch_hash or "",
        "ignored": bool(f.ignored),
        "reviewedByUser": bool(f.reviewed_by_user),
        "reviewedAt": _iso(f.reviewed_at),
        "userOpinion": f.user_opinion or "",
        "aiStatus": f.ai_status or "idle",
        "aiLens": f.ai_lens or "default",
        "aiVerdict": f.ai_verdict or "",
        "aiOpinion": f.ai_opinion or "",
        "aiSummary": f.ai_summary or "",
        "aiFindings": _json_list(f.ai_findings_json),
        "aiSuggestions": _json_list(f.ai_suggestions_json),
        "aiModel": f.ai_model or "",
        "aiPromptVersion": f.ai_prompt_version or "",
        "aiGeneratedAt": _iso(f.ai_generated_at),
        "aiError": f.ai_error or "",
    }


def serialize_comment(c: CodeReviewComment) -> dict:
    return {
        "id": c.id,
        "sessionId": c.session_id,
        "fileId": c.file_id,
        "side": c.side or "new",
        "line": c.line,
        "body": c.body or "",
        "resolved": bool(c.resolved),
        "createdAt": _iso(c.created_at),
        "updatedAt": _iso(c.updated_at),
    }


def serialize_question(q: CodeReviewQuestion) -> dict:
    return {
        "id": q.id,
        "sessionId": q.session_id,
        "fileId": q.file_id,
        "question": q.question or "",
        "answerMd": q.answer_md or "",
        "model": q.model or "",
        "includeInReport": bool(q.include_in_report),
        "createdAt": _iso(q.created_at),
    }


def serialize_session(sess: CodeReviewSession, files=None, delta=None) -> dict:
    data = {
        "id": sess.id,
        "projectId": sess.project_id,
        "repoPath": sess.repo_path or "",
        "targetKind": sess.target_kind or "branch",
        "baseRef": sess.base_ref or "",
        "headRef": sess.head_ref or "",
        "baseSha": sess.base_sha or "",
        "headSha": sess.head_sha or "",
        "mergeBaseSha": sess.merge_base_sha or "",
        "compareMode": sess.compare_mode or "three",
        "parentSessionId": sess.parent_session_id,
        "round": sess.round_no or 1,
        "linkedTaskId": sess.linked_task_id,
        "linkedTodoId": sess.linked_todo_id,
        "risks": _json_list(sess.risk_flags_json),
        "reportMd": sess.report_md or "",
        "shortSummaryMd": sess.short_summary_md or "",
        "reportGeneratedAt": _iso(sess.report_generated_at),
        "reportModel": sess.report_model or "",
        "createdAt": _iso(sess.created_at),
        "updatedAt": _iso(sess.updated_at),
        "delta": delta,
    }
    if files is not None:
        file_list = list(files)
        data["files"] = [serialize_file(f) for f in file_list]
        data["fileCount"] = len(file_list)
        data["reviewedCount"] = sum(1 for f in file_list if f.reviewed_by_user)
        data["ignoredCount"] = sum(1 for f in file_list if f.ignored)
    return data


def session_detail(s: Session, session: CodeReviewSession) -> dict:
    files = sorted(list(session.files), key=lambda f: f.id or 0)
    delta = session_delta(s, session)
    return serialize_session(session, files=files, delta=delta)
