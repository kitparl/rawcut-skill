"""Project state machine, event log and version registry (approvals are protected)."""
from __future__ import annotations

import os
import stat
from pathlib import Path

from .errors import E_PROTECTED, E_STATE, StudioError
from .jsonio import append_jsonl, now_iso, read_json, read_jsonl, write_json

STAGES = ["DISCOVER", "INTAKE", "INVENTORY", "ANALYZE", "CREATIVE_PLAN", "EDIT_PLAN", "ASSEMBLE",
          "MOTION_AUDIO_COLOR", "PREVIEW_RENDER", "REVIEW", "REVISE", "FINAL_RENDER", "FINAL_QC", "DELIVER", "LEARN"]
STATUSES = {"pending", "running", "complete", "failed", "blocked", "needs_approval", "partial", "cancelled", "skipped"}
FLAGS = ("technical_pass", "creative_reviewed", "user_approved", "delivered")

NEXT_HINT = {
    "DISCOVER": "studio.py doctor",
    "INTAKE": "studio.py intake --project {p}   (then edit intake.yaml / write the creative brief)",
    "INVENTORY": "studio.py ingest --project {p}",
    "ANALYZE": "studio.py analyze --project {p} [--transcribe]",
    "CREATIVE_PLAN": "write 04_OUTPUT/{p}/Reports/creative_plan.md (see workflows/creative-direction.md)",
    "EDIT_PLAN": "write the edit plan YAML (templates/plans/plan_template.yaml), then studio.py build --project {p} --plan <file>",
    "ASSEMBLE": "studio.py build --project {p} --plan <file>",
    "MOTION_AUDIO_COLOR": "studio.py build (graphics/audio/grade are part of the plan)",
    "PREVIEW_RENDER": "studio.py render --project {p} --preview",
    "REVIEW": "studio.py review --project {p}   (then look at the review images and record scores)",
    "REVISE": "studio.py revise --project {p} --from <N> --instruction '...'",
    "FINAL_RENDER": "studio.py render --project {p}",
    "FINAL_QC": "studio.py review --project {p}",
    "DELIVER": "studio.py deliver --project {p} --version <N>",
    "LEARN": "studio.py learn feedback --project {p} --text '...'",
}


class ProjectState:
    def __init__(self, ws, project: str):
        self.ws, self.project = ws, project
        self.dir = ws.project_state_dir(project)
        self.path = self.dir / "state.json"
        self.events = self.dir / "events.jsonl"
        self.data = read_json(self.path) or {"project": project, "stages": {s: {"status": "pending"} for s in STAGES},
                                             "created": now_iso(), "mode": "auto"}

    def save(self) -> None:
        self.data["updated"] = now_iso()
        write_json(self.path, self.data)

    def set(self, stage: str, status: str, **info) -> None:
        if stage not in STAGES:
            raise StudioError(E_STATE, f"unknown stage {stage}")
        if status not in STATUSES:
            raise StudioError(E_STATE, f"unknown status {status}")
        rec = {"status": status, "at": now_iso(), **{k: v for k, v in info.items() if v is not None}}
        self.data["stages"][stage] = rec
        self.save()
        append_jsonl(self.events, {"at": rec["at"], "stage": stage, "status": status, **info})

    def get(self, stage: str) -> dict:
        return self.data["stages"].get(stage, {"status": "pending"})

    def next_action(self) -> dict:
        for s in STAGES:
            st = self.get(s)["status"]
            if st in ("failed", "blocked", "needs_approval"):
                return {"stage": s, "status": st, "detail": self.get(s), "hint": NEXT_HINT[s].format(p=self.project)}
        for s in STAGES:
            if self.get(s)["status"] in ("pending", "running", "partial"):
                if s in ("REVISE",):
                    continue
                return {"stage": s, "status": self.get(s)["status"], "hint": NEXT_HINT[s].format(p=self.project)}
        return {"stage": None, "status": "complete", "hint": "all stages complete"}

    def history(self, n: int = 30) -> list[dict]:
        return read_jsonl(self.events)[-n:]


class Versions:
    def __init__(self, ws, project: str):
        self.ws, self.project = ws, project
        self.dir = ws.project_state_dir(project)
        self.path = self.dir / "versions.json"
        self.data = read_json(self.path) or {"project": project, "versions": {}}

    def save(self) -> None:
        write_json(self.path, self.data)

    def next_version(self) -> int:
        vs = [int(k) for k in self.data["versions"]]
        return (max(vs) + 1) if vs else 1

    def latest(self) -> int | None:
        vs = [int(k) for k in self.data["versions"]]
        return max(vs) if vs else None

    def resolve(self, v) -> int:
        if v in (None, "latest"):
            lv = self.latest()
            if lv is None:
                raise StudioError(E_STATE, "no versions built yet", f"run: studio.py build --project {self.project} --plan <file>")
            return lv
        if v == "approved":
            ap = [int(k) for k, x in self.data["versions"].items() if x["flags"].get("user_approved")]
            if not ap:
                raise StudioError(E_STATE, "no user-approved version")
            return max(ap)
        iv = int(v)
        if str(iv) not in self.data["versions"]:
            raise StudioError(E_STATE, f"version {iv} does not exist", f"known: {sorted(map(int, self.data['versions']))}")
        return iv

    def get(self, v: int) -> dict:
        return self.data["versions"][str(self.resolve(v))]

    def register(self, v: int, *, plan: str, timeline: str, parent: int | None, instruction: str | None,
                 diff_summary: dict | None = None) -> None:
        if str(v) in self.data["versions"]:
            raise StudioError(E_PROTECTED, f"version {v} already exists; versions are immutable")
        self.data["versions"][str(v)] = {"version": v, "created": now_iso(), "plan": plan, "timeline": timeline,
                                         "parent": parent, "instruction": instruction, "renders": [],
                                         "flags": {f: False for f in FLAGS}, "reviews": [], "diff": diff_summary}
        self.save()

    def add_render(self, v: int, rec: dict) -> None:
        self.get(v)["renders"].append(rec)
        self.save()

    def set_flag(self, v: int, flag: str, value: bool, evidence: str | None = None) -> None:
        if flag not in FLAGS:
            raise StudioError(E_STATE, f"unknown flag {flag}")
        ver = self.get(v)
        ver["flags"][flag] = value
        ver.setdefault("flag_evidence", {})[flag] = {"at": now_iso(), "evidence": evidence}
        self.save()

    def approve(self, v: int, note: str | None) -> None:
        """Record USER approval (never call this without an explicit user statement). Locks plan+timeline."""
        ver = self.get(v)
        self.set_flag(v, "user_approved", True, note or "user approved")
        for key in ("plan", "timeline"):
            p = self.ws.abs(ver[key])
            if p.exists():
                os.chmod(p, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

    def is_protected(self, v: int) -> bool:
        return bool(self.get(v)["flags"].get("user_approved"))
