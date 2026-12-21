"""Dicas do coach: só fluxo ativo/plano do dia conta; futuro não é 'parado'."""
from datetime import datetime, timedelta

from relay import coach
from relay.db.models import BoardColumn, Project, Task, Todo, get_session


def _setup(session):
    p = Project(name="P", key="P")
    session.add(p)
    session.flush()
    cols = {}
    for ordem, nome in enumerate([
        "To do", "Approved", "Refinement", "Ready for Dev",
        "Doing", "Dev Box", "In Test", "Verified", "Done",
    ]):
        c = BoardColumn(project_id=p.id, name=nome, order=ordem,
                        is_done=(nome == "Done"))
        session.add(c)
        session.flush()
        cols[nome] = c
    def task(titulo, coluna, dias=10):
        t = Task(project_id=p.id, column_id=cols[coluna].id, number=1,
                 title=titulo, updated_at=datetime.utcnow() - timedelta(days=dias))
        session.add(t)
        return t
    task("card ativo doing", "Doing", 1)
    task("card devbox velho", "Dev Box", 10)
    task("card futuro todo", "To do", 20)
    task("card futuro approved", "Approved", 20)
    task("card futuro refinement", "Refinement", 20)
    task("card futuro ready", "Ready for Dev", 20)
    task("card testado verified", "Verified", 20)
    task("card testado accepted", "Verified", 20)
    task("card done", "Done", 20)
    session.commit()
    return p


def test_contexto_separa_fluxo_ativo_de_futuro_e_testados(temp_db):
    s = get_session()
    try:
        _setup(s)
        ctx = coach.build_context(s)
        # ativos: Doing + Dev Box (2), não 9
        assert "Fluxo ativo agora (2 card(s)" in ctx
        assert "card ativo doing" in ctx
        assert "card devbox velho" in ctx
        assert "sem atualização há 3+ dias (1)" in ctx
        # futuro/testados aparecem só como aviso, nunca como parados
        assert "card futuro todo" not in ctx
        assert "card testado verified" not in ctx
        assert "card futuro approved" not in ctx
        # has_strong_signal enxerga o card do Dev Box velho (ativo)
        assert coach.has_strong_signal(s) is True
    finally:
        s.close()


def test_contexto_ignora_futuro_quando_nao_ha_fluxo_ativo(temp_db):
    s = get_session()
    try:
        p = Project(name="Futuro", key="FUT")
        s.add(p)
        s.flush()
        for ordem, nome in enumerate(["To do", "Refinement", "Ready for Dev", "Verified", "Done"]):
            c = BoardColumn(project_id=p.id, name=nome, order=ordem, is_done=(nome == "Done"))
            s.add(c)
            s.flush()
            for i in range(5):
                s.add(Task(project_id=p.id, column_id=c.id, number=i + 1,
                           title=f"{nome} {i}",
                           updated_at=datetime.utcnow() - timedelta(days=30)))
        s.commit()
        ctx = coach.build_context(s)
        assert "Fluxo ativo agora (0 card(s)" in ctx
        assert "nada em execução agora" in ctx
        assert "Nenhum card do fluxo ativo sem atualização" in ctx
        assert "Verified 0" not in ctx and "To do 0" not in ctx
        assert "parados há" not in ctx.lower()
        assert coach.has_strong_signal(s) is False
    finally:
        s.close()


def test_contexto_inclui_todos_de_hoje_e_vencidos_com_texto(temp_db):
    s = get_session()
    try:
        agora = datetime.now()
        s.add(Todo(text="revisar caixa", code="RTD-1234XY", priority_num=1,
                   due_at=agora.replace(hour=23, minute=59, second=0, microsecond=0),
                   notes="origem=manual;semhora=1"))
        s.add(Todo(text="item vencido", code="RTD-5678AB", priority_num=2,
                   due_at=agora - timedelta(days=1), notes="origem=manual"))
        s.commit()
        ctx = coach.build_context(s)
        assert "Plano de hoje — TODOs abertos de hoje (1):" in ctx
        assert "RTD-1234XY · prioridade #1 · sem hora · revisar caixa" in ctx
        assert "TODOs vencidos agora (1):" in ctx
        assert "RTD-5678AB · prioridade #2" in ctx
        assert "item vencido" in ctx
        assert coach.has_strong_signal(s) is True
    finally:
        s.close()


def test_prompt_proibe_limpeza_generica_e_conta_futura():
    sys_prompt = coach._SYSTEM.lower()
    for trecho in ("futuro", "não são 'em andamento' nem 'parados'", "limpeza genérica", "1 item concreto"):
        assert trecho in sys_prompt
