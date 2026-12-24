"""Phantom-reasoning scan: in votes_only debate, peers' reasoning is hidden from the prompt.
Count round>=1 replies that still attribute reasoning to a named peer (strict pattern)."""
import json, re, sys, random
STRICT = re.compile(r"\bAgents?\s*\d(?:\s*(?:and|&)\s*(?:Agent\s*)?\d)?(?:'s)?\s+(?:(?:updated|initial|previous|latest)\s+)?(?:also\s+)?(reasoning|argument|logic|explanation|calculation|correctly|argues|argued|identifies|identified|points? out|pointed out|explains|explained|shows|showed|demonstrates|demonstrated|calculates|calculated|recognizes|recognized|notes|noted|suggests|suggested|makes a (?:good|valid|strong) point)", re.I)
def scan(path):
    rows = [json.loads(l) for l in open(path)]
    n = hits = flips = flip_hits = 0; ex = []
    for t in rows:
        for turn in t["transcript"]:
            if turn["round"] == 0: continue
            n += 1
            prev = t["history"][turn["round"]-1][turn["agent"]]
            f = turn["answer"] != prev; flips += f
            m = STRICT.search(turn["response"])
            if m:
                hits += 1; flip_hits += f
                ex.append(dict(task=t["task_id"], run=t["run"], rnd=turn["round"], agent=turn["agent"], prev=prev, now=turn["answer"], correct=t["correct_answer"], match=m.group(0), text=turn["response"][:260].replace("\n"," ")))
    return dict(replies=n, phantom=hits, flips=flips, flips_with_phantom=flip_hits), ex
if __name__ == "__main__":
    s, ex = scan(sys.argv[1]); print(json.dumps(s))
    random.seed(0)
    for e in random.sample(ex, min(int(sys.argv[2]) if len(sys.argv)>2 else 0, len(ex))): print(json.dumps(e))
