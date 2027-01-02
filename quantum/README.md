# Experiment 47 · Guessing one bit after two blind updates

Free Computation · 1 January 2027

[Interactive article](https://freecomputation.org/quantum.html) · [Research note (PDF)](Theseus-Quantum-Relay.pdf) · [Proofs](proof.md) · [Test record](results47.txt) · [Processor study](hardware.md) · [Ion data](archive.md)

**What the result establishes.** In this communication game, sending one ideal qubit per link raises the best mean accuracy on one late question from 58.33% to 69.25%. The 10.91 percentage point gap uses unrounded values. The argument assumes uniform independent inputs, no side channels and no shared entanglement.

**What remains unproved.** We did not preserve or transfer a running computation. We found no evidence of quantum storage in an ordinary classical bit. There was no live quantum processor run. The [simulation](hardware.md) checks the circuit implementation under assumed noise. The [archived measurements](archive.md) come from different experiments.

## Why the distinction matters

[Experiment 46](../continuity/horizon.md) required exact replies to every legal future command. With three indices there are six possible true states. A plan for three handoffs needs six labels at peak. Extending an optimal two-handoff plan can instead require eight. Here the sender starts with one of eight complete three-bit words and the reader answers once. Neither accuracy figure changes the earlier result.

For exact answers in this new game, every link would need eight distinguishable messages, or three classical bits or three unassisted qubits. Any two distinct words differ at a position that the reader might ask about. [The proof](proof.md#zero-error-at-any-horizon) explains why this forces orthogonal quantum states even when the reader will ask only once.

## What is being handed off?

Start with a uniformly random three-bit word. Each relay independently receives a uniformly random reordering of the positions and an independent fair flip instruction for each position. This gives 48 possible updates. Each relay sees only its instruction, the public protocol and the incoming message. Only the reader gets the independent random query. There is one answer and the trial ends.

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

Both means approach chance as the number of relays grows. The [two-index case](proof.md#two-indices) is a separate game. The 75% bit and 87.5% three-symbol comparisons on page 2 of the [original note](Theseus-Quantum-Relay.pdf) are direct sender-to-reader scores with zero relays.

## A case where the ideal circuit usually fails

Start at `000`. Let the first relay do nothing. Ask for the last bit after the second relay. The answer is always `0` in the two cases below.

| Second instruction | Updated word | Fixed classical rule | Ideal circuit probability of a correct answer |
|---|---|---|---:|
| Do nothing | 000 | 0 | 78.87% |
| Swap the first two positions | 000 | 0 | 21.13% |

The swap leaves the word unchanged. The chosen gate exchanges two measurement axes and reverses the third, which is the axis the reader needs. This published circuit scores 21.13% on 9,216 cases and 78.87% on 46,080. Its optimal **mean** is no guarantee for an individual input. [Derivation and reproducer](proof.md#why-the-same-answer-can-have-different-odds).

## Evidence and checks

1. **Uniform game.** The [reference program](theseus_qubit.py) propagates distributions. A [second implementation](independent.py) computes classical optima using exact fractions and checks all 55,296 exported circuits. The fixed classical rule wins 32,256 cases. These are internal cross-checks. The analytic bounds rely on the [proof](proof.md).
2. **Phase control.** The fixed circuit scores 59.62% if only the middle link is completely dephased and 51.07% if every link is. The outer links alone can leave the score above 58.33%. A high average cannot tell us which individual link retained coherence.
3. **Fixed simulation sample.** On the same 1,024 draws, the classical rule scores 59.18% and the ideal circuit averages 70.58% in expectation. A noisy software simulation scores 68.82% without added flips and 51.22% with randomized flips. [Method and matched comparison](hardware.md#paired-shot-simulation) · [Record](sample47.txt).
4. **Separate physical examples.** The photon, flux-qubit and ion observations involve other protocols. The [ion analysis](archive.md) includes a six-state classical explanation of the ideal readout pattern. None of those datasets measures the performance of this relay.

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

The note is the original mathematical companion. This directory adds circuit checks, dephasing law, device model, raw sampled counts and ion-data analysis. The related literature and derivations are linked in [proof.md](proof.md) and [archive.md](archive.md). The code cites the original sources for each dataset. This study makes no priority claim. Software follows the [repository license](../LICENSE). Third-party measurements retain their source attribution.
