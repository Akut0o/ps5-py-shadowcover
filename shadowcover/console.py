"""Read and write files on a PS5 (FTP) or a local mock tree."""
from __future__ import annotations

import ftplib
import io
import socket
from pathlib import Path

from .paths import normalize_remote


class ConsoleError(Exception):
    pass


class Console:
    def read(self, path: str) -> bytes | None:
        raise NotImplementedError

    def write(self, path: str, data: bytes) -> None:
        raise NotImplementedError

    def exists(self, path: str) -> bool:
        return self.read(path) is not None

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class LocalConsole(Console):
    """Maps PS5 absolute paths onto a directory tree (mock / tests)."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _local(self, path: str) -> Path:
        remote = normalize_remote(path)
        local = (self.root / remote.lstrip("/")).resolve()
        if local != self.root and self.root not in local.parents:
            raise ConsoleError("Path escapes the mock tree")
        return local

    def read(self, path: str) -> bytes | None:
        local = self._local(path)
        if not local.is_file():
            return None
        return local.read_bytes()

    def write(self, path: str, data: bytes) -> None:
        local = self._local(path)
        local.parent.mkdir(parents=True, exist_ok=True)
        tmp = local.with_suffix(local.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(local)


class FtpConsole(Console):
    def __init__(self, host: str, port: int = 2121, timeout: float = 30):
        self.host = host
        self.port = port
        self.timeout = timeout
        self._ftp: ftplib.FTP | None = None

    def connect(self) -> ftplib.FTP:
        if self._ftp is not None:
            return self._ftp
        ftp = ftplib.FTP()
        try:
            ftp.connect(self.host, self.port, timeout=self.timeout)
            ftp.login()
            ftp.set_pasv(True)
        except (OSError, ftplib.Error, socket.error) as e:
            raise ConsoleError(f"FTP connection to {self.host}:{self.port} failed: {e}") from e
        self._ftp = ftp
        return ftp

    def read(self, path: str) -> bytes | None:
        remote = normalize_remote(path)
        ftp = self.connect()
        buf = io.BytesIO()
        try:
            ftp.retrbinary("RETR " + remote, buf.write)
        except ftplib.error_perm as e:
            msg = str(e)
            # 550 = missing file. Other permission errors must not look like "absent".
            if msg.startswith("550"):
                return None
            raise ConsoleError(f"FTP read failed for {remote}: {e}") from e
        except (OSError, ftplib.Error) as e:
            raise ConsoleError(f"FTP read failed for {remote}: {e}") from e
        return buf.getvalue()

    def write(self, path: str, data: bytes) -> None:
        remote = normalize_remote(path)
        ftp = self.connect()
        try:
            ftp.storbinary("STOR " + remote, io.BytesIO(data))
        except (OSError, ftplib.Error) as e:
            raise ConsoleError(f"FTP write failed for {remote}: {e}") from e

    def close(self) -> None:
        if self._ftp is not None:
            try:
                self._ftp.quit()
            except Exception:
                try:
                    self._ftp.close()
                except Exception:
                    pass
            self._ftp = None


def probe_ftp(host: str, port: int = 2121, timeout: float = 3) -> dict:
    """Return FTP reachability and banner without writing anything."""
    ftp = ftplib.FTP()
    try:
        ftp.connect(host, port, timeout=timeout)
        banner = ftp.getwelcome() or ""
        ftp.login()
        ftp.quit()
        return {"ok": True, "banner": banner.strip(), "error": ""}
    except Exception as e:
        try:
            ftp.close()
        except Exception:
            pass
        return {"ok": False, "banner": "", "error": str(e)}
