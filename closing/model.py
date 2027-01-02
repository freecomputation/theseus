#!/usr/bin/env python3
"""Finite checks for criterion.md. No imports from the VM harness or codecs."""
from collections import Counter
from itertools import product


def check(value, explanation):
    if not value:
        raise AssertionError(explanation)


# Two-bit stream, four cursor positions, halt at 5. A left rotation by
# 5 swaps the two bits. No generation or arithmetic fields in the reply.
COMMANDS = tuple(product(range(4), range(2)))
START = (0, 0, 0, 0)


def step(state, command):
    g, c, s, d = state
    if g == 5:
        return state, None
    x, b = command
    c = (c + 1 + b) % 4
    s = ((s & 1) * 2 + s // 2) ^ ((x + g) % 4)
    d ^= x & 1
    return (g + 1, c, s, d), (c, s, d, g + 1 == 5)


def simulate(state, commands):
    replies = []
    for command in commands:
        state, out = step(state, command)
        replies.append(out)
    return state, tuple(replies)


def states_and_futures():
    visits = Counter()
    for length in range(1, 5):
        for history in product(COMMANDS, repeat=length):
            visits[simulate(START, history)[0]] += 1
    by_cut = Counter(g for g, c, s, d in visits)
    check(by_cut == {1: 8, 2: 24, 3: 32, 4: 32}, by_cut)
    check(sum(visits.values()) == 4680, 'missing prefixes')

    # Intern the exact vector of traces one test word at a time. Grouping by
    # (previous class, current trace) avoids storing all the previous traces.
    classes = dict.fromkeys(visits, 0)
    trajectories = 0
    for suffix in product(COMMANDS, repeat=4):
        indices = {}
        for q, old in classes.items():
            final, trace = simulate(q, suffix)
            check(final[0] == 5, 'unresolved suffix')
            classes[q] = indices.setdefault((old, trace), len(indices))
            trajectories += 1
    check(trajectories == 393216, trajectories)
    check(len(set(classes.values())) == 96, 'merged distinct states')
    print(f'Reduced service: {sum(visits.values())} prefixes, {trajectories} '
          'traces, 96 future classes (8, 24, 32, 32 by cut).')
    return classes


def observation_sets(classes):
    good = set()
    for mask in product((False, True), repeat=5):
        name = ''.join(k for k, include in zip('gcsdp', mask) if include)
        table = {}
        collisions = False
        for q, index in classes.items():
            g, c, s, d = q
            values = (g, c, s, d, s ^ d)
            view = tuple(v for v, include in zip(values, mask) if include)
            if table.setdefault(view, index) != index:
                collisions = True
        if not collisions:
            good.add(name)
    minimal = {a for a in good if not any(set(b) < set(a) for b in good)}
    check(good == {'gcsd', 'gcsp', 'gcdp', 'gcsdp'}, good)
    check(minimal == {'gcsd', 'gcsp', 'gcdp'}, minimal)
    print(f'Evidence: {len(good)}/32 sufficient subsets. Minimal: '
          + ', '.join(sorted(minimal)) + '.')


def trial(applied, decision, fence, dedup, late):
    # Snapshot before any delayed traffic. A duplicate may arrive in any
    # of the three gaps around the recovery action and acknowledgement.
    order = ['recover', 'ack']
    if late is not None:
        order.insert(late, 'old')
    count = applied
    for event in order:
        if event == 'ack':
            if count != 1:
                return False
        elif event == 'recover' and decision == 'S':
            continue
        elif event == 'old' and fence:
            continue
        elif not (dedup and count):
            count += 1
    return count == 1


def crash_checks():
    policies = schedules = accepted = 0
    for read, fence, dedup in product(range(2), repeat=3):
        winners = set()
        for policy in product('RS', repeat=2 if read else 1):
            policies += 1
            results = []
            for applied, late in product((0, 1), (None, 0, 1, 2)):
                action = policy[applied if read else 0]
                results.append(trial(applied, action, fence, dedup, late))
                schedules += 1
            if all(results):
                winners.add(''.join(policy))
                accepted += 1
        expected = set()
        if dedup:
            expected = {'RR', 'RS'} if read else {'R'}
        elif read and fence:
            expected = {'RS'}
        check(winners == expected, (read, fence, dedup, winners))
        print(f'read={read} fence={fence} dedup={dedup} safe policies: '
              + (', '.join(sorted(winners)) or 'none'))
    check((policies, schedules, accepted) == (24, 192, 7), 'coverage')
    print(f'{schedules} cases over {policies} policies, {accepted} safe '
          'in their respective configurations.')

    # Even with a fence, saving an independent receipt first or last
    # leaves two crash points with the same receipt and opposite needs.
    trials = 0
    for order in ('receipt effect', 'effect receipt'):
        for policy in product('RS', repeat=2):
            successful = []
            for cut in range(3):
                durable = order.split()[:cut]
                action = policy[int('receipt' in durable)]
                successful.append(trial(int('effect' in durable), action,
                                        True, False, None))
                trials += 1
            check(not all(successful), (order, policy))
    check(trials == 24, trials)
    print('Separate writes: both orders, 24 cases, no safe policy.')


def full_count():
    # Count from the formula, not enumeration of the 32-bit service.
    counts = [min(g + 1, 8) * (1 << 32) * (1 if g == 1 else 2)
              for g in range(1, 101)]
    total = sum(counts)
    check(total == 6682969112576, total)
    print(f'Full + device formula: {total} active classes, '
          f'{(total - 1).bit_length()} fixed bits.')


if __name__ == '__main__':
    observation_sets(states_and_futures())
    crash_checks()
    full_count()
