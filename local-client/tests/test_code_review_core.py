import hashlib
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from relay.code_review import (
    create_revision,
    create_session,
    detect_risks,
    file_patch_dict,
    list_branches,
    parse_patch,
    resolve_ref,
    serialize_comment,
    serialize_file,
    serialize_question,
    serialize_session,
    session_delta,
    session_detail,
    validate_repo_path,
)
from relay.db.models import (
    Base,
    BoardColumn,
    CodeReviewComment,
    CodeReviewQuestion,
    Project,
    Task,
)


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if check and proc.returncode != 0:
        raise AssertionError(f"git {args} falhou: {proc.stderr}")
    return proc


def _init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init")
    _git(path, "config", "user.email", "dev@example.com")
    _git(path, "config", "user.name", "Dev Teste")
    _git(path, "checkout", "-b", "main")
    (path / "README.md").write_text("# Projeto\n\nlinha 1\nlinha 2\n", encoding="utf-8")
    (path / "src").mkdir()
    (path / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (path / "tests").mkdir()
    (path / "tests" / "old_test.py").write_text("def test_old():\n    assert True\n", encoding="utf-8")
    (path / "old_name.py").write_text(
        "def antiga():\n    return 'valor'\n\n\ndef outra():\n    return 2\n",
        encoding="utf-8",
    )
    _git(path, "add", ".")
    _git(path, "commit", "-m", "inicial")
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    path = _init_repo(tmp_path / "repo")
    _git(path, "checkout", "-b", "feature")
    (path / "src" / "app.py").write_text(
        "def main():\n    return 2\n\n\ndef extra():\n    return 3\n",
        encoding="utf-8",
    )
    (path / "src" / "new_file.py").write_text("VALOR = 42\n", encoding="utf-8")
    (path / "tests" / "old_test.py").unlink()
    _git(path, "mv", "old_name.py", "src/renamed.py")
    (path / "image.bin").write_bytes(b"\x00\x01\x02\x03binary")
    _git(path, "add", "-A")
    _git(path, "commit", "-m", "mudancas feature")
    # Avança a main para exercitar merge-base no modo three vs two.
    _git(path, "checkout", "main")
    (path / "README.md").write_text("# Projeto\n\nlinha 1\nlinha 2\nmain extra\n", encoding="utf-8")
    _git(path, "add", "README.md")
    _git(path, "commit", "-m", "main avanca")
    _git(path, "checkout", "feature")
    return path


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    try:
        yield s
    finally:
        s.close()


def _project(s, key: str = "TESTE") -> Project:
    p = Project(name=f"Projeto {key}", key=key)
    s.add(p)
    s.commit()
    s.refresh(p)
    return p


def test_list_branches_e_resolve_ref(repo: Path):
    info = list_branches(str(repo))
    assert info["repoPath"] == str(repo.resolve())
    assert info["currentBranch"] == "feature"
    names = [b["name"] for b in info["branches"]]
    assert names == sorted(names)
    assert "main" in names and "feature" in names
    assert info["suggestedBase"] == "main"
    current = [b for b in info["branches"] if b["isCurrent"]]
    assert len(current) == 1 and current[0]["name"] == "feature"

    sha = resolve_ref(str(repo), "main")
    assert len(sha) == 40
    assert sha == _git(repo, "rev-parse", "main").stdout.strip()
    # refs avançadas com sintaxe de revisão do git continuam aceitas
    assert resolve_ref(str(repo), "main~1") == _git(repo, "rev-parse", "main~1").stdout.strip()

    with pytest.raises(ValueError):
        resolve_ref(str(repo), "--bad")
    with pytest.raises(ValueError):
        resolve_ref(str(repo), "nao_existe")
    with pytest.raises(ValueError):
        validate_repo_path("relativo")
    with pytest.raises(ValueError):
        validate_repo_path(str(repo.parent))


def test_parse_patch_varios_hunks_e_vazio():
    assert parse_patch("") == {"hunks": [], "newLines": [], "oldLines": []}
    patch = (
        "diff --git a/a.py b/a.py\n"
        "index 111..222 100644\n"
        "--- a/a.py\n"
        "+++ b/a.py\n"
        "@@ -1,3 +1,4 @@\n"
        " linha1\n"
        "-linha2\n"
        "+linha2 nova\n"
        "+linha extra\n"
        " linha3\n"
        "@@ -10,2 +11,2 @@ def f():\n"
        " ctx\n"
        "-velho\n"
        "+novo\n"
        "\\ No newline at end of file\n"
    )
    parsed = parse_patch(patch)
    assert len(parsed["hunks"]) == 2
    h1, h2 = parsed["hunks"]
    assert (h1["oldStart"], h1["oldLines"], h1["newStart"], h1["newLines"]) == (1, 3, 1, 4)
    kinds = [l["kind"] for l in h1["lines"]]
    assert kinds == ["context", "del", "add", "add", "context"]
    assert h1["lines"][1]["oldLine"] == 2 and h1["lines"][1]["newLine"] is None
    assert [l["newLine"] for l in h1["lines"] if l["kind"] == "add"] == [2, 3]
    assert h2["oldStart"] == 10 and h2["newStart"] == 11
    assert h2["lines"][-1]["kind"] == "meta"
    assert parsed["newLines"] == [1, 2, 3, 4, 11, 12]
    assert parsed["oldLines"] == [1, 2, 3, 10, 11]


def test_sessao_branch_three_e_two(db, repo: Path):
    p = _project(db)
    sess = create_session(db, p.id, str(repo), "main", "feature", compare_mode="three")

    assert sess.round_no == 1
    assert sess.target_kind == "branch"
    assert sess.base_sha == resolve_ref(str(repo), "main")
    assert sess.head_sha == resolve_ref(str(repo), "feature")
    assert sess.merge_base_sha == _git(repo, "merge-base", "main", "feature").stdout.strip()

    by_path = {f.path: f for f in sess.files}
    assert by_path["src/new_file.py"].status == "A"
    assert by_path["src/app.py"].status == "M"
    assert by_path["tests/old_test.py"].status == "D"
    assert by_path["image.bin"].is_binary is True
    rename = [f for f in sess.files if f.status == "R"]
    assert len(rename) == 1
    assert rename[0].path == "src/renamed.py"
    assert rename[0].old_path == "old_name.py"
    # Modo three: mudança exclusiva da main não entra no diff.
    assert "README.md" not in by_path
    # Branch não guarda patch_text, apenas hash.
    assert all((f.patch_text or "") == "" for f in sess.files)
    assert all(len(f.patch_hash) == 64 for f in sess.files)

    # file_patch_dict recalcula o patch a partir dos SHAs fixados.
    app_file = by_path["src/app.py"]
    detail = file_patch_dict(db, app_file)
    assert detail["fileId"] == app_file.id
    assert detail["path"] == "src/app.py"
    assert "return 2" in detail["patch"]
    assert len(detail["hunks"]) >= 1
    assert any(l["kind"] == "add" and "return 2" in l["text"] for h in detail["hunks"] for l in h["lines"])

    bin_detail = file_patch_dict(db, by_path["image.bin"])
    assert bin_detail["binary"] is True
    assert bin_detail["patch"] == ""
    assert bin_detail["hunks"] == []
    assert "notice" in bin_detail

    # Modo two usa base_sha (tip da main) e inclui a alteração da main.
    sess_two = create_session(db, p.id, str(repo), "main", "feature", compare_mode="two")
    paths_two = {f.path for f in sess_two.files}
    assert "README.md" in paths_two
    assert sess_two.compare_mode == "two"


def test_worktree_snapshot_e_revisao(db, repo: Path):
    p = _project(db)
    (repo / "src" / "app.py").write_text(
        "def main():\n    return 99\n", encoding="utf-8"
    )
    untracked = repo / "novo_arquivo.txt"
    untracked.write_text("linha a\nlinha b\n", encoding="utf-8")

    sess = create_session(
        db, p.id, str(repo), "main", target_kind="worktree", compare_mode="two",
    )
    assert sess.target_kind == "worktree"
    assert sess.head_ref == ""
    by_path = {f.path: f for f in sess.files}
    assert by_path["src/app.py"].status == "M"
    assert by_path["novo_arquivo.txt"].status == "A"
    assert by_path["novo_arquivo.txt"].additions == 2
    assert by_path["src/app.py"].patch_text
    assert by_path["novo_arquivo.txt"].patch_text
    assert len(sess.head_sha) == 64

    # Snapshot imune à edição posterior do arquivo.
    original_patch = by_path["novo_arquivo.txt"].patch_text
    untracked.write_text("linha a\nlinha b\nlinha c\n", encoding="utf-8")
    detail = file_patch_dict(db, by_path["novo_arquivo.txt"])
    assert detail["patch"] == original_patch
    assert "linha a" in detail["patch"]
    assert "linha c" not in detail["patch"]

    # Nova rodada detecta mudança no worktree (novo head_sha).
    rev = create_revision(db, sess.id)
    assert rev.id != sess.id
    assert rev.round_no == 2
    assert rev.head_sha != sess.head_sha
    old_file = by_path["novo_arquivo.txt"]
    new_file = {f.path: f for f in rev.files}["novo_arquivo.txt"]
    assert new_file.patch_hash != old_file.patch_hash


def test_detect_risks_codigos():
    metas = [
        {"path": "img/logo.png", "status": "M", "additions": 0, "deletions": 0, "is_binary": True},
        {"path": "tests/test_x.py", "status": "D", "additions": 0, "deletions": 10},
        {"path": "src/foo_test.py", "status": "M", "additions": 5, "deletions": 1},
        {"path": "db/migrations/001.sql", "status": "A", "additions": 3, "deletions": 0},
        {"path": "config/.env", "status": "M", "additions": 1, "deletions": 0},
        {"path": "src/config.env", "status": "A", "additions": 1, "deletions": 0},
        {"path": "application-prod.yml", "status": "M", "additions": 2, "deletions": 0},
        {"path": "package-lock.json", "status": "M", "additions": 100, "deletions": 50},
        {"path": "dist/bundle.min.js", "status": "M", "additions": 200, "deletions": 200},
        {"path": "src/outro.py", "status": "R", "old_path": "src/velho.py", "additions": 1, "deletions": 1},
    ]
    risks = detect_risks(metas)
    codes = [r["code"] for r in risks]
    assert codes == [
        "binary",
        "tests_removed",
        "tests_changed",
        "migration_ddl",
        "config_env_secrets",
        "lock_generated",
        "large_diff",
        "deleted_files",
        "renamed_files",
    ]
    for r in risks:
        assert r["severity"] in ("info", "warning", "danger")
        assert r["title"] and r["detail"]
        assert len(r["paths"]) <= 10
    by_code = {r["code"]: r for r in risks}
    assert by_code["tests_removed"]["severity"] == "danger"
    assert by_code["config_env_secrets"]["severity"] == "danger"
    assert by_code["large_diff"]["severity"] == "warning"


def test_create_revision_copia_e_reseta_estado(db, repo: Path):
    p = _project(db)
    parent = create_session(db, p.id, str(repo), "main", "feature", compare_mode="three")
    files = {f.path: f for f in parent.files}

    untouched = files["src/new_file.py"]
    untouched.ignored = True
    untouched.reviewed_by_user = True
    untouched.reviewed_at = untouched.created_at
    untouched.user_opinion = "ok manter"
    untouched.ai_status = "done"
    untouched.ai_lens = "security"
    untouched.ai_verdict = "approve"
    untouched.ai_opinion = "parece bom"
    untouched.ai_summary = "sem problemas"
    untouched.ai_findings_json = '[{"title": "x"}]'
    untouched.ai_suggestions_json = '["sugestao"]'
    untouched.ai_model = "modelo-x"
    untouched.ai_prompt_version = "v1"
    untouched.ai_generated_at = untouched.created_at
    untouched.ai_error = ""

    changed = files["src/app.py"]
    changed.reviewed_by_user = True
    changed.reviewed_at = changed.created_at
    changed.user_opinion = "opinião antiga"
    changed.ai_status = "done"
    changed.ai_verdict = "reject"

    comment = CodeReviewComment(
        session_id=parent.id,
        file_id=untouched.id,
        side="new",
        line=1,
        body="comentário do arquivo inalterado",
        resolved=True,
    )
    db.add(comment)
    db.commit()

    # Novo commit alterando apenas src/app.py.
    (repo / "src" / "app.py").write_text(
        "def main():\n    return 3\n\n\ndef extra():\n    return 4\n",
        encoding="utf-8",
    )
    _git(repo, "add", "src/app.py")
    _git(repo, "commit", "-m", "ajuste feature")

    rev = create_revision(db, parent.id)
    assert rev.parent_session_id == parent.id
    assert rev.round_no == 2
    assert rev.base_sha == parent.base_sha
    assert rev.merge_base_sha == parent.merge_base_sha
    assert rev.head_sha != parent.head_sha
    assert rev.project_id == p.id

    new_files = {f.path: f for f in rev.files}
    new_untouched = new_files["src/new_file.py"]
    assert new_untouched.patch_hash == untouched.patch_hash
    assert new_untouched.ignored is True
    assert new_untouched.reviewed_by_user is True
    assert new_untouched.reviewed_at == untouched.reviewed_at
    assert new_untouched.user_opinion == "ok manter"
    assert new_untouched.ai_status == "done"
    assert new_untouched.ai_lens == "security"
    assert new_untouched.ai_verdict == "approve"
    assert new_untouched.ai_opinion == "parece bom"
    assert new_untouched.ai_summary == "sem problemas"
    assert new_untouched.ai_findings_json == '[{"title": "x"}]'
    assert new_untouched.ai_suggestions_json == '["sugestao"]'
    assert new_untouched.ai_model == "modelo-x"
    assert new_untouched.ai_prompt_version == "v1"
    assert new_untouched.ai_generated_at == untouched.ai_generated_at

    copied_comments = [c for c in rev.comments if c.file_id == new_untouched.id]
    assert len(copied_comments) == 1
    assert copied_comments[0].body == "comentário do arquivo inalterado"
    assert copied_comments[0].line == 1 and copied_comments[0].resolved is True

    new_changed = new_files["src/app.py"]
    assert new_changed.patch_hash != changed.patch_hash
    assert new_changed.ignored is False
    assert new_changed.user_opinion == "opinião antiga"
    assert new_changed.reviewed_by_user is False
    assert new_changed.reviewed_at is None
    assert new_changed.ai_status == "idle"
    assert new_changed.ai_verdict == ""
    assert new_changed.ai_findings_json == "[]"
    assert [c for c in rev.comments if c.file_id == new_changed.id] == []

    delta = session_delta(db, rev)
    assert delta is not None
    assert delta["fromSessionId"] == parent.id
    assert delta["fromRound"] == 1
    assert "src/new_file.py" in delta["unchangedPaths"]
    assert "src/app.py" in delta["changedPaths"]
    assert delta["deltaByPath"]["src/new_file.py"] == "unchanged"
    assert delta["deltaByPath"]["src/app.py"] == "changed"
    # src/new_file.py e src/app.py são os únicos comuns; os demais paths
    # existem nas duas rodadas (renomeado/binário/teste) e entram como unchanged.
    assert "image.bin" in delta["unchangedPaths"]
    assert delta["addedPaths"] == []
    assert delta["removedPaths"] == []
    assert session_delta(db, parent) is None


def test_serializers_e_detalhe(db, repo: Path):
    p = _project(db)
    sess = create_session(db, p.id, str(repo), "main", "feature", compare_mode="three")
    first = sess.files[0]
    first.reviewed_by_user = True
    first.ignored = True
    first.ai_findings_json = '[{"severity": "warning"}]'
    first.ai_suggestions_json = "invalido"
    question = CodeReviewQuestion(
        session_id=sess.id,
        file_id=first.id,
        question="Por que mudou?",
        answer_md="Porque sim.",
        model="modelo",
        include_in_report=True,
    )
    comment = CodeReviewComment(session_id=sess.id, file_id=first.id, side="old", line=2, body="ajuste")
    db.add_all([question, comment])
    db.commit()
    db.refresh(first)

    fs = serialize_file(first)
    assert fs["id"] == first.id and fs["sessionId"] == sess.id
    assert fs["aiFindings"] == [{"severity": "warning"}]
    assert fs["aiSuggestions"] == []
    assert fs["reviewedByUser"] is True and fs["ignored"] is True

    cs = serialize_comment(comment)
    assert cs["fileId"] == first.id and cs["side"] == "old" and cs["line"] == 2
    assert cs["resolved"] is False

    qs = serialize_question(question)
    assert qs["question"] == "Por que mudou?" and qs["includeInReport"] is True

    detail = session_detail(db, sess)
    assert detail["id"] == sess.id
    assert detail["round"] == 1
    assert detail["projectId"] == p.id
    assert detail["compareMode"] == "three"
    assert detail["delta"] is None
    assert detail["fileCount"] == len(sess.files)
    assert detail["reviewedCount"] == 1
    assert detail["ignoredCount"] == 1
    assert len(detail["files"]) == len(sess.files)
    assert isinstance(detail["risks"], list)

    serialized = serialize_session(sess)
    assert "files" not in serialized
    assert serialized["id"] == sess.id


def test_isolamento_e_validacoes(db, repo: Path):
    p1 = _project(db, "AAA")
    p2 = _project(db, "BBB")
    col1 = BoardColumn(project_id=p1.id, name="Fazendo", order=0)
    col2 = BoardColumn(project_id=p2.id, name="Fazendo", order=0)
    db.add_all([col1, col2])
    db.commit()
    db.refresh(col1)
    db.refresh(col2)
    t1 = Task(project_id=p1.id, column_id=col1.id, number=1, title="Tarefa 1", type="FEATURE", priority="MEDIUM")
    t2 = Task(project_id=p2.id, column_id=col2.id, number=1, title="Tarefa 2", type="FEATURE", priority="MEDIUM")
    db.add_all([t1, t2])
    db.commit()
    db.refresh(t1)
    db.refresh(t2)

    with pytest.raises(ValueError, match="Projeto não encontrado"):
        create_session(db, 9999, str(repo), "main", "feature")

    with pytest.raises(ValueError, match="Tarefa vinculada"):
        create_session(db, p1.id, str(repo), "main", "feature", linked_task_id=t2.id)

    sess = create_session(db, p1.id, str(repo), "main", "feature", linked_task_id=t1.id)
    assert sess.linked_task_id == t1.id

    with pytest.raises(ValueError):
        create_session(db, p1.id, str(repo), "main", "feature", compare_mode="quatro")
    with pytest.raises(ValueError):
        create_session(db, p1.id, str(repo), "main", "feature", target_kind="outro")
    with pytest.raises(ValueError):
        create_session(db, p1.id, str(repo), "main", "nao_existe")
    with pytest.raises(ValueError):
        create_session(db, p1.id, str(repo), "main", "feature", parent_session_id=9999)

    # Sessão sem alterações gera erro claro.
    _git(repo, "checkout", "main")
    with pytest.raises(ValueError, match="Nenhuma alteração"):
        create_session(db, p1.id, str(repo), "main", "main")
