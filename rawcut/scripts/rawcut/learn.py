"""Persistent studio intelligence: scoped, evidence-based, inspectable, reversible.

This does NOT change any model weights. It stores knowledge records that are retrieved
(by scope) at the start of each project and cited in plans when applied.

Record lifecycle: candidate -> approved -> (needs_review) -> retired.  Explicit, stable
user preferences may be saved directly as approved with the right scope.
"""
from __future__ import annotations

import secrets
import shutil
import time
from pathlib import Path

from .rules import infer_check, parse_check, propose
from .errors import E_NOT_FOUND, E_VALIDATION, StudioError
from .jsonio import append_jsonl, atomic_write_text, now_iso, read_json, read_jsonl, read_yaml, write_json, write_yaml

KINDS = {"explicit_preference", "inferred_preference", "principle", "tool_workaround", "project_constraint"}
CATEGORY_DIRS = {"preference": "user_preferences", "editing": "editing_patterns", "motion": "motion_patterns",
                 "sound": "sound_patterns", "style": "style_library", "project": "project_memory",
                 "tool": "tool_workarounds", "brand": "brand_profiles"}
SCOPE_KEYS = ("user", "brand", "client", "genre", "platform", "project")
STATUSES = {"candidate", "approved", "needs_review", "retired"}


class Knowledge:
    def __init__(self, ws, cfg: dict | None = None):
        self.ws = ws
        self.dir = ws.knowledge_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        from .config import load
        self.cfg = cfg or load(ws)
        lc = self.cfg.get("learning") or {}
        self.min_evidence = int(lc.get("promote_min_evidence", 2))
        self.min_projects = int(lc.get("promote_min_projects", 2))

    def scope(self, project):
        from .ops import scope_from_intake
        state = self.ws.project_state_dir(project)
        manifest = read_yaml(self.ws.safe_path(self.ws.raw_dir(project) / "project.yaml"), {})
        intake = read_yaml(self.ws.safe_path(state / "intake.yaml"), {})
        data = {**manifest, **intake}
        data["user"] = intake.get("user") or manifest.get("user") or self.cfg.get("user")
        return scope_from_intake(data, project)

    # ------------------------------------------------------------ storage
    def _dir_for(self, rec: dict) -> Path:
        cat = rec["category"]
        base = self.dir / CATEGORY_DIRS.get(cat, "editing_patterns")
        sc = rec.get("scope") or {}
        if cat == "project" and sc.get("project"):
            base = base / _safe(sc["project"])
        elif sc.get("brand") and cat in ("preference", "brand", "style"):
            base = self.dir / "brand_profiles" / _safe(sc["brand"])
        return base

    def _all_files(self) -> list[Path]:
        return sorted(p for p in self.dir.rglob("kr_*.yaml") if "backups" not in p.parts)

    def all(self) -> list[dict]:
        out = []
        for p in self._all_files():
            r = read_yaml(p, {}) or {}
            if r.get("id"):
                r["_file"] = str(p.relative_to(self.dir))
                out.append(r)
        return out

    def get(self, rid: str) -> dict:
        for r in self.all():
            if r["id"] == rid:
                return r
        raise StudioError(E_NOT_FOUND, f"knowledge record {rid} not found")

    def _save(self, rec: dict, *, change: str) -> dict:
        rec = {k: v for k, v in rec.items() if k != "_file"}
        rec["updated"] = now_iso()
        path = self._dir_for(rec) / f"{rec['id']}.yaml"
        for old in self._all_files():  # moved (scope/category change)?
            if old.name == path.name and old != path:
                old.unlink()
        write_yaml(path, rec)
        self._changelog(f"{change}: {rec['id']} [{rec['status']}] {rec['rule'][:100]}")
        return rec

    def _changelog(self, line: str) -> None:
        p = self.dir / "knowledge_changelog.md"
        old = p.read_text(encoding="utf-8") if p.exists() else "# Knowledge changelog\n\n"
        atomic_write_text(p, old + f"- {now_iso()} {line}\n")

    # ------------------------------------------------------------ mutations
    def add(self, *, kind: str, category: str, rule: str, observation: str = "", scope: dict | None = None,
            evidence: list | None = None, confidence: float | None = None, confirmed: bool = False,
            source: dict | None = None, check: str | None = None) -> dict:
        if kind not in KINDS:
            raise StudioError(E_VALIDATION, f"kind must be one of {sorted(KINDS)}")
        if category not in CATEGORY_DIRS:
            raise StudioError(E_VALIDATION, f"category must be one of {sorted(CATEGORY_DIRS)}")
        if not rule.strip():
            raise StudioError(E_VALIDATION, "rule text required")
        scope = {k: v for k, v in (scope or {}).items() if k in SCOPE_KEYS and v}
        if kind == "project_constraint" and "project" not in scope:
            raise StudioError(E_VALIDATION, "project_constraint needs scope project=<name>")
        ev = [_norm_ev(e) for e in (evidence or [])]
        status = "approved" if (kind == "explicit_preference" and confirmed) or kind == "project_constraint" else "candidate"
        rid = f"kr_{time.strftime('%Y%m%d')}_{secrets.token_hex(6)}"
        rec = {"id": rid, "created": now_iso(), "kind": kind, "category": category, "scope": scope,
               "check": parse_check(check) if check else infer_check(rule),
               "observation": observation, "rule": rule.strip(), "evidence": ev, "counterexamples": [],
               "confidence": round(confidence if confidence is not None else _conf(len(ev), 0, confirmed), 3),
               "status": status, "confirmed_by_user": bool(confirmed), "source": source or {},
               "last_validated": now_iso() if confirmed else None,
               "metrics": {"applied": 0, "accepted": 0, "revised_after_apply": 0}, "applications": [],
               "history": []}
        conflicts = [r for r in self.all() if r["status"] in ("approved", "candidate") and r["category"] == category
                     and r.get("scope") == scope]
        rec = self._save(rec, change="add")
        rec["possible_conflicts"] = [{"id": r["id"], "rule": r["rule"], "status": r["status"]} for r in conflicts]
        return rec

    def _mutate(self, rid: str, change: str, fn) -> dict:
        import copy
        rec = self.get(rid)
        snap = copy.deepcopy({k: v for k, v in rec.items() if k not in ("history", "_file")})
        fn(rec)
        rec.setdefault("history", []).append({"at": now_iso(), "change": change, "previous": snap})
        rec["history"] = rec["history"][-10:]
        return self._save(rec, change=change)

    def add_evidence(self, rid: str, evidence: str | dict, *, counter: bool = False) -> dict:
        def f(r):
            (r["counterexamples"] if counter else r["evidence"]).append(_norm_ev(evidence))
            r["confidence"] = round(_conf(len(r["evidence"]), len(r["counterexamples"]), r.get("confirmed_by_user")), 3)
            r["last_validated"] = now_iso()
            if counter and r["status"] == "approved" and len(r["counterexamples"]) * 2 >= len(r["evidence"]):
                r["status"] = "needs_review"
        return self._mutate(rid, "counterexample" if counter else "evidence", f)

    def promote(self, rid: str, reason: str, confirmed: bool = False) -> dict:
        def f(r):
            r["status"] = "approved"
            r["promotion_reason"] = reason
            r["last_validated"] = now_iso()
            if confirmed:
                r["confirmed_by_user"] = True
                r["confidence"] = round(_conf(len(r["evidence"]), len(r["counterexamples"]), True), 3)
        return self._mutate(rid, "promote", f)

    def retire(self, rid: str, reason: str) -> dict:
        def f(r):
            r["status"] = "retired"
            r["retire_reason"] = reason
        return self._mutate(rid, "retire", f)

    def edit(self, rid: str, **fields) -> dict:
        check = fields.pop("check", None)
        allowed = {"rule", "observation", "scope", "category", "confidence", "kind"}
        if fields.get("rule") is not None and not fields["rule"].strip():
            raise StudioError(E_VALIDATION, "rule text required")
        bad = set(fields) - allowed
        if bad:
            raise StudioError(E_VALIDATION, f"cannot edit {sorted(bad)}")

        def f(r):
            if fields.get("scope") is not None and r["kind"] == "project_constraint" and not fields["scope"].get("project"):
                raise StudioError(E_VALIDATION, "project_constraint needs a project")
            if check is not None or fields.get("rule") is not None:
                r["check"] = parse_check(check) if check is not None else infer_check(fields["rule"])
            for k, v in fields.items():
                if v is not None:
                    r[k] = v
        return self._mutate(rid, "edit", f)

    def rollback(self, rid: str) -> dict:
        rec = self.get(rid)
        if not rec.get("history"):
            raise StudioError(E_VALIDATION, f"{rid} has no history to roll back")
        prev = rec["history"][-1]["previous"]
        prev["history"] = rec["history"][:-1]
        return self._save(prev, change="rollback")

    def delete(self, rid: str) -> None:
        rec = self.get(rid)
        (self.dir / rec["_file"]).unlink()
        self._changelog(f"delete: {rid} {rec['rule'][:100]}")

    def mark_applied(self, rid: str, project: str, version: int) -> None:
        try:
            rec = self.get(rid)
        except StudioError as exc:
            if exc.code == E_NOT_FOUND:
                return
            raise
        if any(a["project"] == project and a["version"] == version for a in rec.get("applications", [])):
            return
        scope = self.scope(project)
        if rec["status"] != "approved" or any(scope.get(k) != v for k, v in rec["scope"].items()):
            return

        def apply(r):
            r["metrics"]["applied"] += 1
            r["applications"].append({"project": project, "version": version, "at": now_iso()})
        self._mutate(rid, "applied", apply)

    def record_outcome(self, project: str, version: int, accepted: bool) -> list[str]:
        """One verdict per applied rule/version. Repeated clicks cannot inflate its score."""
        touched = []
        key = "accepted" if accepted else "revised_after_apply"
        for r in self.all():
            for i, app in enumerate(r.get("applications", [])):
                if (app["project"], app["version"]) != (project, version) or app.get("outcome") == key:
                    continue

                def score(x):
                    m = x["metrics"]
                    if app.get("outcome"):
                        m[app["outcome"]] -= 1
                    x["applications"][i]["outcome"] = key
                    m[key] += 1
                    m["acceptance_rate"] = round(m["accepted"] / (m["accepted"] + m["revised_after_apply"]), 3)
                self._mutate(r["id"], "outcome", score)
                touched.append(r["id"])
                break
        return touched

    # ------------------------------------------------------------ lifecycle automation
    def review_candidates(self) -> dict:
        promoted, flagged = [], []
        for r in self.all():
            projects = {e.get("project") for e in r["evidence"] if e.get("project")}
            if r["status"] == "candidate" and not r.get("source", {}).get("feedback_id") and len(r["evidence"]) >= self.min_evidence and \
                    len(projects) >= self.min_projects and not r["counterexamples"]:
                self.promote(r["id"], f"auto: {len(r['evidence'])} evidence items across {len(projects)} projects")
                promoted.append(r["id"])
            m = r.get("metrics") or {}
            if r["status"] == "approved" and m.get("applied", 0) >= 3 and \
                    m.get("revised_after_apply", 0) > m.get("accepted", 0):
                def f(x):
                    x["status"] = "needs_review"
                self._mutate(r["id"], "flag_ineffective", f)
                flagged.append(r["id"])
        return {"promoted": promoted, "flagged_needs_review": flagged}

    # ------------------------------------------------------------ retrieval
    def retrieve(self, scope: dict, *, include_candidates: bool = False, limit: int | None = 25) -> list[dict]:
        scope = {k: v for k, v in (scope or {}).items() if v}
        if self.cfg.get("user"):
            scope.setdefault("user", self.cfg["user"])
        res = []
        for r in self.all():
            if r["status"] == "retired" or (r["status"] in ("candidate", "needs_review") and not include_candidates):
                continue
            rs = r.get("scope") or {}
            if all(scope.get(k) == v for k, v in rs.items()):
                res.append(r)
        res.sort(key=lambda r: (-len(r.get("scope") or {}), r["status"] != "approved",
                                -r.get("metrics", {}).get("acceptance_rate", 0.5), -r["confidence"]))
        return [{k: r.get(k) for k in ("id", "kind", "category", "scope", "rule", "confidence", "status",
                                        "check", "metrics")} for r in res[:limit]]

    # ------------------------------------------------------------ feedback + stats
    def feedback(self, project: str, version: int | None, text: str, kind: str = "feedback", *,
                 seconds: float | None = None, render: str | None = None, details: dict | None = None) -> dict:
        if not text.strip():
            raise StudioError(E_VALIDATION, "feedback cannot be blank")
        rec = {"id": f"fb_{secrets.token_hex(8)}", "at": now_iso(), "project": project, "version": version,
               "type": kind, "text": text, "seconds": seconds, "render": render}
        rec.update(details or {})
        evidence = {k: rec[k] for k in ("project", "version", "at", "seconds", "render")}
        evidence["feedback_id"] = rec["id"]
        if kind == "comment":
            evidence.update(text=text, end=rec.get("end"))
        candidate = self.proposal(rec, evidence)
        rec["proposal_id"] = candidate["id"]
        rec["scored"] = []
        if version is not None and kind in ("approval", "rejection", "revision_request"):
            rec["scored"] = self.record_outcome(project, version, kind == "approval")
        append_jsonl(self.dir / "feedback.jsonl", rec)
        return rec

    def proposal(self, rec, evidence):
        text, kind = rec["text"], rec["type"]
        project, version = rec["project"], rec["version"]
        category, rule = propose(text.strip(), kind)
        if version is not None and kind == "approval" and text.casefold().strip(" .!") in ("approved", "ok", "yes", "good"):
            rule = f"Use {project} v{version} as the approved reference for future edits of this project."
        # A local edit is not general permission to change other projects.
        scope = self.scope(project)
        match = next((r for r in self.all() if r["status"] == "candidate" and r["scope"] == scope
                      and r["rule"] == rule and r["category"] == category), None)
        if match:
            candidate = self.add_evidence(match["id"], evidence)
        else:
            candidate = self.add(kind="inferred_preference", category=category, scope=scope, rule=rule,
                                 evidence=[evidence], observation=text, source=evidence)
        return candidate

    def log_fix(self, project: str, issue: str, fix: str, condition: str | None = None,
                regression_test: str | None = None) -> dict:
        rec = {"at": now_iso(), "project": project, "type": "fix", "issue": issue, "fix": fix,
               "condition": condition, "regression_test": regression_test, "status": "resolved"}
        append_jsonl(self.dir / "mistakes_and_fixes.jsonl", rec)
        return rec

    def stats(self) -> dict:
        """Computed only from recorded events — never estimated."""
        from .state import Versions
        projects = [p.name for p in (self.ws.studio / "projects").iterdir() if p.is_dir()] \
            if (self.ws.studio / "projects").is_dir() else []
        per = {}
        tot_versions = tot_approved = tot_delivered = tot_final_qc = tot_qc_fail = 0
        for p in projects:
            vs = Versions(self.ws, p)
            vers = vs.data["versions"].values()
            if not vers:
                continue
            n = len(vers)
            appr = sum(1 for v in vers if v["flags"].get("user_approved"))
            deliv = sum(1 for v in vers if v["flags"].get("delivered"))
            revs = sum(1 for v in vers if v.get("instruction"))
            qc_reports = list((self.ws.out_dir(p, "Reports")).glob("qc_report_v*.json"))
            qc_fail = sum(1 for q in qc_reports if not (read_json(q) or {}).get("technical_pass"))
            per[p] = {"versions": n, "revisions": revs, "approved_versions": appr, "delivered_versions": deliv,
                      "qc_reports": len(qc_reports), "qc_failed": qc_fail}
            tot_versions += n
            tot_approved += sum(1 for v in vers if v["flags"].get("delivered") and v["flags"].get("user_approved"))
            tot_delivered += deliv
            tot_final_qc += len(qc_reports)
            tot_qc_fail += qc_fail
        recs = self.all()
        return {
            "basis": "recorded events only",
            "projects": per,
            "acceptance_rate": round(tot_approved / tot_delivered, 3) if tot_delivered else None,
            "mean_revisions_per_project": round(sum(x["revisions"] for x in per.values()) / len(per), 2) if per else None,
            "qc_failure_rate": round(tot_qc_fail / tot_final_qc, 3) if tot_final_qc else None,
            "knowledge": {s: sum(1 for r in recs if r["status"] == s) for s in sorted(STATUSES)},
            "rules_applied": sum((r.get("metrics") or {}).get("applied", 0) for r in recs),
            "feedback_events": len(read_jsonl(self.dir / "feedback.jsonl")),
            "post_snapshots": len(read_jsonl(self.dir / "analytics.jsonl")),
            "open_tool_issues": sum(1 for x in read_jsonl(self.dir / "mistakes_and_fixes.jsonl") if x.get("status") == "open"),
        }

    def snapshot_stats(self) -> Path:
        p = self.dir / "evaluations" / f"stats_{time.strftime('%Y%m%d_%H%M%S')}.json"
        write_json(p, self.stats())
        return p

    # ------------------------------------------------------------ portability
    def export(self, out: Path) -> Path:
        data = {"exported_at": now_iso(), "records": [{k: v for k, v in r.items() if k != "_file"} for r in self.all()],
                "feedback": read_jsonl(self.dir / "feedback.jsonl"),
                "analytics": read_jsonl(self.dir / "analytics.jsonl"),
                "mistakes_and_fixes": read_jsonl(self.dir / "mistakes_and_fixes.jsonl")}
        write_json(out, data)
        return out

    def import_(self, src: Path) -> int:
        data = read_json(src) or {}
        n = 0
        existing = {r["id"] for r in self.all()}
        for r in data.get("records", []):
            if r.get("id") and r["id"] not in existing:
                self._save(r, change="import")
                n += 1
        return n

    def reset(self) -> Path:
        """Reversible reset: moves the knowledge folder to .studio/backups/."""
        dst = self.ws.studio / "backups" / f"knowledge_{time.strftime('%Y%m%d_%H%M%S')}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(self.dir), str(dst))
        self.dir.mkdir(parents=True, exist_ok=True)
        self._changelog(f"reset: previous knowledge moved to {dst.name}")
        return dst


def _conf(n_ev: int, n_counter: int, confirmed: bool | None) -> float:
    base = (n_ev + 1) / (n_ev + n_counter + 2)  # Laplace-smoothed support ratio
    if confirmed:
        base = max(base, 0.9)
    return min(0.99, base * (1 - 0.5 ** (n_ev + (2 if confirmed else 0))))


def _norm_ev(e) -> dict:
    if isinstance(e, dict):
        return dict(e, at=e.get("at") or now_iso())
    s = str(e)
    d = {"ref": s, "at": now_iso()}
    for part in s.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_ " else "_" for c in str(s)).strip() or "unnamed"
