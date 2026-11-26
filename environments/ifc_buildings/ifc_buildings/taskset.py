"""ifc-buildings: questions about real BIM models (IFC files from the IFC-Bench collection), graded by code.

Setup copies the task's model to /workspace/model.ifc inside the agent's sandbox (ifc-buildings-agent image:
python + ifcopenshell). The agent answers inside <answer></answer>; the reward is code-only (grading.py).
`validate()` runs the independent reference solver (reference.py) in the same sandbox and checks that the grader
gives its answer full credit. Splits are by building: no building appears in two splits.
"""

from __future__ import annotations

import json
import os
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import verifiers.v1 as vf

from ifc_buildings.grading import extract_answer, grade
from ifc_buildings.prompts import MODEL_PATH, SYSTEM_PROMPT

IMAGE = "ifc-buildings-agent:0.1"


class IfcData(vf.TaskData):
    project: str
    family: str
    answer_type: Literal["number", "integer", "text_set", "record"]
    key: Any
    meta: dict[str, Any]


class IfcTaskConfig(vf.TaskConfig):
    models_dir: str = os.environ.get("IFC_MODELS_DIR", "data/ifc")
    """Folder holding <project>/arc.ifc, on the evaluator."""


class IfcTask(vf.Task[IfcData, vf.State, IfcTaskConfig]):
    NEEDS_CONTAINER = False
    """verifiers reads this off the class, so it can't follow `use_image`. With the image, the image itself binds the
    task to a container runtime. Without it (use_image=false), the proot runtime gives each rollout its own /workspace."""

    async def setup(self, runtime: vf.Runtime) -> None:
        await runtime.write(MODEL_PATH, (Path(self.config.models_dir) / self.data.project / "arc.ifc").read_bytes())

    async def validate(self, runtime: vf.Runtime) -> bool:
        """Model-free check: the reference solver, run in the sandbox on the staged model, must earn reward 1."""
        task = {"family": self.data.family, "answer_type": self.data.answer_type, "meta": self.data.meta}
        await runtime.write("/tmp/reference.py", files("ifc_buildings").joinpath("reference.py").read_bytes())
        await runtime.write("/tmp/task.json", json.dumps(task).encode())
        result = await runtime.run(["python3", "/tmp/reference.py", MODEL_PATH, "/tmp/task.json"], {})
        if result.exit_code != 0:
            raise RuntimeError(f"reference.py failed: {result.stderr.strip()[-500:]}")
        return grade(f"<answer>{result.stdout.strip()}</answer>", self.data.answer_type, self.data.key) == 1.0

    @vf.metric
    async def answered(self, trace: vf.Trace) -> float:
        return float(extract_answer(trace.last_reply) is not None)

    @vf.reward(weight=1.0)
    async def correct(self, trace: vf.Trace) -> float:
        return grade(trace.last_reply, self.data.answer_type, self.data.key)


class IfcConfig(vf.TasksetConfig):
    split: Literal["train", "dev", "test", "train+dev"] = "dev"
    """"train+dev" is for difficulty screening: everything except the held-out test buildings."""
    families: list[str] = []
    """Optional filter, e.g. ["IF7_door_opening_area"]. Empty keeps every family."""
    use_image: bool = True
    """False for runtimes without container images (Colab: ifc_buildings.runtime.ProotBackend), where the image's
    contents (python3 with ifcopenshell 0.8.4.post1, pandas, numpy) are installed on the machine instead."""
    task: IfcTaskConfig = IfcTaskConfig()


class IfcBuildingsTaskset(vf.Taskset[IfcTask, IfcConfig]):
    def load(self):
        lines = []
        for split in self.config.split.split("+"):
            lines += files("ifc_buildings").joinpath("tasks", f"{split}.jsonl").read_text().splitlines()
        for line in lines:
            row = json.loads(line)
            if self.config.families and row["family"] not in self.config.families:
                continue
            yield IfcTask(
                IfcData(id=row["id"], name=row["id"], prompt=row["question"], system_prompt=SYSTEM_PROMPT,
                        **({"image": IMAGE, "workdir": "/workspace"} if self.config.use_image else {}),
                        project=row["project"], family=row["family"],
                        answer_type=row["answer_type"], key=row["key"], meta=row["meta"]),
                self.config.task,
            )
