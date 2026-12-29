import base64
from io import BytesIO
from pathlib import Path

from PIL import Image

from shadowcover.console import LocalConsole
from shadowcover.engine import EngineError


def _png_b64(w=64, h=64):
    buf = BytesIO()
    Image.new("RGB", (w, h), (200, 10, 10)).save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_list_games_uses_title_name(mock_env):
    engine, _, _ = mock_env
    games = engine.games()
    names = {g["title_id"]: g["name"] for g in games}
    assert names["PPSA01234"] == "Sample Quest"
    assert names["CUSA05678"] == "Ridge Racer Demo"


def test_apply_requires_confirm_and_backs_up(mock_env):
    engine, root, tmp = mock_env
    try:
        engine.apply({"id": "PPSA01234", "name_all": "X"})
        assert False
    except EngineError:
        pass
    con = LocalConsole(root)
    before = con.read("/user/appmeta/PPSA01234/param.json")
    result = engine.apply({"id": "PPSA01234", "name_all": "Neuer Titel", "confirm": True})
    assert "OK:" in result["msg"]
    original = engine.backup.read_original("PPSA01234", "/user/appmeta/PPSA01234/param.json")
    assert original == before
    after = con.read("/user/appmeta/PPSA01234/param.json")
    assert "Neuer Titel".encode("utf-8") in after
    # Folder install is updated too
    folder = con.read("/data/games/PPSA01234/sce_sys/param.json")
    assert "Neuer Titel".encode("utf-8") in folder
    # Image-backed game only touches appmeta
    engine.apply({"id": "CUSA05678", "name_all": "Renamed Demo", "confirm": True})
    assert b"Renamed Demo" in con.read("/user/appmeta/CUSA05678/param.json")


def test_restore_original(mock_env):
    engine, root, _ = mock_env
    con = LocalConsole(root)
    before = con.read("/user/appmeta/PPSA09999/param.json")
    engine.apply({"id": "PPSA09999", "name_all": "Temp", "confirm": True})
    engine.restore_original("PPSA09999", True)
    assert con.read("/user/appmeta/PPSA09999/param.json") == before


def test_image_write_and_history(mock_env):
    engine, root, _ = mock_env
    engine.apply({
        "id": "PPSA01234",
        "images": {"icon0.png": _png_b64(300, 300)},
        "confirm": True,
    })
    con = LocalConsole(root)
    icon = con.read("/user/appmeta/PPSA01234/icon0.png")
    img = Image.open(BytesIO(icon))
    assert img.size == (512, 512)
    hist = engine.history("PPSA01234")
    assert hist["original"]
    assert hist["history"]


def test_japanese_title(mock_env):
    engine, root, _ = mock_env
    engine.apply({
        "id": "PPSA01234",
        "titles": {"ja-JP": "新しい冒険"},
        "default_language": "ja-JP",
        "confirm": True,
    })
    raw = LocalConsole(root).read("/user/appmeta/PPSA01234/param.json")
    assert "新しい冒険".encode("utf-8") in raw


def test_csv_roundtrip(mock_env):
    engine, _, _ = mock_env
    csv_text = engine.export_csv()
    assert "PPSA01234" in csv_text
    rows = engine.import_csv("title_id,title_name\nPPSA01234,Batch Name\n../x,Nope\n")
    assert rows == [{"title_id": "PPSA01234", "title_name": "Batch Name", "icon": "", "pic0": "", "pic1": ""}]


def test_backup_zip_import_rejects_traversal(mock_env):
    engine, _, tmp = mock_env
    import zipfile
    from io import BytesIO
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil/param.json", b"{}")
        z.writestr("PPSA01234/original/user/appmeta/PPSA01234/param.json", b'{"titleId":"PPSA01234"}')
    result = engine.backup.import_zip(buf.getvalue())
    assert result["added"] == 1
    assert not (tmp / "evil").exists()
