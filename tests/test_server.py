import json
import threading
from http.client import HTTPConnection
from pathlib import Path

from shadowcover.backup import BackupStore
from shadowcover.config import Config
from shadowcover.engine import Engine
from shadowcover.mock_ps5 import MockApi, ensure_tree
from shadowcover.server import App, serve


def test_ui_and_host_guard(tmp_path: Path):
    root = ensure_tree(tmp_path / "ps5")
    api = MockApi(root).start()
    engine = Engine(BackupStore(tmp_path / "backup"), api_port=api.port, mock_root=root)
    app = App(engine, Config(tmp_path / "cfg.json"), "127.0.0.1", 0)
    httpd = serve(app)
    port = httpd.server_address[1]
    app.port = port
    app.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/", headers={"Host": f"127.0.0.1:{port}"})
        res = conn.getresponse()
        body = res.read()
        assert res.status == 200
        assert b"ShadowCover" in body

        conn.request("GET", "/games", headers={"Host": "evil.example:80"})
        res = conn.getresponse()
        res.read()
        assert res.status == 403

        conn.request(
            "POST",
            "/apply",
            body=json.dumps({"id": "PPSA01234", "name_all": "X", "confirm": True}),
            headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
        )
        res = conn.getresponse()
        res.read()
        assert res.status == 403

        conn.request("GET", "/games", headers={"Host": f"localhost:{port}"})
        res = conn.getresponse()
        games = json.loads(res.read().decode())
        assert res.status == 200
        assert any(g["title_id"] == "PPSA01234" for g in games)
    finally:
        httpd.shutdown()
        httpd.server_close()
        api.stop()
