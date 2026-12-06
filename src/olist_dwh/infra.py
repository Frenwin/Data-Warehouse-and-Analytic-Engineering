"""Docker Desktop + docker compose helpers (dipanggil dari notebook 00 dan 09)."""
from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import psycopg

from .config import PG, ROOT

DOCKER_DESKTOP = Path(r"C:\Program Files\Docker\Docker\Docker Desktop.exe")


def _run(cmd: list[str], check: bool = False, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, check=check)


def docker_running() -> bool:
    if not shutil.which("docker"):
        raise RuntimeError("docker CLI tidak ditemukan di PATH")
    return _run(["docker", "info", "--format", "{{.ServerVersion}}"]).returncode == 0


def ensure_docker(timeout_s: int = 240) -> str:
    """Nyalakan Docker Desktop (Windows) kalau daemon belum jalan, lalu tunggu sampai siap."""
    if docker_running():
        return _run(["docker", "info", "--format", "{{.ServerVersion}}"]).stdout.strip()
    if not DOCKER_DESKTOP.exists():
        raise RuntimeError("Docker daemon mati dan Docker Desktop.exe tidak ditemukan — nyalakan manual.")
    print("Docker daemon belum jalan → membuka Docker Desktop ...")
    subprocess.Popen([str(DOCKER_DESKTOP)], creationflags=0x00000008)  # DETACHED_PROCESS
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if docker_running():
            print(f"Docker siap setelah {time.time() - t0:.0f}s")
            return _run(["docker", "info", "--format", "{{.ServerVersion}}"]).stdout.strip()
        time.sleep(5)
    raise TimeoutError("Docker Desktop tidak siap dalam batas waktu")


def compose(*args: str, timeout: int = 900) -> str:
    res = _run(["docker", "compose", *args], timeout=timeout)
    out = (res.stdout + res.stderr).strip()
    if res.returncode != 0:
        raise RuntimeError(f"docker compose {' '.join(args)} gagal:\n{out}")
    return out


def wait_for_postgres(timeout_s: int = 120) -> str:
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout_s:
        try:
            with psycopg.connect(**PG, connect_timeout=3) as conn:
                return conn.execute("select version()").fetchone()[0]
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2)
    raise TimeoutError(f"PostgreSQL tidak bisa diakses: {last}")


def container_status() -> str:
    return compose("ps", "--format", "table {{.Name}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}")
