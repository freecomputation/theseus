"""Exact minimum number of labels for indefinitely repeatable handoffs.

Run python3 chain.py MODEL.json CERT.json. The one-shot certificate is checked
first. The repeated solver searches overlapping covers, not only partitions.
Intended for small machines: the number of candidate blocks can be exponential,
and finding a minimum closed family can require searching many such families.
"""
import argparse
from collections import defaultdict, deque
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path

from check import unique_fields, verify
from compile44 import minimum_coloring


def propagated(model, states, edges):
    """Forbid sharing a label if a common word reaches a one-shot conflict.

    A single intermediate receiver with equal side information at entry can
    run that entire word. Do not check its context again within the word.
    Taking all predecessor paths already includes any concatenation of words
    used by several consecutive receivers, so one reverse traversal suffices.
    """
    predecessors = defaultdict(set)
    same_side = set()
    for x, y in combinations(states, 2):
        if any(r["side"][x] == r["side"][y] for r in model["receivers"]):
            same_side.add((x, y))
        for (u, _), (v, _) in zip(model["steps"][x], model["steps"][y]):
            if u != v:
                predecessors[min(u, v), max(u, v)].add((x, y))
    bad = {(x, y) for x, y, _, _ in edges}
    queue = deque(bad)
    while queue:
        for pair in predecessors[queue.popleft()]:
            if pair not in bad:
                bad.add(pair)
                queue.append(pair)
    graph = {s: set() for s in states}
    for x, y in bad & same_side:
        graph[x].add(y)
        graph[y].add(x)
    return graph


def independent_sets(graph):
    """All possible nonempty blocks, including proper subsets of maximal ones."""
    def grow(prefix, remaining):
        while remaining:
            s = min(remaining)
            remaining = remaining - {s}
            block = prefix | {s}
            yield block
            yield from grow(block, remaining - graph[s])
    yield from grow(frozenset(), set(graph))


def minimum_cover(model, graph, colors):
    """Search by the unmet obligations of a partial cover."""
    fibers = set()
    for receiver in model["receivers"]:
        groups = defaultdict(set)
        for s in graph:
            groups[receiver["side"][s]].add(s)
        fibers.update(frozenset(g) for g in groups.values() if len(g) > 1)

    @lru_cache(None)
    def obligations(block):
        # Given a label and a receiver context, keep all possible true
        # states. Apply each common command to that entire set. Singleton
        # images never grow and are handled by the state cover requirement.
        seen = {block & f for f in fibers if len(block & f) >= 2}
        queue = deque(seen)
        while queue:
            cell = queue.popleft()
            for a in range(len(model["commands"])):
                image = frozenset(model["steps"][s][a][0] for s in cell)
                if len(image) >= 2 and image not in seen:
                    seen.add(image)
                    queue.append(image)
        return frozenset(cell for cell in seen if not cell <= block)

    def needs(blocks):
        required = {frozenset([s]) for s in graph}
        for b in blocks:
            required.update(obligations(b))
        return {q for q in required if not any(q <= b for b in blocks)}

    groups = defaultdict(set)
    for s, label in colors.items():
        groups[label].add(s)
    coloring = [frozenset(g) for g in groups.values()]
    if not needs(coloring):
        return coloring

    def key(block):
        return -len(block), tuple(sorted(block))

    candidates = sorted(independent_sets(graph), key=key)

    for budget in range(len(coloring), len(graph)):
        # A largest block forces every image of the same size to
        # be a separate whole block. If no such block can fit, reduce
        # the upper bound on the largest size before branching.
        maximum=max(len(b) for b in candidates
                    if 1+sum(len(q)==len(b) for q in obligations(b))<=budget)
        if maximum*budget<len(graph):
            continue

        @lru_cache(None)
        def options(cell):
            return [b for b in candidates if len(b)<=maximum and cell <= b]

        @lru_cache(None)
        def search(blocks):
            pending = needs(blocks)
            if not pending:
                return sorted(blocks, key=key)
            if len(blocks) >= budget:
                return None
            # Every extension contains some block covering this entire
            # cell. Trying each such choice cannot exclude a solution.
            cell = min(pending, key=lambda q: (len(options(q)), key(q)))
            for block in options(cell):
                result = search(blocks | {block})
                if result is not None:
                    return result
            return None

        result = search(frozenset())
        search.cache_clear()
        if result is not None:
            return result
    return [frozenset([s]) for s in graph]


def solve_chain(model, cert):
    verify(model, cert)
    states = [s for s, code in enumerate(cert["codes"]) if code >= 0]
    graph = propagated(model, states, cert["edges"])
    colors = minimum_coloring(graph)
    blocks = sorted(sorted(b) for b in minimum_cover(model, graph, colors))
    return {"blocks": blocks, "count": len(blocks), "bits": (len(blocks) - 1).bit_length(),
            "pairs": sum(map(len, graph.values())) // 2,
            "pair_colors": len(set(colors.values()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("certificate", type=Path)
    args = parser.parse_args()

    def load(path):
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)

    try:
        print(json.dumps(solve_chain(load(args.model), load(args.certificate)), indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
