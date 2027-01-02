# Experiment 47 · Can a qubit improve a handoff?

Free Computation · 1 January 2027

[Interactive article](https://freecomputation.org/quantum.html) · [Research note (PDF)](Theseus-Quantum-Relay.pdf) · [Proofs](proof.md) · [Test record](results47.txt) · [Processor study](hardware.md) · [Ion data](archive.md)

**Yes for a single guess with errors allowed. No for exact recovery of all three possible answers from one unassisted qubit.** With two blind updates, the best one-bit protocol scores 58.3333%. The best ideal one-qubit protocol scores 69.2450%. To guarantee a correct response whichever index is chosen requires eight distinguishable messages, or three bits or three qubits. The protocol has no prior entanglement or extra communication.

**Hardware status.** No physical processor job was submitted. We ran the new circuit in software and analyzed measurements from other laboratories separately. There is no evidence here that the ordinary memory of a QEMU guest supplied a hidden quantum channel.

## What is being handed off?

[Experiment 46](../continuity/horizon.md) found that a blind service might need a whole row of hypothetical answers to a question whose index it does not know. Start this experiment with a uniformly random three-bit row. Each relay independently receives a uniformly random reordering of the positions and an independent fair flip instruction for each position. This gives 48 possible updates. Each relay sees only its instruction, the public protocol and the incoming message. Only the reader gets the independent random query. There is one answer and the trial ends.

For example, start with 010, swap the first two positions and flip the last one. The updated row is 101. A further flip of the first position gives 001. If the reader asks for the last position it must guess 1. The encoder and relays never get to tailor the message to the question.

We fix the number of relays in advance. Two relays mean three message links. The calculations allow local randomness and input-independent shared classical coins. They exclude retained transcripts, timing signals, discarded trials, feedback and shared entanglement. The earlier experiment demanded exact output for every legal future. This different contract asks how often a guess can be right.

| Relays | Best bit | Best ideal qubit |
|---:|---:|---:|
| 0 | 75.0000% | 78.8675% |
| 1 | 66.6667% | 73.5702% |
| 2 | 58.3333% | 69.2450% |
| 3 | 55.5556% | 65.7135% |
| 4 | 52.7778% | 62.8300% |
| 8 | 50.3086% | 55.7022% |

The qubit preserves more predictive information in this game. Both limits approach chance. In contrast, with just two possible positions a square encoding supports any number of ideal signed updates at 85.3553% accuracy on the one final query. [The proof](proof.md) gives the channel bounds, constructions, assumptions and zero-error argument.

## What we tested

1. [Reference implementation](theseus_qubit.py). Checks the group action, two- and three-index circuits, reflection and parity controls, then propagates complete distributions through zero to eight relays. The final sections also reproduce the earlier research note's separate photon and flux-qubit comparisons.
2. [Independent implementation](independent.py). Constructs the actions on integers, checks the classical optima using rational arithmetic and parses all 55,296 two-relay OpenQASM outputs. It checks whether the preparation, each update and the readout depend only on the permitted inputs. The checker verifies every pair of distinct words can be separated by a possible future question.
3. [Coherence control](proof.md#two-relay-dephasing-control). Removing phase on the middle link alone gives 59.6225%. The outer links remain quantum. Removing phase on every link gives 51.0692% for the same gates. A score above 58.3333% alone does not identify which link preserved coherence.
4. [Processor model](hardware.md). We evaluated all inputs on five simulated wires and sampled 32,768 shots in a paired, randomized circuit schedule. The archived noise model predicts 65.42%–68.64% with the phase intact. Raw counts and the scoring script are included.
5. [Physical comparison](archive.md). We extracted 92 rows from four published ion runs. Two preparations with the same gates in different orders gave 379 and 381 ones in 770 trials each. After the same additional Y rotation, the counts were 761 and 1. The measured endpoint can hide a distinction that affects the next operation. This retrospective result and a separate modulo-four replay do not implement the random signed relay.

## Reproduce without network or quantum access

From the repository root, use Python 3.9 or later. The standard-library checks do not contact a provider.

```sh
cd quantum
python3 theseus_qubit.py
python3 independent.py --all-qasm
python3 ion.py
python3 audit_counts.py
```

The first three outputs in order form [results47.txt](results47.txt). The fourth reads the stored simulation counts and reproduces [sample47.txt](sample47.txt). Run `python3 check.py` to compare the records and verify the rejection controls. [Hardware instructions](hardware.md) cover optional Qiskit installation, model replay and physical calibration.

### Generate a single calibration circuit

```sh
python3 theseus_qubit.py --qasm 01 FSR 1
python3 theseus_qubit.py --chain-qasm 010 2 SRF RF
```

The second command emits the [three-index circuit](examples/three.qasm) for word 010, query 2 and two relays. The first emits a [two-index example](examples/two.qasm). F flips position zero, S swaps the first two and R rotates indices forward by one. Each argument after the three-index query is one relay's command word. The empty string is the identity. A single compiled job can expose all inputs to the controller, so these examples are calibration tools.

## Scope and sources

The note is the original mathematical companion. This directory adds the independent circuit checks, dephasing law, device model, raw sampled counts and ion-data analysis. The related literature and derivations are linked in [proof.md](proof.md) and [archive.md](archive.md). The code cites the original sources for each dataset. This study makes no priority claim. Software follows the [repository license](../LICENSE). Third-party measurements retain their source attribution.
