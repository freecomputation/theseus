"""Concrete-state verification for signed(d) with a public handoff number.

The oracle enumerates small stage covers without relying on permutations,
a covering-array bound or the generator's encoding. The test imports the
solver only after defining the checks. Run python3 test46.py.
"""
from functools import lru_cache
from itertools import combinations

from models import signed


def require(condition, why):
    if not condition:
        raise ValueError(why)


def duties(model, block, terminal=False):
    """All possible receiver cells, including the zero-command case.

    A disagreement on any reply rules out this label even on the last
    transfer. A future label must contain a WHOLE cell at the next cut.
    """
    images = set()
    for receiver in model["receivers"]:
        cells = {}
        if terminal and len({tuple(out[k] for k in receiver["mask"])
                             for row in model["steps"] for _,out in row})==1:
            continue
        for state in block:
            z = receiver["side"][state]
            cells.setdefault(z, set()).add(state)
        todo = [frozenset(group) for group in cells.values()]
        seen = set()
        while todo:
            cell = todo.pop()
            if cell in seen:
                continue
            seen.add(cell)
            for a in range(len(model["commands"])):
                steps = [model["steps"][s][a] for s in cell]
                if len({tuple(out[k] for k in receiver["mask"]) for _, out in steps}) > 1:
                    return None
                todo.append(frozenset(t for t, _ in steps))
        images.update(seen)
    return frozenset(images)


def verify(d, r, cert):
    """Check feasibility of a stated budget, independently of optimality."""
    m = signed(d)
    require(isinstance(cert, dict), "expected a certificate")
    budget = cert.get("count")
    require(type(budget) is int and budget > 0, "invalid label count")
    if "bits" in cert:
        require(type(cert["bits"]) is int and cert["bits"] == (budget - 1).bit_length(),
                "inconsistent bit width")
    layers = cert.get("layers")
    require(isinstance(layers, list) and len(layers) == r, "wrong number of layers")
    pending = {frozenset([s]) for s in range(2*d)}
    for i, layer in enumerate(layers):
        require(isinstance(layer, list) and 1 <= len(layer) <= budget, "invalid layer size")
        carry = set()
        for row in layer:
            require(isinstance(row, list) and row, "empty block")
            require(all(type(s) is int and 0 <= s < 2*d for s in row), "invalid state")
            block = frozenset(row)
            require(len(row) == len(block), "duplicate state")
            images = duties(m, block, terminal=(i==r-1))
            require(images is not None, f"ambiguous observation at layer {i+1}")
            carry.update(images)
            pending = {cell for cell in pending if not cell <= block}
        require(not pending, f"uncovered cell at layer {i+1}")
        pending = carry


def maximal(sets):
    # Covering a set also discharges its subsets. No orbit assumptions.
    return frozenset(s for s in sets if not any(s < t for t in sets))


def brute(d, length):
    """Minimum uniform label counts at horizons 1 through length.

    Cover a demand by enumerating every block that contains it. Each choice
    discharges the sets it contains and adds all its concrete image duties
    for the next layer. Counts reset only at a change of layer. An impossible
    collection stays impossible when additional obligations are imposed.
    """
    m = signed(d)
    states = range(2*d)
    start = frozenset(frozenset([s]) for s in states)
    candidates = {}
    for n in range(1, 2*d+1):
        for row in combinations(states, n):
            block = frozenset(row)
            images = duties(m, block)
            if images is not None:
                candidates[block] = maximal(images)

    @lru_cache(None)
    def search(left, pending, slots, carry, limit):
        if not pending:
            return left == 1 or search(left-1, carry, limit, frozenset(), limit)
        if not slots:
            return False
        # Remove candidates that cannot be supported even in isolation.
        options = [(b, images) for b, images in candidates.items()
                   if left == 1 or search(left-1, images, limit, frozenset(), limit)]
        capacity = max((sum(s <= b for s in pending) for b, _ in options), default=0)
        if len(pending) > slots*capacity:
            return False
        target = max(pending, key=len)
        for block, images in reversed(options):
            if target <= block:
                after = frozenset(s for s in pending if not s <= block)
                need = maximal(carry | images) if left > 1 else frozenset()
                if search(left, after, slots-1, need, limit):
                    return True
        return False

    answer = [next(k for k in range(1, 2*d+1) if search(r, start, k, frozenset(), k))
              for r in range(1, length+1)]
    search.cache_clear()
    return answer


def controls():
    # Label by sign. It works for one transfer but the command toggling
    # only index zero makes the same two final labels inadequate.
    signs = [[0, 2], [1, 3]]
    full = [[0, 2], [1, 3], [0, 3], [1, 2]]
    verify(2, 1, {"count": 2, "layers": [signs]})
    verify(2, 2, {"count": 4, "layers": [signs, full]})
    bad = [
        (1, {"count": 2, "layers": [[[0, 1], [2, 3]]]}),
        (1, {"count": 2, "layers": [[[0, 2], [1]]]}),
        (2, {"count": 2, "layers": [signs, signs]}),
        (2, {"count": 3, "layers": [signs, full]}),
        (2, {"count": 4, "layers": [signs]}),
        (1, {"count": 2, "bits": 0, "layers": [signs]}),
        (1, {"count": 2, "layers": [[[0, 2], [1, 3, 4]]]}),
        (1, {"count": 2, "layers": [[[0, 0, 2], [1, 3]]]})
    ]
    for r, candidate in bad:
        try:
            verify(2, r, candidate)
        except ValueError:
            continue
        raise AssertionError("accepted invalid certificate")
    print("PASS", len(bad), "negative certificate controls")


def run():
    from horizon import solve_horizon
    controls()
    checked = 0
    for d in range(2, 15):
        exact = brute(d, 6) if d <= 4 else []
        if exact:
            print("BRUTE", d, *exact)
        for r in (range(1, max(5, len(exact))+1) if d<=6 else [2]):
            result = solve_horizon(d, r)
            verify(d, r, result)
            if exact:
                require(result["count"] == exact[r-1], f"nonminimal count at {(d,r)}")
            checked += 1
    print("PASS", checked, "layered plans, 18 direct minimum comparisons")


if __name__ == "__main__":
    run()
