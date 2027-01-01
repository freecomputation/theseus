"""Independent small-model oracles and negative controls for Experiment 44."""
import argparse
from copy import deepcopy
from itertools import combinations, product

if __package__:
    from .check import verify
    from .compile44 import solve, refute
else:
    from check import verify
    from compile44 import solve, refute

if not __debug__:
    raise SystemExit("Enable Python assertions")


def rejects(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("accepted a malformed instance")


def replay(model, codes, bad):
    r = model["receivers"][bad["receiver"]]
    assert r["name"] == bad["receiver_name"]
    for branch in ("left", "right"):
        s = model["start"]
        for a in bad[branch + "_prefix"]:
            s = model["steps"][s][a][0]
        assert s == bad[branch + "_state"]
        assert r["side"][s] == bad["side"] and codes[s] == bad["code"]
        out = []
        for a in bad["word"]:
            s, reply = model["steps"][s][a]
            out.append([reply[i] for i in r["mask"]])
        assert out == bad[branch + "_outputs"]
    assert bad["left_outputs"][:-1] == bad["right_outputs"][:-1]
    assert bad["left_outputs"][-1] != bad["right_outputs"][-1]


def graph_model(n, edges):
    # A cyclic counter makes every vertex reachable. Each receiver is
    # uncertain only about the endpoints of its own edge.
    receivers = []
    for a, b in edges:
        side = list(range(n))
        side[b] = a
        receivers.append({"name": f"r{a}_{b}", "mask": [0], "side": side})
    return {"commands": ["next"], "channels": ["id"], "start": 0,
            "steps": [[[((s + 1) % n), [s]]] for s in range(n)],
            "receivers": receivers or [{"name": "r", "mask": [0], "side": list(range(n))}]}


def graphs():
    tested = 0
    for n in range(1, 6):
        pairs = list(combinations(range(n), 2))
        for mask in range(1 << len(pairs)):
            edges = [pair for i, pair in enumerate(pairs) if mask >> i & 1]
            model = graph_model(n, edges)
            cert = solve(model)
            verify(model, cert)
            assert cert["edges"] == [[a, b, j, [0]] for j, (a, b) in enumerate(edges)]
            # Brute force all labeled functions, using neither tool's search.
            minimum = next(k for k in range(1, n + 1)
                           if any(all(colors[a] != colors[b] for a, b in edges)
                                  for colors in product(range(k), repeat=n)))
            assert cert["count"] == minimum
            assert refute(model, cert["codes"]) is None
            if minimum > 1:
                narrow = [c % (minimum - 1) for c in cert["codes"]]
                replay(model, narrow, refute(model, narrow))
            tested += 1
    assert tested == 1099
    print("PASS 1099 labeled graphs, all orders 1 through 5")


def delayed():
    # State 3 is unreachable. The first receiver learns no side difference
    # at the cut (0,1). After one step its context would be different,
    # but this receiver gets the context only once. A second receiver can
    # distinguish the same pair immediately. The certificate must name
    # the first conflicting receiver, even if it needs a longer experiment.
    first = {"name": "first", "mask": [0], "side": [4, 4, 9, 9]}
    second = {"name": "second", "mask": [1], "side": [0, 0, 0, 0]}
    model = {"commands": ["x", "y"], "channels": ["f", "a"], "start": 0,
             "steps": [[[min(s + 1, 3) if s != 2 else 2, [int(s == 2), s]]
                        for _ in range(2)] for s in range(4)],
             "receivers": [first, second]}
    c = solve(model)
    verify(model, c)
    assert c == {"codes": [0, 1, 2, -1], "count": 3, "bits": 2,
                 "edges": [[0, 1, 0, [0, 0]], [0, 2, 1, [0]], [1, 2, 1, [0]]]}
    for pair in product(range(2), repeat=3):
        codes = list(pair) + [-1]
        replay(model, codes, refute(model, codes))
    # Even a correctly recomputed width cannot justify unnecessary colors.
    only_first = model | {"receivers": [first]}
    optimal = solve(only_first)
    assert optimal["count"] == 2
    verify(only_first, optimal)
    rejects(verify, only_first, c | {"edges": c["edges"][:1]})
    empty = model | {"receivers": [first | {"mask": []}]}
    zero = solve(empty)
    assert zero == {"count": 1, "bits": 0, "codes": [0, 0, 0, -1], "edges": []}
    verify(empty, zero)
    for invalid in ({"codes": [0, 1, 2, 3]}, {"codes": [0, True, 2, -1]},
                    {"bits": 1}, {"bits": 2.0}, {"count": 4}, {"extra": 0},
                    {"edges": c["edges"][1:]}, {"edges": c["edges"][::-1]}):
        rejects(verify, model, c | invalid)
    for edge in ([0, 1, 1, [0]], [0, 1, 0, []], [0, 1, 0, [0]],
                 [0, 1, 0, [1, 0]], [0, 1, 0, [0, 0, 0]], [0, 1, 0, [False, 0]]):
        rejects(verify, model, c | {"edges": [edge] + c["edges"][1:]})
    rejects(verify, only_first, optimal | {"codes": [0, 0, 1, -1]})
    rejects(refute, model, [0, 1, -1, -1])
    invalid = deepcopy(model)
    invalid["steps"][3][0][0] = 4
    rejects(solve, invalid)
    rejects(verify, invalid, c)
    print("PASS delayed replies, observer priority, zero bits, unreachable rows, mutations")


def small_machines():
    # Two states imply a direct oracle. If both reply rows agree, any
    # sequence agrees regardless of which of the two successors is reached.
    r = {"name": "R", "mask": [], "side": [0, 0]}
    model = {"commands": ["x", "y"], "channels": ["f", "h", "a"], "start": 0,
             "steps": None, "receivers": [r]}
    cells = [[n, [a, b, c]] for n, a, b, c in product(range(2), repeat=4)]
    masks = [[k for k in range(3) if j & (4 >> k)] for j in range(8)]
    tested = 0
    for a, b, c, d in product(range(16), repeat=4):
        model["steps"] = [[cells[a], cells[b]], [cells[c], cells[d]]]
        for bits, r["mask"] in enumerate(masks):
            cert = solve(model)
            verify(model, cert)
            if max(a, b) < 8:
                assert cert["codes"] == [0, -1] and cert["edges"] == []
            elif ((a ^ c) | (b ^ d)) & bits:
                assert cert["count"] == 2
                assert cert["edges"] == [[0, 1, 0, [0 if (a ^ c) & bits else 1]]]
            else:
                assert cert["codes"] == [0, 0] and cert["edges"] == []
            tested += 1
    assert tested == 524288
    print("PASS 65536 two-state machines x 8 masks = 524288 contracts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="also test all 524288 contracts")
    args = parser.parse_args()
    delayed()
    graphs()
    if args.all:
        small_machines()
