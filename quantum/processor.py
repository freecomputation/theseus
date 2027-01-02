#!/usr/bin/env python3
"""Experiment 47. Offline by default. See hardware.md before using --submit.

No option: exhaustive channel composition with a static Aer noise model.
--sample: run a fixed, paired schedule on a local fake backend.
--submit: one explicit IBM Runtime hardware job, no account discovery or retry.
"""
import argparse
import csv
from datetime import datetime, timezone
from itertools import product
import json
import math
from pathlib import Path
from random import Random
import sys

import numpy as np
import qiskit
from qiskit import QuantumCircuit
from qiskit.transpiler import generate_preset_pass_manager
import qiskit_aer
from qiskit_aer.noise import NoiseModel
import qiskit_ibm_runtime as runtime
from qiskit_ibm_runtime.fake_provider import FakeManilaV2

import theseus_qubit as relay

WORDS = sorted(relay.closure(relay.operations(3),3).values())
INPUTS = [f'{x:03b}' for x in range(8)]
SHOTS = 16
PAIRS = 1024
SEED = 47001


def target(bits, j, first, second):
    values = list(map(int,bits))
    for op in first+second:
        if op == 'F':
            values[0] ^= 1
        elif op == 'S':
            values[0],values[1] = values[1],values[0]
        elif op == 'R':
            values = values[-1:]+values[:-1]
        else:
            raise ValueError(op)
    return values[j]


def blocks(bits,j,first,second):
    theta,phi,stages,read = relay.chain_plan(bits,j,[first,second])
    p = QuantumCircuit(1)
    p.ry(theta,0)
    p.rz(phi,0)
    parts = [p]
    for ops in stages+[read]:
        c = QuantumCircuit(1)
        for g in ops:
            {'S':c.s, 'H':c.h}[g](0)
        parts.append(c)
    return parts


def circuit(settings, mask):
    out = QuantumCircuit(1,1)
    for i,part in enumerate(blocks(*settings)):
        if i:
            out.barrier()
            if mask[i-1]=='1':
                out.z(0)
            out.barrier()
        out.compose(part, inplace=True)
    out.measure(0,0)
    return out


def matched_expectations(sim, measure, pm):
    """Check the sampled inputs and actual fixed masks with the wire-0 model.

    Compile complete circuits, without their final measurement. The saved
    superoperators act on |0><0|. Apply the readout matrix once, at the end.
    This computes expectations, with no new sampled outcomes.
    """
    plans = schedule()
    batch = [circuit(settings, mask) for _, _, settings, mask in plans]
    for c in batch:
        c.remove_final_measurements(inplace=True)
    batch = pm.run(batch, num_processes=1)
    for c in batch:
        c.save_superop()
    result = sim.run(batch, shots=1).result()
    if not result.success:
        raise ValueError(result.status)
    scores = {'intact': [], 'scrambled': []}
    for i, (_, arm, settings, _) in enumerate(plans):
        pop = result.data(i)['superop'].data[[0, 3], 0].real
        p = pop @ measure
        if np.min(p) < -1e-9 or not np.isclose(p.sum(), 1):
            raise ValueError('Invalid matched probabilities')
        scores[arm].append(p[target(*settings)])
    if any(len(rows) != PAIRS for rows in scores.values()):
        raise ValueError('Missing scheduled inputs')
    return {arm: float(np.mean(rows)) for arm, rows in scores.items()}


def model():
    # Separate preparation, relay 1, relay 2 and readout-basis change.
    # No across-stage optimization. No assumed waiting time between gates.
    b = FakeManilaV2()
    noise = NoiseModel.from_backend(b)
    print('SIMULATION. No submission. Aer superoperators, native gate errors and assignment errors.')
    print('SDKs:',qiskit.__version__,qiskit_aer.__version__,runtime.__version__,np.__version__)
    print('Snapshot:', b.name, b.properties().last_update_date.isoformat())
    parts = [blocks(x,0,'','')[0] for x in INPUTS]
    parts.extend(blocks('000',0,k,'')[1] for k in WORDS)
    parts.extend(blocks('000',0,'',k)[2] for k in WORDS)
    parts.extend(blocks('000',j,'','')[3] for j in range(3))
    # All qubits in this snapshot use the same native one-qubit instruction set.
    pm = generate_preset_pass_manager(optimization_level=0,
            basis_gates=['rz','sx','x'],seed_transpiler=47)
    compiled = pm.run(parts,num_processes=1)
    ids = np.array(list(product(range(8),range(48),range(48),range(3))))
    x,a,d,j = ids.T
    truth = np.array([target(INPUTS[u],v,WORDS[m],WORDS[n]) for u,m,n,v in ids])
    print('Cases:', len(truth), 'truth ones:',truth.sum())
    print('Qubit   assignment_error    intact     middle_Z     all_Z')
    for qubit in [None]+list(range(b.num_qubits)):
        if qubit is None:
            sim = qiskit_aer.AerSimulator(method='superop', max_parallel_threads=2)
            measure = np.eye(2)
        else:
            # Project the full native noise model onto this one wire only.
            one = NoiseModel()
            for entry in noise.to_dict()['errors']:
                if entry['gate_qubits'] != [(qubit,)]:
                    continue
                if entry['type']=='qerror':
                    one.add_quantum_error(qiskit_aer.noise.QuantumError.from_dict(entry),
                                          entry['operations'],[0])
            measure, = [np.array(e['probabilities']) for e in noise.to_dict()['errors']
                        if e['type']=='roerror' and e['gate_qubits']==[(qubit,)]]
            sim = qiskit_aer.AerSimulator(method='superop',noise_model=one, max_parallel_threads=2)
        batch = [c.copy() for c in compiled]
        for c in batch:
            c.save_superop()
        result = sim.run(batch,shots=1).result()
        if not result.success:
            raise ValueError(result.status)
        ops = np.array([result.data(n)['superop'].data for n in range(len(batch))])
        def evaluate(retentions):
            state = ops[x,:,0].copy()
            for matrices,t in zip([ops[8+a],ops[56+d],ops[104+j]],retentions):
                state[:,1:3] *= t
                state = np.einsum('bij,bj->bi',matrices,state)
            p = state[:,[0,3]].real @ measure
            if np.min(p) < -1e-9 or not np.allclose(p.sum(axis=1),1):
                raise ValueError('Nonphysical probabilities')
            return float(p[np.arange(len(p)),truth].mean())
        scores = [evaluate(t) for t in [(1,1,1),(1,0,1),(0,0,0)]]
        if qubit is None:
            refs = [.5+k/(54*math.sqrt(3)) for k in [18,9,1]]
            if not np.allclose(scores,refs,atol=1e-10,rtol=0):
                raise ValueError((scores,refs))
        label = 'ideal' if qubit is None else str(qubit)
        print(f'{label:6s}        {(1-np.trace(measure)/2):.6f}',*(f'{v:11.6%}' for v in scores))
        if qubit == 0:
            matched = matched_expectations(sim, measure, pm)
    print('Same 1,024 pairs as the saved sample. Wire 0 model expectations with fixed masks:')
    for arm, score in matched.items():
        print(f'  {arm}: {score:.6%}')


def schedule():
    rng = Random(SEED)
    plans = []
    for k in range(PAIRS):
        settings = (rng.choice(INPUTS),rng.randrange(3),rng.choice(WORDS),rng.choice(WORDS))
        for arm, mask in [('intact','000'),('scrambled',f'{rng.randrange(8):03b}')]:
            plans.append((k,arm,settings,mask))
    rng.shuffle(plans)
    return plans


def sample(args):
    real = args.submit
    path = args.output
    if path is None:
        raise ValueError('Choose a fresh output directory with --output.')
    if path.exists():
        raise FileExistsError('Choose a fresh directory, previous run will not be overwritten.')
    if real:
        if not (args.account and args.instance and args.backend):
            raise ValueError('Specify saved account name, instance CRN and device explicitly.')
        service = runtime.QiskitRuntimeService(name=args.account,instance=args.instance)
        backend = service.backend(args.backend,instance=args.instance)
        if (backend.configuration().simulator or not backend.status().operational
                or not isinstance(backend,runtime.IBMBackend)):
            raise ValueError('Expected an operational physical IBM backend')
    else:
        backend = FakeManilaV2()
    if not 0 <= args.qubit < backend.num_qubits:
        raise ValueError('Invalid physical qubit index')
    plans = schedule()
    pm = generate_preset_pass_manager(optimization_level=0,backend=backend,
                                      initial_layout=[args.qubit],seed_transpiler=47)
    circuits = pm.run([circuit(settings,mask) for _,_,settings,mask in plans],num_processes=1)
    for c in circuits:
        if c.count_ops().get('barrier')!=6 or c.count_ops().get('measure')!=1:
            raise ValueError('Unexpected circuit boundary or measurement')
        if any(c.find_bit(q).index!=args.qubit for op in c.data for q in op.qubits):
            raise ValueError('Unexpected wire')
    path.mkdir(parents=True)
    # Write the complete schedule before submission. Missing jobs are never scores.
    meta = {'kind':'IBM QPU' if real else 'SIMULATION', 'backend':backend.name,
            'wire':args.qubit, 'seed':SEED,'pairs':PAIRS,'shots_per_circuit':SHOTS,
            'qiskit':qiskit.__version__,'aer':qiskit_aer.__version__,
            'runtime':runtime.__version__,'python':sys.version.split()[0]}
    if real:
        meta['utc']=datetime.now(timezone.utc).isoformat()
    def record():
        (path/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
    record()
    with (path/'schedule.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['row','pair','arm','bits','query','first','second','z_mask','target'])
        for idx,(pair,arm,settings,mask) in enumerate(plans):
            w.writerow([idx,pair,arm,*settings,mask,target(*settings)])
    print(meta['kind'],backend.name,'wire',args.qubit,'circuits',len(plans),flush=True)
    if real:
        job = runtime.SamplerV2(mode=backend).run(circuits,shots=SHOTS)
        meta['job_id']=job.job_id()
        print('Job ID',meta['job_id'],flush=True)
        record()
        result = [r.data.c.get_counts() for r in job.result()]
    else:
        # Batch once. Seeding separate per-circuit jobs with the same seed
        # would reuse the same pseudorandom draws across different inputs.
        sim = qiskit_aer.AerSimulator.from_backend(backend, max_parallel_threads=2)
        local = sim.run(circuits,shots=SHOTS,seed_simulator=SEED).result()
        if not local.success or len({r.seed_simulator for r in local.results})!=len(plans):
            raise ValueError('Simulation failed or reused seeds')
        result = local.get_counts()
    if len(result)!=len(plans):
        raise ValueError('Missing circuits')
    wins = {'intact':0,'scrambled':0}
    with (path/'counts.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['row','n0','n1'])
        for idx,(counts,(_,arm,settings,_)) in enumerate(zip(result,plans)):
            if set(counts)-{'0','1'} or sum(counts.values())!=SHOTS:
                raise ValueError('Unexpected raw counts')
            w.writerow([idx,counts.get('0',0),counts.get('1',0)])
            wins[arm] += counts.get(str(target(*settings)),0)
    meta['wins'] = wins
    meta['status'] = 'complete'
    record()
    for label,v in wins.items():
        print(label,v,'/',SHOTS*PAIRS,f'{v/(SHOTS*PAIRS):.6%}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--sample',action='store_true',help='local simulation only')
    group.add_argument('--submit',action='store_true',help='submit one real job, may incur cost')
    p.add_argument('--account')
    p.add_argument('--instance')
    p.add_argument('--backend')
    p.add_argument('--qubit',type=int,default=0)
    p.add_argument('--output',type=Path)
    args = p.parse_args()
    if args.sample or args.submit:
        sample(args)
    else:
        model()


if __name__=='__main__':
    main()
