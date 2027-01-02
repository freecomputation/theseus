"""Exact public-stage handoff schedules for the signed family of Experiment 46."""
import argparse
from functools import lru_cache
from itertools import combinations,product
import json


@lru_cache(None)
def pair_columns(rows):
    """Largest binary strength-two column set for 1..6 rows.

    Normalize the first row to 0 by independently complementing columns.
    Each remaining column must contain 0 and 1 at least twice to have a
    partner. Two columns are adjacent if all four intersections occur.
    """
    if not 1<=rows<=6:
        raise ValueError('small array oracle has 1..6 rows')
    choices=[i for i in range(0,1<<rows,2) if 2<=i.bit_count()<=rows-2]
    best=[0]  # A single column has no pair constraints.

    def visit(chosen,rest):
        nonlocal best
        if len(chosen)>len(best):
            best=chosen
        while len(chosen)+len(rest)>len(best):
            x=rest.pop()
            # A common zero exists in the first row.
            visit(chosen+[x],[y for y in rest if x&y and x&~y and y&~x])
    visit([],choices)
    return tuple(best)


def lower_bound(d,budget):
    """Return a necessary-condition violation for any suboptimal test budget."""
    if budget<=0:
        return 'empty alphabet'
    t=(2*d+budget-1)//budget
    if t>d:
        return 'opposite signs collide'
    if 2**t>budget:
        return 'missing signs on fixed indices'
    if t>=2:
        # Fix a least frequent pattern in t-2 columns. Every pair of the
        # remaining columns must still realize all four values on those rows.
        rows=budget//(1<<(t-2))
        if rows<=6 and len(pair_columns(rows))<d-t+2:
            return 'insufficient pair coverage in one slice'
    return None


def two(d):
    if d==2:
        return [[[s] for s in range(4)] for _ in range(2)]
    # Each first label covers two distinct indices. The final labels are
    # rows of a strength-two covering array. Any signed pair fits one row.
    states=[2*i+b for b in (0,1) for i in range(d)]
    initial=[states[j:j+2] for j in range(0,len(states),2)]
    rows=max(d,4 if d==3 else 5 if d==4 else 6)
    if rows<=6:
        columns=pair_columns(rows)[:d]
    else:
        # Each selected column contains row 0 and two other rows. Any
        # distinct pair intersects and misses at least one common row.
        columns=[1|(1<<i)|(1<<j) for i,j in combinations(range(1,rows),2)][:d]
    final=[[2*i+((x>>r)&1) for i,x in enumerate(columns)] for r in range(rows)]
    if lower_bound(d,rows-1) is None:
        raise ValueError('this construction has no matching lower bound')
    return [initial,final]


def solve_horizon(d,r):
    if type(d) is not int or d<2 or type(r) is not int or r<1:
        raise ValueError('need d >= 2 and a positive number of handoffs')
    if r==1:
        layers=[[[2*i+b for i in range(d)] for b in (0,1)]]
    elif r==2:
        if d>14:
            raise ValueError('two-stage exact construction validated only for d <= 14')
        layers=two(d)
    else:
        layers=[[[s] for s in range(2*d)] for _ in range(r)]
    count=max(map(len,layers))
    return dict(count=count,bits=(count-1).bit_length(),layers=layers)


def extend(d,r):
    # Keep all earlier label meanings. Only add a final family of all
    # full signed assignments. This construction is intentionally exponential.
    if (d,r) not in ((3,1),(4,1),(3,2)):
        raise ValueError('the live extension controls use (3,1), (4,1), (3,2)')
    original=solve_horizon(d,r)
    full=[[2*i+b for i,b in enumerate(row)] for row in product(range(2),repeat=d)]
    return dict(count=2**d,bits=d,layers=original['layers']+[full])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('d',type=int)
    parser.add_argument('r',type=int)
    parser.add_argument('--extend',action='store_true',help='preserve the r old layers and add one more')
    args=parser.parse_args()
    print(json.dumps((extend if args.extend else solve_horizon)(args.d,args.r),indent=2))
