"""Isolated workers for untrusted compilation, route A (forge) and route B (Anvil).

Mode (environment AMASCA_ISOLATION):
  container  every solc / forge / anvil process runs in a throwaway container
             from an image pinned by digest; it fails if Docker is unusable
  host       host processes (the P1 path). Recorded in every manifest as
             HOST-PROCESS FALLBACK, not isolated
  auto       (default) container when the Docker engine answers and the pinned
             images are present locally, otherwise host

Container policy (all three kinds):
  --read-only root fs, tmpfs /tmp only, --cap-drop ALL, no-new-privileges,
  non-root user 1000, memory / CPU / pids limits, a wall-time limit (coreutils
  `timeout` inside plus a host-side kill), no host home mount, no Docker
  socket, no environment passed through (so no secrets), trusted inputs and
  solc binaries mounted read-only.
Network:
  solc and forge: --network none.
  anvil: alone on a fresh internal network (no route out). A sidecar running
  verification/rpc_proxy.py (a method allowlist) is the only container on
  both that network and a 127.0.0.1-published port.
"""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .toolchain import FOUNDRY_VERSION, ToolchainMissing, solc_linux

MODE_ENV = "AMASCA_ISOLATION"
FOUNDRY_IMAGE = ("ghcr.io/foundry-rs/foundry@sha256:"
                 "0c00cb0bda1ab1b91c9a6bf60f4c76c09c1a8870824b6d4718afbabacf6f9a17")   # tag v1.8.1
PROXY_IMAGE = "python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"  # 3.12-alpine
PROXY_SCRIPT = Path(__file__).resolve().parent / "rpc_proxy.py"
LIMITS = {"memory": "2g", "cpus": "2", "pids": 512, "tmp_mb": 512, "anvil_wall_s": 900}
HOST_LABEL = "HOST-PROCESS FALLBACK: not isolated (no container, no resource or network limits)"

_mode_cache: Optional[str] = None


class SandboxError(RuntimeError):
    """The container runtime failed (an environment failure, never a verdict)."""


def _docker(args: List[str], timeout: float = 60, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, **kw)


def docker_usable() -> Optional[str]:
    """None if the engine answers and both pinned images are present, else why not."""
    try:
        info = _docker(["info", "--format", "{{.ServerVersion}}"], timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"docker CLI unusable: {exc}"
    if info.returncode != 0:
        return "Docker engine not running: " + (info.stderr.strip().splitlines() or ["?"])[-1][:300]
    for image in (FOUNDRY_IMAGE, PROXY_IMAGE):
        if _docker(["image", "inspect", image, "--format", "{{.Id}}"], timeout=20).returncode != 0:
            return f"pinned image {image} not present (docker pull it)"
    return None


def mode() -> str:
    """'container' or 'host' for this process (resolved once)."""
    global _mode_cache
    want = os.environ.get(MODE_ENV, "auto").strip().lower() or "auto"
    if want not in ("auto", "container", "host"):
        raise SandboxError(f"{MODE_ENV} must be auto, container or host, not {want!r}")
    if want == "host":
        return "host"
    if want == "container":
        if _mode_cache != "container":
            why = docker_usable()          # a failure is not cached: the engine may still be starting
            if why:
                raise ToolchainMissing(f"{MODE_ENV}=container but {why}")
            _mode_cache = "container"
        return "container"
    if _mode_cache is None:
        _mode_cache = "container" if docker_usable() is None else "host"
    return _mode_cache


def isolation_record() -> Dict[str, Any]:
    """What isolated this attempt; part of the environment, so of environment_id."""
    if mode() == "host":
        return {"mode": "host-process", "isolated": False, "label": HOST_LABEL}
    return {
        "mode": "container", "isolated": True,
        "label": "container: pinned image, no network for solc/forge, internal network + RPC allowlist proxy for anvil",
        "foundry_image": FOUNDRY_IMAGE, "foundry_version": FOUNDRY_VERSION, "proxy_image": PROXY_IMAGE,
        "limits": dict(LIMITS),
        "policy": ["read-only rootfs", "tmpfs /tmp", "cap-drop ALL", "no-new-privileges", "user 1000:1000",
                   "no host home mount", "no docker socket", "no host environment"],
    }


def _hardening(name: str) -> List[str]:
    return ["--rm", "--name", name, "--read-only", "--tmpfs", f"/tmp:rw,exec,size={LIMITS['tmp_mb']}m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "1000:1000",
            "--memory", LIMITS["memory"], "--memory-swap", LIMITS["memory"], "--cpus", LIMITS["cpus"],
            "--pids-limit", str(LIMITS["pids"]), "--env", "HOME=/tmp", "--workdir", "/tmp"]


def _ro(src: Path, dst: str) -> List[str]:
    return ["--mount", f"type=bind,source={Path(src).resolve()},target={dst},readonly"]


def _name(kind: str) -> str:
    return f"amasca-{kind}-{secrets.token_hex(5)}"


def _kill(name: str) -> None:
    try:
        _docker(["rm", "-f", name], timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def _run_bounded(argv: List[str], name: str, timeout: float, stdin: Optional[str] = None
                 ) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["docker", "run", *(["-i"] if stdin is not None else []), *argv],
                              input=stdin, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(name)
        raise


# ------------------------------------------------------------------ solc
def run_solc(version: str, request_json: str, timeout: float) -> subprocess.CompletedProcess:
    """solc --standard-json in a no-network container; returns the CompletedProcess."""
    name = _name("solc")
    argv = [*_hardening(name), "--network", "none", *_ro(Path(solc_linux(version)), "/opt/solc/solc"),
            "--entrypoint", "timeout", FOUNDRY_IMAGE, str(int(timeout)), "/opt/solc/solc", "--standard-json"]
    return _run_bounded(argv, name, timeout + 30, stdin=request_json)


_SOLC_VERSIONS: dict = {}


def solc_reported_version(version: str) -> str:
    """`solc --version` of the pinned Linux build, measured in the container (cached per process)."""
    if version not in _SOLC_VERSIONS:
        name = _name("solcv")
        argv = [*_hardening(name), "--network", "none", *_ro(Path(solc_linux(version)), "/opt/solc/solc"),
                "--entrypoint", "timeout", FOUNDRY_IMAGE, "60", "/opt/solc/solc", "--version"]
        proc = _run_bounded(argv, name, 120)
        _SOLC_VERSIONS[version] = parse_solc_version(proc.stdout)
    return _SOLC_VERSIONS[version]


def parse_solc_version(text: str) -> str:
    for line in reversed(text.strip().splitlines()):
        if line.startswith("Version:"):
            return line.split(":", 1)[1].strip()
    raise SandboxError(f"solc --version gave no version line: {text.strip()[:200]!r}")


# ------------------------------------------------------------------ forge
def forge_local_config(build_tmp: Optional[Path]) -> str:
    """Machine-local foundry.toml lines (solc path, out, cache) for the current mode."""
    if mode() == "container":
        return '\n# machine-local (added by forge_route.py)\nsolc = "/opt/solc/solc"\nout = "/tmp/out"\ncache_path = "/tmp/cache"\n'
    from .toolchain import solc_bin
    return (f'\n# machine-local (added by forge_route.py)\nsolc = "{Path(solc_bin()).as_posix()}"\n'
            f'out = "{(build_tmp / "out").as_posix()}"\ncache_path = "{(build_tmp / "cache").as_posix()}"\n')


def run_forge(args: List[str], project: Path, timeout: float, solc_version: str) -> subprocess.CompletedProcess:
    """forge <args> --root /work in a no-network container with the project mounted read-only."""
    name = _name("forge")
    argv = [*_hardening(name), "--network", "none", *_ro(project, "/work"),
            *_ro(Path(solc_linux(solc_version)), "/opt/solc/solc"),
            "--entrypoint", "timeout", FOUNDRY_IMAGE, str(int(timeout)), "forge", *args, "--root", "/work"]
    return _run_bounded(argv, name, timeout + 30)


# ------------------------------------------------------------------ anvil
def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class ContainerAnvil:
    """Anvil on an internal network behind the allowlist proxy. Same surface as chain.Anvil."""

    def __init__(self, anvil_args: List[str], allowed_methods: List[str]):
        self.anvil_args = list(anvil_args)
        self.allowed = sorted(allowed_methods)
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        tag = secrets.token_hex(5)
        self.network, self.node, self.proxy = f"amasca-net-{tag}", f"amasca-anvil-{tag}", f"amasca-proxy-{tag}"
        self.argv: List[str] = []
        self.proc = None

    def __enter__(self) -> "ContainerAnvil":
        from .chain import RpcError, _post
        try:
            self._start()
            deadline = time.time() + 60
            while time.time() < deadline:
                try:
                    _post(self.url, "eth_chainId", [])
                    return self
                except OSError:
                    time.sleep(0.2)
            raise RpcError("containerised anvil did not answer within 60s")
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def _start(self) -> None:
        def ok(cp: subprocess.CompletedProcess, what: str) -> None:
            if cp.returncode != 0:
                raise SandboxError(f"{what} failed: {cp.stderr.strip()[:500]}")
        ok(_docker(["network", "create", "--internal", self.network]), "network create")
        # argv as recorded in evidence: the anvil command inside the container
        self.argv = ["anvil", "--port", "8545", "--host", "0.0.0.0", *self.anvil_args]
        ok(_docker(["run", "-d", *_hardening(self.node), "--network", self.network,
                    "--entrypoint", "timeout", FOUNDRY_IMAGE, str(LIMITS["anvil_wall_s"]), *self.argv]),
           "anvil container")
        ok(_docker(["run", "-d", *_hardening(self.proxy),
                    "-p", f"127.0.0.1:{self.port}:8545", *_ro(PROXY_SCRIPT, "/proxy/rpc_proxy.py"),
                    "--entrypoint", "timeout", PROXY_IMAGE, str(LIMITS["anvil_wall_s"]),
                    "python", "-I", "/proxy/rpc_proxy.py", "8545", f"http://{self.node}:8545",
                    ",".join(self.allowed)]), "proxy container")
        ok(_docker(["network", "connect", self.network, self.proxy]), "network connect")

    def __exit__(self, *exc) -> None:
        for name in (self.proxy, self.node):
            _kill(name)
        try:
            _docker(["network", "rm", self.network], timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
