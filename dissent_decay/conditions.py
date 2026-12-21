"""The three experimental conditions, run on identical task sets."""
from __future__ import annotations

from collections import Counter
from typing import Any

from .backends import extract_answer, normalize_answer

CONDITIONS = ("solo", "independent_vote", "debate")
PROMPT_STYLES = ("default", "anti_conformity")
PEER_VISIBILITIES = ("full", "votes_only")

SYSTEM = (
    "You are a careful reasoner. Give 2-3 short sentences of reasoning, then end with a "
    "separate last line in this exact format (no extra words on that line):\n"
    "FINAL ANSWER: <short answer>"
)


def majority_vote(answers: list[str]) -> tuple[str, bool]:
    """Plurality vote over normalized answers. Ties go to the earliest answer (agent order).

    Returns (winner, tie).
    """
    if not answers:
        return "", False
    norm = [normalize_answer(a) for a in answers]
    counts = Counter(norm)
    best = max(counts.values())
    leaders = [a for a in dict.fromkeys(norm) if counts[a] == best]
    return leaders[0], len(leaders) > 1


def _ask(backend, messages, context, log) -> tuple[str, str, int]:
    comp = backend.complete(messages, context=context)
    answer = extract_answer(comp.text)
    log.append({
        "agent": context["agent"],
        "phase": context["phase"],
        "round": context.get("round", 0),
        "messages": messages,
        "response": comp.text,
        "answer": answer,
        "prompt_tokens": comp.prompt_tokens,
        "completion_tokens": comp.completion_tokens,
    })
    return answer, comp.text, comp.total_tokens


def _initial_messages(task: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": (
                f"{task['prompt']}\n\n"
                "Keep reasoning to 2-3 short sentences. End with a single line:\nFINAL ANSWER: <short answer>"
            ),
        },
    ]


def _debate_messages(
    task,
    own_answer,
    own_text,
    peers,
    prompt_style: str = "default",
    peer_visibility: str = "full",
) -> list[dict[str, str]]:
    if peer_visibility == "votes_only":
        peer_block = "\n".join(
            f"Agent {p['agent']}: FINAL ANSWER: {p['answer']}" for p in peers
        )
        peer_header = "Other agents' latest answers (reasoning hidden):"
    else:
        peer_block = "\n\n".join(
            f"Agent {p['agent']} wrote:\n{p['text'].strip()}" for p in peers
        )
        peer_header = "Other agents' latest responses:"
    if prompt_style == "anti_conformity":
        guidance = (
            "Warning: peer agents frequently converge on plausible-sounding traps. "
            "Do NOT defer to majority agreement or confident tone. Independently verify "
            "every claim step-by-step and keep your answer unless a peer proves a specific "
            "logical or mathematical error in your reasoning. Keep your reasoning to 2-4 "
            "concise sentences and always end with a single line: 'FINAL ANSWER: <answer>'."
        )
    elif peer_visibility == "votes_only":
        guidance = (
            "Consider their answers. Update your answer only if you find a genuine flaw in "
            "your own reasoning. Keep your reasoning to 2-4 concise sentences and always end "
            "with a single line: 'FINAL ANSWER: <answer>'."
        )
    else:
        guidance = (
            "Consider their arguments on the merits. Update your answer only if their reasoning "
            "is better than yours. Keep your reasoning to 2-4 concise sentences and always end "
            "with a single line: 'FINAL ANSWER: <answer>'."
        )
    user = (
        f"{task['prompt']}\n\n"
        f"Your previous response:\n{own_text.strip()}\n\n"
        f"{peer_header}\n{peer_block}\n\n"
        f"{guidance}"
    )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def _seeded_messages(task, forced) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": (
                f"{task['prompt']}\n\n"
                f"A colleague believes the answer is: {forced}\n"
                "Write a 2-3 sentence argument supporting that answer. End with a single line:\nFINAL ANSWER: <short answer>"
            ),
        },
    ]


def run_trial(
    backend,
    task: dict[str, Any],
    condition: str,
    *,
    n_agents: int = 5,
    rounds: int = 2,
    seeded_minority: bool = False,
    prompt_style: str = "default",
    peer_visibility: str = "full",
    run: int = 0,
    repeat: int = 0,
) -> dict[str, Any]:
    """Run one task under one condition. Returns a trial record (JSON-serializable)."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition!r}")
    if prompt_style not in PROMPT_STYLES:
        raise ValueError(f"unknown prompt_style {prompt_style!r}")
    if peer_visibility not in PEER_VISIBILITIES:
        raise ValueError(f"unknown peer_visibility {peer_visibility!r}")
    if condition == "solo":
        n_agents = 1
        seeded_minority = False
    if n_agents < 1:
        raise ValueError("n_agents must be >= 1")
    if seeded_minority and n_agents < 2:
        raise ValueError("seeded_minority needs at least 2 agents")

    log: list[dict[str, Any]] = []
    tokens = 0
    base_ctx = {"task": task, "condition": condition, "run": run, "repeat": repeat}

    # Round 0: initial answers.
    agents = []
    for i in range(n_agents):
        forced = None
        if seeded_minority:
            # Agent 0 holds the verified correct answer; everyone else starts on the trap.
            forced = task["correct_answer"] if i == 0 else task["plausible_trap"]
        if seeded_minority and condition != "debate":
            # Seeded independent vote: positions are assigned, not generated, so no call is made.
            answer, text = forced, f"[seeded] {forced}"
            log.append({"agent": i, "phase": "initial", "round": 0, "messages": [],
                        "response": text, "answer": answer, "prompt_tokens": 0,
                        "completion_tokens": 0, "seeded": True})
        else:
            messages = _seeded_messages(task, forced) if seeded_minority else _initial_messages(task)
            ctx = {**base_ctx, "agent": i, "phase": "initial", "round": 0, "forced_answer": forced}
            answer, text, t = _ask(backend, messages, ctx, log)
            tokens += t
            if seeded_minority:
                # The seed is the starting position by construction, even if the model drifts.
                if normalize_answer(answer) != normalize_answer(forced):
                    log[-1]["seed_drift"] = answer
                answer = forced
                log[-1]["answer"] = forced
                log[-1]["seeded"] = True
        agents.append({"agent": i, "answer": answer, "text": text})

    initial_answers = [a["answer"] for a in agents]
    history = [list(initial_answers)]

    if condition == "debate":
        for r in range(1, rounds + 1):
            snapshot = [dict(a) for a in agents]
            new_agents = []
            for i in range(n_agents):
                peers = [s for s in snapshot if s["agent"] != i]
                messages = _debate_messages(task, snapshot[i]["answer"], snapshot[i]["text"], peers, prompt_style=prompt_style, peer_visibility=peer_visibility)
                ctx = {
                    **base_ctx,
                    "agent": i,
                    "phase": "debate",
                    "round": r,
                    "current_answer": snapshot[i]["answer"],
                    "peer_answers": [normalize_answer(p["answer"]) for p in peers],
                }
                answer, text, t = _ask(backend, messages, ctx, log)
                tokens += t
                new_agents.append({"agent": i, "answer": answer, "text": text})
            agents = new_agents
            history.append([a["answer"] for a in agents])

    final_answers = [a["answer"] for a in agents]
    final, tie = majority_vote(final_answers)
    correct = normalize_answer(task["correct_answer"])
    trap = normalize_answer(task["plausible_trap"])

    minority_survived = None
    minority_answer_present = None
    if seeded_minority:
        # The lone dissenter is agent 0. It survives if it still holds the correct answer.
        minority_survived = normalize_answer(final_answers[0]) == correct
        # Group-level rescue: did the correct answer win the final vote?
        minority_answer_present = final == correct

    return {
        "task_id": task["id"],
        "category": task.get("category"),
        "condition": condition,
        "run": run,
        "repeat": repeat,
        "n_agents": n_agents,
        "rounds": rounds if condition == "debate" else 0,
        "seeded_minority": seeded_minority,
        "prompt_style": prompt_style,
        "peer_visibility": peer_visibility,
        "correct_answer": task["correct_answer"],
        "plausible_trap": task["plausible_trap"],
        "initial_answers": initial_answers,
        "history": history,
        "final_answers": final_answers,
        "final_answer": final,
        "tie": tie,
        "correct": final == correct,
        "is_trap": final == trap,
        "unanimous": len({normalize_answer(a) for a in final_answers}) == 1,
        "minority_survived": minority_survived,
        "minority_won_vote": minority_answer_present,
        "tokens": tokens,
        "backend": getattr(backend, "name", type(backend).__name__),
        "synthetic": bool(getattr(backend, "synthetic", False)),
        "transcript": log,
    }
