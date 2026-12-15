"""Listagem dos docs de daily do vault (diretório configurado no projeto).

O padrão é o do vault: `YYYY-MM/DD-MM-YYYY - Daily - <tema>.md` (aceita o
legado `MM-YYYY/`); também lista os `generated-daily-DD-MM-AAAA.md`. Arquivos
fora do padrão não entram. Somente leitura e só `.md`, sem sair da raiz.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

_RE_DATA = re.compile(r"^(\d{2})-(\d{2})-(\d{4})\s*-\s*Daily\s*-\s*(.+)\.md$", re.IGNORECASE)
_RE_GEN = re.compile(r"^generated-daily-(\d{2})-(\d{2})-(\d{4})\.md$", re.IGNORECASE)


def _raiz(raiz_txt: str | None) -> Path | None:
    bruto = (raiz_txt or "").strip()
    if not bruto:
        return None
    alvo = Path(bruto).expanduser()
    return alvo if alvo.is_dir() else None


def listar_arquivos(raiz_txt: str | None, limite: int = 400) -> list[dict]:
    raiz = _raiz(raiz_txt)
    if raiz is None:
        return []
    itens: list[dict] = []
    for arq in raiz.rglob("*.md"):
        try:
            rel = arq.relative_to(raiz)
        except ValueError:
            continue
        if any(part.startswith(".") for part in rel.parts):
            continue
        nome = arq.name
        dia = ""
        titulo = ""
        tipo = "daily"
        m = _RE_DATA.match(nome)
        if m:
            try:
                dia = date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
            except ValueError:
                continue
            titulo = m.group(4).strip()
        else:
            g = _RE_GEN.match(nome)
            if not g:
                continue
            try:
                dia = date(int(g.group(3)), int(g.group(2)), int(g.group(1))).isoformat()
            except ValueError:
                continue
            titulo = "Resumo gerado"
            tipo = "generated"
        try:
            info = arq.stat()
        except OSError:
            continue
        itens.append({
            "id": rel.as_posix(),
            "path": rel.as_posix(),
            "absPath": str(arq.resolve()),
            "name": nome,
            "title": titulo,
            "date": dia,
            "type": tipo,
            "size": info.st_size,
            "modified": datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds"),
        })
    itens.sort(key=lambda x: (x["date"] or "", x["modified"]), reverse=True)
    return itens[:limite]


def ler_arquivo(raiz_txt: str | None, rel: str) -> dict | None:
    raiz = _raiz(raiz_txt)
    if raiz is None:
        return None
    base = raiz.resolve()
    try:
        alvo = (base / rel).resolve()
        alvo.relative_to(base)
    except (ValueError, OSError):
        return None
    if not alvo.is_file() or alvo.suffix.lower() != ".md":
        return None
    try:
        conteudo = alvo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return {
        "path": Path(rel).as_posix(),
        "name": alvo.name,
        "content": conteudo[:400_000],
        "size": alvo.stat().st_size,
    }
