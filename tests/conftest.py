from pathlib import Path

import pytest

from shadowcover.backup import BackupStore
from shadowcover.engine import Engine
from shadowcover.mock_ps5 import MockApi, ensure_tree


@pytest.fixture
def mock_env(tmp_path: Path):
    root = ensure_tree(tmp_path / "ps5")
    api = MockApi(root).start()
    engine = Engine(
        backup=BackupStore(tmp_path / "backup"),
        host="127.0.0.1",
        api_port=api.port,
        mock_root=root,
    )
    yield engine, root, tmp_path
    api.stop()
