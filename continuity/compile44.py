"""Compute a minimum single-message handoff with late receiver selection."""
import argparse
from collections import deque
from itertools import combinations
import json
from pathlib import Path

# The two tools share syntax validation only. No verifier search is called here.
if __package__:
    from .check import validate_model, unique_fields
else:
    from check import validate_model, unique_fields


def prefixes(model):
    """A shortest access word for each reachable state."""
    seen = {model["start"]: []}
    queue = deque(seen)
    while queue:
        s = queue.popleft()
        for a, (t, _) in enumerate(model["steps"][s]):
            if t not in seen:
                seen[t] = seen[s] + [a]
                queue.append(t)
    return seen


def project(steps, states, mask):
    return {s: [(t, tuple(reply[i] for i in mask)) for t, reply in steps[s]]
            for s in states}


def refine(table):
    """At level d, each class agrees on all words of length at most d."""
    levels = [dict.fromkeys(table, 0)]
    while True:
        before = levels[-1]
        labels, after = {}, {}
        for s, row in table.items():
            key = tuple((reply, before[t]) for t, reply in row)
            after[s] = labels.setdefault(key, len(labels))
        if after == before:
            return levels
        levels.append(after)


def distinguish(table, levels, x, y):
    """Trace the first split back to depth one, breaking ties by input index."""
    depth = next(d for d, labels in enumerate(levels) if labels[x] != labels[y])
    word = []
    for d in range(depth, 0, -1):
        prior = levels[d - 1]
        for a, ((u, r), (v, s)) in enumerate(zip(table[x], table[y])):
            if r != s or prior[u] != prior[v]:
                word.append(a)
                x, y = u, v
                break
    return word


def conflicts(model, states):
    cache = {}
    observers = []
    for receiver in model["receivers"]:
        key = tuple(receiver["mask"])
        if key not in cache:
            table = project(model["steps"], states, key)
            cache[key] = (table, refine(table))
        observers.append(cache[key])
    for x, y in combinations(states, 2):
        for i, (table, levels) in enumerate(observers):
            side = model["receivers"][i]["side"]
            if side[x] == side[y] and levels[-1][x] != levels[-1][y]:
                yield [x, y, i, distinguish(table, levels, x, y)]
                break


def minimum_coloring(graph):
    """Exact saturation-order search. Exponential in the worst case."""
    assigned = {}

    def search(limit, used):
        if len(assigned) == len(graph):
            return True
        forbidden = {s: {assigned[t] for t in neighbors if t in assigned}
                     for s, neighbors in graph.items() if s not in assigned}
        vertex = max(forbidden, key=lambda s: (len(forbidden[s]), len(graph[s]), -s))
        # Try each old color and at most one unused one. Names are immaterial.
        for color in range(min(used + 1, limit)):
            if color in forbidden[vertex]:
                continue
            assigned[vertex] = color
            if search(limit, max(used, color + 1)):
                return True
            del assigned[vertex]
        return False

    for budget in range(1, len(graph) + 1):
        if search(budget, 0):
            return assigned
    raise RuntimeError("a finite simple graph must admit distinct vertex colors")


def solve(model):
    validate_model(model)
    states = sorted(prefixes(model))
    edges = list(conflicts(model, states))
    graph = {s: set() for s in states}
    for x, y, _, _ in edges:
        graph[x].add(y)
        graph[y].add(x)
    colors = minimum_coloring(graph)
    count = len(set(colors.values()))
    codes = [colors.get(i, -1) for i in range(len(model["steps"]))]
    return {"codes": codes, "count": count, "bits": (count - 1).bit_length(),
            "edges": edges}


def refute(model, codes):
    """Check collisions only. Candidate values need not be minimal or contiguous."""
    validate_model(model)
    paths = prefixes(model)
    if (type(codes) is not list or len(codes) != len(model["steps"])
            or any(type(c) is not int or (c < 0 if s in paths else c != -1)
                   for s, c in enumerate(codes))):
        raise ValueError("expected nonnegative reachable codes and -1 for unreachable states")
    for x, y, i, word in conflicts(model, sorted(paths)):
        if codes[x] != codes[y]:
            continue
        receiver = model["receivers"][i]

        def trace(s):
            replies = []
            for a in word:
                s, values = model["steps"][s][a]
                replies.append([values[k] for k in receiver["mask"]])
            return replies

        return {"left_prefix": paths[x], "right_prefix": paths[y],
                "left_state": x, "right_state": y, "receiver": i,
                "receiver_name": receiver["name"], "side": receiver["side"][x],
                "code": codes[x], "word": word,
                "left_outputs": trace(x), "right_outputs": trace(y)}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--refute", type=Path, metavar="CODES.json",
                        help="test a candidate array, producing null if collision-free")
    args = parser.parse_args()

    def load(path):
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)

    try:
        model = load(args.model)
        result = solve(model) if args.refute is None else refute(model, load(args.refute))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
