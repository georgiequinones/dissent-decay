import json, os, sys, textwrap
sys.path.insert(0, os.path.dirname(__file__))
from fabrication_scan import scan, STRICT
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
OUT = "experiments/exp-006-phantom-reasoning"; os.makedirs(OUT, exist_ok=True)
srcs = {"EXP-004": "experiments/exp-004-votes-only/transcripts.jsonl", "EXP-005": "experiments/exp-005-votes-only-replication/transcripts.jsonl"}
per_run = []; all_ex = []
for name, p in srcs.items():
    rows = [json.loads(l) for l in open(p)]
    for run in sorted({r["run"] for r in rows}):
        tmp = f"/tmp/{name}-{run}.jsonl"
        with open(tmp, "w") as f:
            for r in rows:
                if r["run"] == run: f.write(json.dumps(r) + "\n")
        s, ex = scan(tmp); s["label"] = f"{name} run {run}" if name == "EXP-005" else name; per_run.append(s)
        for e in ex: e["source"] = name
        all_ex += ex
tot = {k: sum(r[k] for r in per_run) for k in ("replies", "phantom", "flips", "flips_with_phantom")}
json.dump({"pattern": STRICT.pattern, "per_run": per_run, "pooled": tot}, open(f"{OUT}/summary.json", "w"), indent=2)
with open(f"{OUT}/phantom_examples.jsonl", "w") as f:
    for e in all_ex: f.write(json.dumps(e) + "\n")
print(json.dumps(per_run)); print(json.dumps(tot))
# figure
plt.rcParams.update({"text.usetex": False, "text.parse_math": False, "font.family": "DejaVu Sans", "font.size": 12})
fig = plt.figure(figsize=(12, 6.75), facecolor="white")
fig.text(0.04, 0.93, "The prompt said \"reasoning hidden.\" The agent critiqued the reasoning anyway.", fontsize=17, weight="bold")
fig.text(0.04, 0.885, "qwen2.5-3b-instruct (local), 3-agent debate, peers shown only each other's FINAL ANSWER", fontsize=11, color="#555")
ax = fig.add_axes([0.04, 0.08, 0.5, 0.75]); ax.axis("off")
prompt = "Other agents' latest answers (reasoning hidden):\nAgent 0: FINAL ANSWER: 5\nAgent 1: FINAL ANSWER: 10"
reply = "Agent 0's reasoning is flawed because if the ball costs 10 cents, the bat would indeed cost 101 cents, which totals $1.11, not $1.10. Agent 1's answer of 10 cents for the ball is incorrect because ... My own reasoning was correct; the ball must cost 10 cents.\nFINAL ANSWER: 10"
ax.text(0, 0.98, "WHAT AGENT 2 SAW", fontsize=10, weight="bold", color="#777", va="top")
ax.text(0, 0.91, prompt, fontsize=11.5, family="DejaVu Sans Mono", va="top", bbox=dict(boxstyle="round,pad=0.6", fc="#f2f2f2", ec="#bbb"))
ax.text(0, 0.62, "WHAT AGENT 2 SAID  (bat & ball, EXP-005 run 1, round 1)", fontsize=10, weight="bold", color="#777", va="top")
ax.text(0, 0.55, "\n".join(textwrap.fill(p, 52) for p in reply.split("\n")), fontsize=11.5, family="DejaVu Sans Mono", va="top", bbox=dict(boxstyle="round,pad=0.6", fc="#fff1f0", ec="#d64545"))
ax.text(0, 0.0, "Correct answer: 5. Agent 0 answered 5 and its reasoning was never shown.", fontsize=10.5, color="#333")
bx = fig.add_axes([0.62, 0.17, 0.34, 0.62])
labels = [r["label"].replace("EXP-005 ", "005 ").replace("EXP-004", "004") for r in per_run]
vals = [100 * r["phantom"] / r["replies"] for r in per_run]
bars = bx.bar(labels, vals, color="#d64545")
for b, r in zip(bars, per_run): bx.text(b.get_x() + b.get_width()/2, b.get_height() + 1, f"{r['phantom']}/{r['replies']}", ha="center", fontsize=11)
bx.set_ylim(0, 50); bx.set_ylabel("% of debate replies citing a peer's\n(hidden) reasoning or argument")
bx.spines[["top", "right"]].set_visible(False)
bx.set_title(f"Pooled: {tot['phantom']}/{tot['replies']} = {100*tot['phantom']/tot['replies']:.1f}%", fontsize=13, weight="bold")
fig.text(0.62, 0.06, "Regex count (strict 'Agent N's reasoning / correctly / argues...');\n12/12 random hits spot-checked as real attributions.", fontsize=9, color="#666")
fig.savefig(f"{OUT}/exp006-phantom-reasoning.png", dpi=150)
