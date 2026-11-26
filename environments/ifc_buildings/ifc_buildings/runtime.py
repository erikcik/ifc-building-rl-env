"""A local runtime for machines without Docker (Google Colab): the subprocess runtime, with each rollout's own folder
mounted at /workspace, and a private /tmp, through proot (user-space bind mounts; no root, no namespaces).

The prompt, the tasks and the reference solver all use /workspace/model.ifc, exactly as in the Docker image, so runs
here are comparable with the earlier screens. Use it with

    [env.agent.runtime]
    type = "custom"
    import_path = "ifc_buildings.runtime.ProotBackend"

Needs the `proot` binary on PATH (apt-get install proot). The agent's `python3` is whatever python3 is first on PATH
when vf-run starts: install ifcopenshell 0.8.4.post1, pandas and numpy into it, as in the Docker image.
"""

from __future__ import annotations

import os
import shutil
from typing import ClassVar

from verifiers.v1.configs.runtime import CustomRuntimeConfig
from verifiers.v1.runtimes.backends.custom import CustomRuntimeInfo
from verifiers.v1.runtimes.backends.subprocess import _UV_INTERPRETERS, _UV_LOCKS, SubprocessBackend
from verifiers.v1.runtimes.base import RuntimeBackend

MOUNT = "/workspace"
TMP = "/tmp"


class ProotConfig(CustomRuntimeConfig):
    proot: str = "proot"
    """The proot binary."""


class ProotBackend(SubprocessBackend):
    config_class: ClassVar[type[CustomRuntimeConfig]] = ProotConfig

    def __init__(self, config: ProotConfig, name: str | None = None) -> None:
        RuntimeBackend.__init__(self, name)
        self.cache.uv_interpreters = _UV_INTERPRETERS
        self.cache.uv_locks = _UV_LOCKS
        self.config = config
        self.info = CustomRuntimeInfo(**config.model_dump())
        self.workdir = None
        self._children = []
        if shutil.which(getattr(config, "proot", "proot")) is None:
            raise RuntimeError("ProotBackend needs the proot binary (apt-get install -y proot)")

    async def start(self) -> None:
        await super().start()
        (self.workdir / ".tmp").mkdir()

    def _wrap(self, argv: list[str]) -> list[str]:
        return [getattr(self.config, "proot", "proot"), "-b", f"{self.workdir}:{MOUNT}",
                "-b", f"{self.workdir}/.tmp:{TMP}", "-w", MOUNT, *argv]

    @staticmethod
    def _local(path: str) -> str:
        """Map a sandbox path to the host: /workspace/x -> <rollout>/x, /tmp/x -> <rollout>/.tmp/x. Relative paths are
        already inside the rollout folder; any other absolute path is a host path (the harness's own scripts)."""
        if path == MOUNT or path.startswith(MOUNT + "/"):
            return path[len(MOUNT):].lstrip("/") or "."
        if path == TMP or path.startswith(TMP + "/"):
            return os.path.join(".tmp", path[len(TMP):].lstrip("/"))
        return path

    async def run(self, runtime, argv, env):
        return await super().run(runtime, self._wrap(list(argv)), env)

    async def exec(self, runtime, argv, env):
        return await super().exec(runtime, self._wrap(list(argv)), env)

    async def read(self, runtime, path, max_bytes=None):
        return await super().read(runtime, self._local(path), max_bytes)

    async def write(self, runtime, path, data):
        return await super().write(runtime, self._local(path), data)
