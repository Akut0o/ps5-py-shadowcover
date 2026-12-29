import pytest

from shadowcover.paths import is_managed_file, normalize_remote, valid_title_id


def test_title_ids():
    assert valid_title_id("PPSA01234")
    assert valid_title_id("CUSA05678")
    assert not valid_title_id("../etc")
    assert not valid_title_id("PPSA01234/../x")
    assert not valid_title_id("")


def test_normalize_rejects_traversal():
    assert normalize_remote("/user/appmeta/PPSA01234/param.json") == "/user/appmeta/PPSA01234/param.json"
    with pytest.raises(ValueError):
        normalize_remote("/user/appmeta/../../etc/passwd")
    with pytest.raises(ValueError):
        normalize_remote("user\\appmeta\\x")


def test_managed_files():
    assert is_managed_file("/user/appmeta/PPSA01234/icon0.png", "PPSA01234")
    assert is_managed_file("/data/games/PPSA01234/sce_sys/param.json", "PPSA01234")
    assert not is_managed_file("/user/appmeta/PPSA01234/eboot.bin", "PPSA01234")
    assert not is_managed_file("/user/appmeta/CUSA00000/param.json", "PPSA01234")
