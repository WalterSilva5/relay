"""Mount do SPA no modo empacotado (PyInstaller: webui-dist ao lado do binário)."""
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_monta_webui_empacotada(tmp_path, monkeypatch):
    import relay.api.app as appmod

    exe = tmp_path / "relay-server"
    exe.write_bytes(b"x")
    (tmp_path / "webui-dist").mkdir()
    (tmp_path / "webui-dist" / "index.html").write_text("<html>FROZEN</html>", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)
    sub = FastAPI()
    appmod._mount_webui(sub)
    c = TestClient(sub, raise_server_exceptions=False)
    assert c.get("/").text == "<html>FROZEN</html>"
    assert c.get("/api/nao-existe").status_code == 404


def test_base_dir_dev_aponta_para_local_client(monkeypatch):
    import relay.api.app as appmod

    monkeypatch.delattr(sys, "frozen", raising=False)
    base = appmod._base_dir()
    assert base.name == "local-client"


def test_html_sem_cache_e_head_suportado(tmp_path, monkeypatch):
    """HTML nunca é cacheado e HEAD funciona — o 405 de HEAD no catch-all
    escondia o verdadeiro sintoma (POST para rota removida = 405)."""
    import relay.api.app as appmod

    exe = tmp_path / "relay-server"
    exe.write_bytes(b"x")
    dist = tmp_path / "webui-dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>APP</html>", encoding="utf-8")
    (dist / "sw.js").write_text("// sw", encoding="utf-8")
    (dist / "assets" / "index-abc123.js").write_text("// js", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)

    sub = FastAPI()
    appmod._mount_webui(sub)
    c = TestClient(sub, raise_server_exceptions=False)

    assert c.head("/").status_code == 200
    assert "no-store" in c.get("/").headers.get("cache-control", "")
    assert "no-store" in c.get("/sw.js").headers.get("cache-control", "")
    # Asset com hash pode ser cacheado para sempre.
    assert "immutable" in c.get("/assets/index-abc123.js").headers.get("cache-control", "")

    # Rota de API inexistente continua 404, nunca HTML.
    assert c.get("/api/nao-existe").status_code == 404
    assert c.post("/api/rota-que-nao-existe").status_code in (404, 405)


def test_nao_serve_arquivo_fora_da_ui(tmp_path, monkeypatch):
    """Patch traversal: full_path vem da URL e não pode escapar da pasta do build."""
    import relay.api.app as appmod

    exe = tmp_path / "relay-server"
    exe.write_bytes(b"x")
    dist = tmp_path / "webui-dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>APP</html>", encoding="utf-8")
    segredo = tmp_path / "segredo.txt"
    segredo.write_text("NAO-PODE-VAZAR", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)

    sub = FastAPI()
    appmod._mount_webui(sub)
    c = TestClient(sub, raise_server_exceptions=False)

    r = c.get("/%2e%2e/segredo.txt")
    assert "NAO-PODE-VAZAR" not in r.text

