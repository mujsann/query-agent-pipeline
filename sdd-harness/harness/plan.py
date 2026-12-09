"""Executable sub-agent plan (CHECK-H-11, CHECK-H-16). Does not implement."""

from __future__ import annotations

import json
from pathlib import Path

from harness import LOCKED_GOLDENS, LOCKED_TEACHING_SUBAGENTS
from harness.paths import ensure_dir
from harness.session import load, paths_for

SKILL_AGENT = {
    "docs": "spec-writer",
    "pipeline": "cleaner",
    "nlp": "nl-to-query",
    "eval": "eval",
}

AGENT_META = {
    "spec-writer": {
        "role": "IEEE-830-verifiable specs; no implementation",
        "skill": "docs",
        "tools": ["Read", "Write", "Grep"],
        "inputs": ["context/", "notes.md"],
        "outputs": ["specs/"],
        "do_not": [
            "write pipeline code",
            "paste the full CSV",
            "spawn implementers before the gate",
        ],
        "after": [],
        "phase": "before-gate",
    },
    "cleaner": {
        "role": "Pure transform of the file on disk. No LLM in the cleaner.",
        "skill": "pipeline",
        "tools": ["Read", "Write", "Shell"],
        "inputs": ["specs/cleaning.md", "specs/samples.md", "supporting CSV path"],
        "outputs": ["cleaned tables", "unit checks C-*"],
        "do_not": ["vector index the ledger", "invent columns", "edit locked goldens"],
        "after": ["human-gate"],
        "phase": "after-gate",
    },
    "nl-to-query": {
        "role": "NL → structured query → execute against the cleaned closed schema.",
        "skill": "nlp",
        "tools": ["Read", "Write", "Shell"],
        "inputs": ["specs/nl-to-query.md", "cleaned schema"],
        "outputs": ["ask path", "shown SQL"],
        "do_not": ["RAG for totals", "execute unknown columns", "edit locked goldens"],
        "after": ["human-gate", "cleaner"],
        "phase": "after-gate",
    },
    "eval": {
        "role": "Binary graders; isolate trials; include expected-fail.",
        "skill": "eval",
        "tools": ["Read", "Shell"],
        "inputs": ["specs/eval.md", "product CLI"],
        "outputs": ["eval/results.json", "exit 0 iff required cases pass"],
        "do_not": ["1–5 helpfulness judge", "score only the number", "edit locked goldens"],
        "after": ["human-gate", "nl-to-query"],
        "phase": "after-gate",
    },
}


def _spawn_decision(agent_id: str, gate: str, skills: list[str], problem_id: str) -> tuple[bool, str]:
    meta = AGENT_META[agent_id]
    skill = meta["skill"]
    if skill not in skills and agent_id != "spec-writer":
        return False, f"skill `{skill}` not selected"
    if meta["phase"] == "after-gate" and gate != "approved":
        return False, "human-gate not passed (do not spawn implementers)"
    if agent_id == "spec-writer" and gate in {"approved", "pending"}:
        # Harness init already emitted specs/.
        return False, "specs already emitted by harness init; parent edits or re-init instead of spawning"
    if problem_id == "cloudnova-track-b" and agent_id == "cleaner" and gate == "approved":
        return True, "implement against locked cleaning-and-model.md; do not fork goldens"
    return meta["phase"] != "after-gate" or gate == "approved", ""


def build_plan(session: dict, gate: str) -> dict:
    skills = list(session.get("skills") or [])
    problem_id = session.get("problem_id") or "generic"
    order = ["spec-writer", "human-gate"]
    for sid, aid in (("pipeline", "cleaner"), ("nlp", "nl-to-query"), ("eval", "eval")):
        if sid in skills:
            order.append(aid)

    agents = []
    # Always describe spec-writer so a later coordinator can respecify.
    wanted = ["spec-writer"]
    for sid in ("docs", "pipeline", "nlp", "eval"):
        aid = SKILL_AGENT[sid]
        if sid in skills and aid not in wanted:
            wanted.append(aid)
    # CloudNova-like must include cleaner, nl-to-query, eval in the plan document
    # even if routing missed a skill — CHECK-H-11 is about CloudNova-like runs.
    if problem_id == "cloudnova-track-b":
        for aid in ("cleaner", "nl-to-query", "eval"):
            if aid not in wanted:
                wanted.append(aid)

    for aid in wanted:
        meta = AGENT_META[aid]
        spawn, reason = _spawn_decision(aid, gate, skills if aid != "spec-writer" else skills + ["docs"], problem_id)
        rec = {
            "id": aid,
            "spawn": spawn,
            "after": list(meta["after"]),
            "role": meta["role"],
            "skill": meta["skill"],
            "tools": list(meta["tools"]),
            "inputs": list(meta["inputs"]),
            "outputs": list(meta["outputs"]),
            "do_not": list(meta["do_not"]),
        }
        if reason:
            rec["reason"] = reason
        agents.append(rec)

    return {
        "limitation": "This process does not spawn Cursor cloud agents. Execute this plan later.",
        "problem_id": problem_id,
        "skills": skills,
        "gate": gate,
        "execution_order": order,
        "teaching": LOCKED_TEACHING_SUBAGENTS,
        "locked_goldens": list(LOCKED_GOLDENS) if problem_id == "cloudnova-track-b" else [],
        "agents": agents,
    }


def write_plan(out: str | Path, gate: str | None = None) -> Path:
    session = load(out)
    if session is None:
        raise FileNotFoundError("error: no session. Run `harness init` first.")
    ps = paths_for(out)
    if gate is None:
        status = session.get("status")
        if status == "approved":
            gate = "approved"
        elif status == "rejected":
            gate = "rejected"
        else:
            gate = "pending"
    plan = build_plan(session, gate)
    ensure_dir(ps["agents"])
    dest = ps["plan"] / "subagents.json"
    dest.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    _write_tasks(ps["plan"] / "tasks.md", plan)
    for agent in plan["agents"]:
        (ps["agents"] / f"{agent['id']}.md").write_text(_agent_prompt(agent, session, gate), encoding="utf-8")
    return dest


def _write_tasks(path: Path, plan: dict) -> None:
    lines = [
        "# Tasks (after the human gate)",
        "",
        f"Gate: `{plan['gate']}`. Implementer tasks are blocked until `approved`.",
        "",
        "Execution order: " + " → ".join(f"`{s}`" for s in plan["execution_order"]),
        "",
    ]
    for i, agent in enumerate(plan["agents"], 1):
        spawn = "spawn" if agent["spawn"] else "do not spawn"
        lines.append(f"{i}. **{agent['id']}** ({spawn}) — {agent['role']}")
        lines.append(f"   Tools: {', '.join(agent['tools'])}.")
        if agent.get("reason"):
            lines.append(f"   Reason: {agent['reason']}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _agent_prompt(agent: dict, session: dict, gate: str) -> str:
    specs = "DIR/specs/ (agreed after review --yes)"
    csv_paths = session.get("supporting_files") or []
    csv_line = csv_paths[0] if csv_paths else "(CSV path from session)"
    return f"""# Agent: {agent['id']}

Goal: {agent['role']}

Context:
- Problem context: `{session.get('context_file')}`
- Agreed specs: {specs}
- Supporting data path (do not paste): `{csv_line}`
- problem_id: `{session.get('problem_id')}`
- Teaching: `{LOCKED_TEACHING_SUBAGENTS}`

Constraints:
- Tools you may use: {', '.join(agent['tools'])}
- Inputs: {', '.join(agent['inputs'])}
- Outputs: {', '.join(agent['outputs'])}
- Do not: {'; '.join(agent['do_not'])}
- Gate is `{gate}`. Do not start after-gate work unless gate is approved.
- Leave locked CloudNova goldens untouched if this is cloudnova-track-b.

Done when: outputs exist and the named CHECK-* / command for this role exits 0.

Spawn: {agent['spawn']}
After: {', '.join(agent['after']) or '(none)'}
"""
