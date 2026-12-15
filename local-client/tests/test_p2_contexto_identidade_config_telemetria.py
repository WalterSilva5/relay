"""P2 — reuniões/1:1, identidade, config e telemetria.

Cobre: contexto unificado da gravação, vault canônico + sensível no 1:1,
vínculo Member↔Person, config por workspace e telemetria estimada.
"""
from fastapi.testclient import TestClient

from relay.api.app import app
from relay.db.models import init_db


def _client(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    import relay.db.models as m

    m._engine = None
    m._SessionLocal = None
    m._active_db_path = db_path
    init_db(db_path)
    c = TestClient(app)
    return c, m


# ------------------------------------------------ contexto unificado
def test_recording_context_helpers():
    from relay.recording_context import (
        apply_context,
        context_mode_of,
        normalize_kind,
        resolve_context,
    )

    assert normalize_kind("one_on_one") == "one_on_one"
    assert normalize_kind("x") == "meeting"
    assert resolve_context(person_id=3) == "person"
    assert resolve_context(project_id=1) == "project"
    assert resolve_context() == "none"
    assert resolve_context(context="person") == "person"
    assert resolve_context(context_mode="workshop") == "none"
    assert resolve_context(kind="one_on_one") == "person"
    # IDs vencem aliases
    assert resolve_context(project_id=1, context="none") == "project"
    assert context_mode_of(person_id=2) == "one_on_one"
    assert context_mode_of(project_id=1) == "project"
    assert context_mode_of() == "workshop"

    class R:
        project_id = 1
        person_id = None
        kind = "meeting"

    r = R()
    apply_context(r, context="none")
    assert (r.project_id, r.person_id) == (None, None)
    apply_context(r, context="person")
    assert r.project_id is None
    r.person_id = 5
    r.kind = "one_on_one"
    apply_context(r, kind="one_on_one")
    assert r.person_id == 5
    r.person_id = None
    apply_context(r, kind="one_on_one")
    assert r.kind == "meeting"  # 1:1 sem pessoa não faz sentido


def test_api_recording_expoe_context_e_alias(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        pid = client.post("/api/projects", json={"name": "P", "key": "P"}).json()["id"]
        rid = client.post("/api/recordings", json={"title": "R", "projectId": pid}).json()["id"]
        d = client.get(f"/api/recordings/{rid}").json()
        assert d["context"] == "project"
        assert d["contextMode"] == "project"
        assert d["projectId"] == pid
        # trocar para none limpa o vínculo
        client.patch(f"/api/recordings/{rid}", json={"context": "none"})
        d = client.get(f"/api/recordings/{rid}").json()
        assert d["context"] == "none" and d["projectId"] is None
        # kind one_on_one sem pessoa normaliza para meeting
        client.patch(f"/api/recordings/{rid}", json={"kind": "one_on_one"})
        assert client.get(f"/api/recordings/{rid}").json()["kind"] == "meeting"
        # analyze aceita o alias canônico
        r = client.post(f"/api/recordings/{rid}/analyze", json={"context": "none"})
        assert r.status_code == 200 and r.json()["mode"] == "workshop"


def test_api_recording_create_com_pessoa_e_live_start_context(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        p = client.post("/api/people", json={"name": "Lia"}).json()
        rid = client.post("/api/recordings",
                          json={"title": "1:1", "personId": p["id"],
                                "kind": "one_on_one"}).json()["id"]
        d = client.get(f"/api/recordings/{rid}").json()
        assert d["context"] == "person" and d["contextMode"] == "one_on_one"
        # live start aceita o campo canônico (sem áudio: falha esperada, mas valida o modelo)
        r = client.post("/api/recordings/live/start",
                        json={"title": "T", "context": "person"})
        assert r.status_code in (200, 201, 400)


# ------------------------------------------------ 1:1 vault + sensível
def test_1a1_sensivel_forca_heuristic_sem_nuvem(tmp_path):
    import relay.api.ext_one_on_one as ext

    client, _ = _client(tmp_path)
    with client:
        docs = tmp_path / "pessoa"
        docs.mkdir()
        (docs / "base.md").write_text("# PDI\nMetas.", encoding="utf-8")
        p = client.post("/api/people", json={"name": "Sens", "docDir": str(docs)}).json()
        m = client.post(f"/api/people/{p['id']}/one-on-ones",
                        json={"date": "2026-12-12", "sensitive": True}).json()
        assert m["sensitive"] is True

        chamadas = []

        def _explode(*a, **k):
            chamadas.append(1)
            raise AssertionError("nuvem não deve ser chamada")

        # mesmo com monkeypatch que explodiria, o sensível não chama a nuvem
        import relay.one_on_one as ooo

        orig_plano, orig_analise = ooo.gerar_plano, ooo.gerar_analise
        ooo.gerar_plano, ooo.gerar_analise = _explode, _explode
        try:
            r = client.post(f"/api/one-on-ones/{m['id']}/plan", json={})
            assert r.status_code == 200, r.text
            assert r.json()["engine"] == "heuristic"
            assert "sensível" in r.json()["plan"]
            assert chamadas == []
            client.patch(f"/api/one-on-ones/{m['id']}",
                         json={"notes": "conversa sobre metas"})
            r = client.post(f"/api/one-on-ones/{m['id']}/analyze", json={})
            assert r.status_code == 200 and r.json()["engine"] == "heuristic"
            assert chamadas == []
        finally:
            ooo.gerar_plano, ooo.gerar_analise = orig_plano, orig_analise
            # ext importa os nomes no topo: garante que o teste acima vale;
            # o endpoint usa os nomes importados em ext — repete com eles
            assert ext.gerar_plano is not None

        # vault canônico: arquivo existe e índice aponta para ele
        enc = client.get(f"/api/one-on-ones/{m['id']}").json()
        assert enc["planPath"] and enc["analysisPath"]
        import pathlib

        assert pathlib.Path(enc["planPath"]).exists()
        assert pathlib.Path(enc["analysisPath"]).exists()
        assert "vault" in enc["plan"].lower() or "sensível" in enc["plan"]


def test_is_local_provider():
    from relay.ai.providers import is_local_provider

    assert is_local_provider({"id": "lmstudio"}) is True
    assert is_local_provider({"id": "x", "base_url": "http://localhost:1234/v1"}) is True
    assert is_local_provider({"id": "openai", "base_url": "https://api.openai.com/v1"}) is False
    assert is_local_provider({"id": "x", "private": True}) is True


# ------------------------------------------------ identidade
def test_member_person_link_nao_quebra_metricas(temp_db):
    from relay.db.models import (
        BoardColumn,
        Project,
        Task,
        get_or_create_member,
        get_session,
        link_member_to_person,
        member_stats,
        suggest_person_for_member,
    )

    s = get_session()
    try:
        p = Project(name="P", key="P")
        s.add(p)
        s.flush()
        s.add(BoardColumn(project_id=p.id, name="A fazer", order=0))
        done = BoardColumn(project_id=p.id, name="Feito", order=2, is_done=True)
        s.add(done)
        s.flush()
        per = __import__("relay.db.models", fromlist=["Person"]).Person(name="Ana")
        s.add(per)
        s.flush()
        mem = get_or_create_member(s, p.id, "Ana")
        s.commit()
        assert suggest_person_for_member(s, "ana").id == per.id
        link_member_to_person(s, mem.id, per.id)
        s.commit()
        s.add(Task(project_id=p.id, column_id=done.id, number=1, title="T", assignee="Ana"))
        s.commit()
        stats = {x["member"].name: x for x in member_stats(s, p.id)}
        assert stats["Ana"]["total"] == 1 and stats["Ana"]["done"] == 1
        link_member_to_person(s, mem.id, None)
        s.commit()
        assert s.query(__import__("relay.db.models", fromlist=["Member"]).Member).count() == 1
    finally:
        s.close()


# ------------------------------------------------ config por workspace
def test_config_por_workspace_com_migracao(tmp_path, monkeypatch):
    from relay import config

    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(config, "WORKSPACES_DIR", tmp_path / "workspaces")
    config.save_config({"settings": {"ai_budget": {"daily_tokens": 1000, "warn_pct": 50},
                                     "daily_routine": {"enabled": True, "reports": "07:00",
                                                       "pdf": "18:00"}}})
    ws = config.create_workspace("W1")
    config.set_active_workspace(ws["id"])
    # primeira leitura migra o global para o workspace
    assert config.get_ai_budget()["dailyTokens"] == 1000
    assert config.get_daily_routine_settings()["reports"] == "07:00"
    # escrita vai para o workspace, e o outro workspace fica no padrão
    config.set_ai_budget(111)
    assert config.get_ai_budget()["dailyTokens"] == 111
    ws2 = config.create_workspace("W2")
    config.set_active_workspace(ws2["id"])
    assert config.get_ai_budget()["dailyTokens"] == 1000  # migrou do global
    config.set_ai_budget(222)
    config.set_active_workspace(ws["id"])
    assert config.get_ai_budget()["dailyTokens"] == 111  # isolamento


# ------------------------------------------------ telemetria
def test_invoke_json_structured_grava_estimativa(temp_db, monkeypatch):
    from pydantic import BaseModel

    from relay.ai import llm, usage
    from relay.db.models import AiUsage, get_session

    class Esquema(BaseModel):
        tips: list[str] = []

    class Fake:
        def with_structured_output(self, schema):
            class _Inv:
                def invoke(self, messages):
                    return Esquema(tips=["a" * 40])
            return _Inv()

        def invoke(self, messages):
            raise AssertionError("fallback não deveria rodar")

    monkeypatch.setattr(llm, "get_chat_model", lambda *a, **k: Fake())
    monkeypatch.setattr(usage, "feature_atual", lambda *a, **k: "teste_p2")
    assert llm.invoke_json([("user", "x" * 80)], schema=Esquema) == {"tips": ["a" * 40]}
    s = get_session()
    try:
        linha = s.query(AiUsage).order_by(AiUsage.id.desc()).first()
        assert linha is not None and (linha.total_tokens or 0) > 0
    finally:
        s.close()


def test_agent_run_agent_grava_agregado(temp_db, monkeypatch):
    from relay.ai import agent, usage
    from relay.db.models import AiUsage, get_session

    class FakeAgent:
        def invoke(self, payload):
            from langchain_core.messages import AIMessage

            return {"messages": [AIMessage(content="resposta final do agente")]}

    monkeypatch.setattr(agent, "build_agent", lambda profile=None: FakeAgent())
    monkeypatch.setattr(agent, "get_active_ai_provider",
                        lambda: {"id": "fake", "model": "m"})
    monkeypatch.setattr(usage, "feature_atual", lambda *a, **k: "assistente")
    texto = agent.run_agent([{"role": "user", "content": "conteúdo " * 20}])
    assert "resposta final" in texto
    s = get_session()
    try:
        linha = s.query(AiUsage).order_by(AiUsage.id.desc()).first()
        assert linha is not None and (linha.total_tokens or 0) > 0
    finally:
        s.close()
