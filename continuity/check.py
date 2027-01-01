"""Independent checker for Experiment 44. Run check.py MODEL.json CERT.json.

No compiler or solver imports. The lower-bound check enumerates partitions of
reachable states into at most count-1 independent sets. Its worst-case cost
is exponential in the number of reachable states for a fixed color budget.
This checker is intended for small, complete finite models.
"""
import argparse
from collections import deque
from itertools import combinations
import json
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def array(value, size=None):
    return type(value) is list and (size is None or len(value) == size)


def integer(value, limit):
    return type(value) is int and 0 <= value < limit


def fields(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys.split()),
            f"expected exactly the fields {keys}")


def validate_model(model):
    fields(model, "commands channels start steps receivers")
    for key in ("commands", "channels"):
        labels = model[key]
        require(array(labels) and labels and all(type(x) is str for x in labels),
                f"invalid {key}")
    steps = model["steps"]
    require(array(steps) and integer(model["start"], len(steps)), "invalid states or start")
    n, width = len(steps), len(model["channels"])
    for row in steps:
        require(array(row, len(model["commands"])), "incomplete transition row")
        for cell in row:
            require(array(cell, 2) and integer(cell[0], n), "invalid transition")
            require(array(cell[1], width) and all(type(x) is int for x in cell[1]),
                    "invalid reply vector")
    require(array(model["receivers"]) and model["receivers"], "expected receivers")
    for r in model["receivers"]:
        fields(r, "name mask side")
        require(type(r["name"]) is str, "invalid receiver name")
        require(array(r["mask"]) and all(integer(i, width) for i in r["mask"]),
                "invalid receiver mask")
        require(array(r["side"], n) and all(type(x) is int for x in r["side"]),
                "invalid receiver context")


def reachable(steps, start):
    todo = [start]
    visited = {start}
    while todo:
        for target, _ in steps[todo.pop()]:
            if target not in visited:
                visited.add(target)
                todo.append(target)
    return sorted(visited)


def witness(steps, left, right, mask):
    """First shortest distinguishing word in command-index order, or None."""
    seen = {(left, right)}
    todo = deque([(left, right, [])])
    while todo:
        a, b, word = todo.popleft()
        for index, ((x, first), (y, second)) in enumerate(zip(steps[a], steps[b])):
            if any(first[c] != second[c] for c in mask):
                return word + [index]
            # Side information was given only at the cut. Never use later
            # context labels to prune a pair or to declare a difference.
            if x != y and (x, y) not in seen:
                seen.add((x, y))
                todo.append((x, y, word + [index]))
    return None


def colorable(graph, budget):
    """Try every legal placement in an old set or in one new unlabeled set."""
    if budget == 0:
        return not graph
    order = sorted(graph, key=lambda s: -len(graph[s]))
    groups = []

    def search(i):
        if i == len(order):
            return True
        v = order[i]
        for group in groups:
            if group.isdisjoint(graph[v]):
                group.add(v)
                if search(i + 1):
                    return True
                group.remove(v)
        # All unused colors are interchangeable under relabeling.
        if len(groups) < budget:
            groups.append({v})
            if search(i + 1):
                return True
            groups.pop()
        return False

    return search(0)


def verify(model, cert):
    """Raise ValueError for an invalid model, certificate, or optimality claim."""
    validate_model(model)
    fields(cert, "codes count bits edges")
    steps, receivers = model["steps"], model["receivers"]
    states = reachable(steps, model["start"])
    graph = {s: set() for s in states}
    count, bits = cert["count"], cert["bits"]
    codes, edges = cert["codes"], cert["edges"]
    require(integer(count, len(states) + 1) and count > 0, "invalid code count")
    require(type(bits) is int and bits == (count - 1).bit_length(), "incorrect width")
    require(array(codes, len(steps)), "one code per declared state required")
    for s, code in enumerate(codes):
        require(type(code) is int and (0 <= code < count if s in graph else code == -1),
                f"bad code for state {s}")
    require({codes[s] for s in states} == set(range(count)), "noncontiguous codes")
    require(array(edges), "expected edge list")
    for edge in edges:
        require(array(edge, 4) and all(type(i) is int for i in edge[:3])
                and array(edge[3]) and all(type(i) is int for i in edge[3]),
                "invalid edge or witness format")

    pos = 0
    for a, b in combinations(states, 2):
        for index, r in enumerate(receivers):
            if r["side"][a] != r["side"][b]:
                continue
            word = witness(steps, a, b, r["mask"])
            if word is None:
                continue
            require(pos < len(edges) and edges[pos] == [a, b, index, word],
                    f"incorrect conflict or witness at edge {pos}, pair {(a, b)}")
            require(codes[a] != codes[b], f"indistinguishable code for conflict {(a, b)}")
            graph[a].add(b)
            graph[b].add(a)
            pos += 1
            break
    require(pos == len(edges), "unexpected conflict edges")
    require(not colorable(graph, count - 1), "a smaller code alphabet works")


def unique_fields(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate JSON field")
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("certificate", type=Path)
    args = parser.parse_args()
    try:
        model, cert = (json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
                       for p in (args.model, args.certificate))
        verify(model, cert)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"PASS {cert['count']} codes, {cert['bits']} bits, {len(cert['edges'])} conflicts")


if __name__ == "__main__":
    main()
