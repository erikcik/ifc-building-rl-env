"""swiss-dwellings: questions about real apartment floor plans (Swiss Dwellings v3, CC BY 4.0).

Each task names one building site. Setup writes that site's elements to /workspace/site.csv inside the agent's
sandbox; the agent inspects it with Python (pandas + shapely are in the image) through its harness's shell, and
answers inside <answer></answer>. The reward is code-only (see grading.py). `validate` runs the independent
reference solver inside the same sandbox and checks that the grader gives its answer full credit.
"""

from __future__ import annotations

import json
import os
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import verifiers.v1 as vf

from swiss_dwellings.grading import extract_answer, grade
from swiss_dwellings.prompts import SITE_PATH, SYSTEM_PROMPT, SYSTEM_PROMPT_V2

IMAGE = "swiss-dwellings-agent:0.1"
REFERENCE = files("swiss_dwellings").joinpath("reference.py").read_bytes()


class SwissData(vf.TaskData):
    site_id: int
    family: str
    answer_type: Literal["number", "integer", "id_list", "text"]
    key: Any
    meta: dict[str, Any]
    split: str


class SwissTaskConfig(vf.TaskConfig):
    sites_dir: str = os.environ.get("SWISS_SITES_DIR", "data/sites")
    """Folder holding site_<id>.csv files, on the evaluator."""


class SwissTask(vf.Task[SwissData, vf.State, SwissTaskConfig]):
    NEEDS_CONTAINER = True

    def _site_bytes(self) -> bytes:
        return (Path(self.config.sites_dir) / f"site_{self.data.site_id}.csv").read_bytes()

    async def setup(self, runtime: vf.Runtime) -> None:
        await runtime.write(SITE_PATH, self._site_bytes())

    @vf.metric
    async def answered(self, trace: vf.Trace) -> float:
        return float(extract_answer(trace.last_reply) is not None)

    @vf.reward(weight=1.0)
    async def correct(self, trace: vf.Trace) -> float:
        return grade(trace.last_reply, self.data.answer_type, self.data.key)

    async def validate(self, runtime: vf.Runtime) -> bool:
        """Model-free check: the reference solver, run in the sandbox on the staged file, must earn reward 1."""
        task = {"family": self.data.family, "answer_type": self.data.answer_type, "meta": self.data.meta}
        await runtime.write("/tmp/reference.py", REFERENCE)
        await runtime.write("/tmp/task.json", json.dumps(task).encode())
        result = await runtime.run(["python3", "/tmp/reference.py", SITE_PATH, "/tmp/task.json"], {})
        if result.exit_code != 0:
            raise RuntimeError(f"reference.py failed: {result.stderr.strip()[-500:]}")
        return grade(f"<answer>{result.stdout.strip()}</answer>", self.data.answer_type, self.data.key) == 1.0


class SwissConfig(vf.TasksetConfig):
    split: Literal["train", "dev", "test"] = "dev"
    variant: Literal["v1", "v2"] = "v1"
    """v1: the validated families F1-F6. v2: the harder prototype families (tasks_v2/, extra conventions)."""
    families: list[str] = []
    """Optional filter, e.g. ["F1_area_sum"]. Empty keeps every family."""
    task: SwissTaskConfig = SwissTaskConfig()


class SwissDwellingsTaskset(vf.Taskset[SwissTask, SwissConfig]):
    def load(self):
        folder = "tasks" if self.config.variant == "v1" else "tasks_v2"
        path = files("swiss_dwellings").joinpath(folder, f"{self.config.split}.jsonl")
        system_prompt = SYSTEM_PROMPT if self.config.variant == "v1" else SYSTEM_PROMPT_V2
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if self.config.families and row["family"] not in self.config.families:
                continue
            yield SwissTask(
                SwissData(
                    id=row["id"],
                    name=row["id"],
                    prompt=row["question"],
                    system_prompt=system_prompt,
                    image=IMAGE,
                    workdir="/workspace",
                    site_id=row["site_id"],
                    family=row["family"],
                    answer_type=row["answer_type"],
                    key=row["key"],
                    meta=row["meta"],
                    split=self.config.split,
                ),
                self.config.task,
            )
