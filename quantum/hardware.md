# Experiment 47 · Processor record and physical test plan

[Result](README.md) · [Mathematical model](proof.md) · [Processor runner](processor.py) · [Archived ion measurements](archive.md)

**Execution status on 1 January 2027.** No authorized physical backend was available. There is no live job ID and there are zero new QPU shots. The experiments below used Qiskit Aer on a CPU. The physical backend submission branch is provided for reproduction and has not been tested on a live service. The [separate archive analysis](archive.md) uses other researchers' real measurements of different circuits.

## Full enumeration with a static device model

We used the [IBM fake provider](https://quantum.cloud.ibm.com/docs/en/api/qiskit-ibm-runtime/fake-provider) supplied with Qiskit IBM Runtime 0.53.0. Its FakeManilaV2 snapshot reports 27 May 2024. These parameters mimic a past device. They do not characterize a current processor.

We decomposed each stage to RZ, SX and X at optimization level zero. For each of the five wires, the code projects Aer’s backend noise model onto the one-qubit instructions for that wire. It calculates the noisy channel of each of the 8 preparations, 48 first updates, 48 second updates and 3 measurement rotations with the Aer superoperator method. It composes those channels over every one of the 55,296 cases and applies the model’s assignment-error matrix once. The same computation without noise reproduces the analytic values to absolute tolerance 1e-10.

| Simulated wire | Assignment error | No extra flips | Dephase middle link | Dephase all links |
|---|---:|---:|---:|---:|
| Ideal | 0 | 69.2450% | 59.6225% | 51.0692% |
| 0 | 3.53% | 67.8569% | 58.9285% | 50.9925% |
| 1 | 2.19% | 68.3284% | 59.1643% | 51.0192% |
| 2 | 9.64% | 65.4199% | 57.7105% | 50.8586% |
| 3 | 1.44% | 68.6445% | 59.3225% | 51.0366% |
| 4 | 1.86% | 68.4645% | 59.2326% | 51.0269% |

[Numerical record](model47.txt). These are model expectations. Dephasing explicitly zeros the off-diagonal entries in the Z basis on selected links. We assume independent gate noise, ideal initialization, no additional idle time at the boundaries, and no correlated control errors or drift. No wiring between separate machines is modeled.

## Paired shot simulation

We sampled 1,024 cases with replacement from the uniform game using seed 47001. They include 1,012 distinct combinations of word, updates and query. The same cases are used for both arms on simulated wire 0. Each circuit has 16 shots. We shuffled all 2,048 circuits before running them.

The `intact` arm has the modeled gate and readout errors and no extra phase flips. In the `scrambled` arm, each of the three links independently gets I or Z with equal probability. Each mask is fixed across all 16 repetitions. In 131 of the 1,024 controls the mask is the identity on all three links. All controls are retained. Dephasing describes the average over possible masks. Each individual Z gate is a reversible operation.

### Compare like with like

| Protocol | Uniform mean over 55,296 cases | Expected or deterministic score on the 1,024 draws | Simulated shot result on those draws |
|---|---:|---:|---:|
| Fixed classical bit rule | 58.3333% | 606/1,024 = 59.1797% | — |
| Fixed ideal qubit circuit | 69.2450% | 70.5794% | — |
| Wire 0, no extra flips | 67.8569% | 69.0943% | 11,276/16,384 = 68.8232% |
| Wire 0, randomized flips | 50.9925% | 51.4122% | 8,392/16,384 = 51.2207% |

The first column weights every input equally and averages over all masks for the randomized control. The middle column weights each sampled pair once and uses the actual control masks. The final column counts sampled outcomes. The bit rule and ideal circuit attain the respective uniform optima. They were fixed before this comparison. **58.33% is an upper bound on the uniform mean.** A single fixed sample can give that same rule a higher or lower score. No optimization over the public sample was performed.

[The scorer](audit_counts.py) applies the majority rule and interprets the ideal circuit on each sampled input. [The model](processor.py) also compiles the full scheduled circuits without the final measurement, propagates the starting state through the wire 0 noise model and applies the assignment matrix once. The shot result for wire 0 can exceed the full-distribution mean of every wire in the table above because the inputs and shot noise differ.

The paired simulated difference between the two noisy arms is 17.6025 percentage points. Its descriptive standard error is 1.1383 points, using the sample standard deviation of the 1,024 pair differences divided by 32. This estimates variation across the simulated pairs, assuming independent draws. The contrast compares two circuit settings. The analytic 10.9117-point difference compares two optimal communication protocols. Replaying the same pseudorandom stream tests reproducibility only.

[Run metadata](data/aer/run.json) · [Trial schedule](data/aer/schedule.csv) · [All counts](data/aer/counts.csv) · [Scorer](audit_counts.py) · [Scores](sample47.txt)

**Rejected pilot.** A local SamplerV2 pilot passed the same seed into individual jobs. Across 2,048 circuits every count of zeros was either 6 or 13 out of 16. We discarded this pilot because the pseudorandom draws were reused. The final code sends one batch to Aer and rejects duplicate circuit seeds. Repeating the corrected run produced byte-identical schedules, metadata and counts. No adjustment was made to the inputs, shot budget, primary endpoint or wire.

## Reproduce the model

From the quantum directory, Python 3.12 on Linux was used for the processor runs.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python processor.py
.venv/bin/python processor.py --sample --output replay
python3 audit_counts.py replay
```

The first run calculates channel expectations without sampling measurement outcomes. The second writes a fresh directory and refuses to overwrite a prior run. The simulator, package versions, seed and Python version are recorded. Small numeric or sampling differences are possible on other builds. The offline checker works without Qiskit. The three-index generator writes a single calibration example with the exact command sequence shown in the [overview](README.md).

## A future physical calibration

The pinned SDK resolves the runner’s top-level `SamplerV2` import to the [client-side Sampler](https://quantum.cloud.ibm.com/docs/en/ibm-quantum-compute/get-started-with-sampler). The code expects counts by classical register. Check backend availability and applicable execution limits first. The following opt-in command can use quota or incur charges. It requires a locally saved account and an explicit instance, backend and wire. Keep credential values out of the repository.

```sh
.venv/bin/python processor.py --submit --account "$ACCOUNT_NAME" \
  --instance "$IBM_INSTANCE" --backend "$IBM_BACKEND" --qubit 0 --output device-run
python3 audit_counts.py device-run
```

This makes one submission request for 2,048 circuits with 32,768 shots in total. Actual scheduling depends on the provider. The runner saves the schedule before submission and the provider job ID when returned. It rejects simulator targets in submission mode, checks the chosen wire and barrier count, requires every circuit result, and reports unmitigated counts. A failed or incomplete job is not a zero score. Check for a recorded job ID before attempting another submission. Retain the provider execution record, calibration timestamp, transpiler version, circuit timing, errors, and a record of all losses with any device claim.

**What that job could establish.** On one processor it tests a gate sequence, including the sensitivity to phase randomization. A compiler or controller with access to all three bits and both updates could calculate the right answer classically. Barriers alone cannot enforce private inputs. The fixed public schedule is unsuitable as a secret challenge.

**What a communication test would require.** Use separate controllers. Privately sample the initial word, each signed permutation and the final question from independent sources, releasing the question after the last transfer. Limit the transmitted carrier at each boundary, including timing, stray modes and other persistent state. Exclude prior entanglement and feedback. Commit in advance to a fixed trial count, randomized controls and a loss rule. Retain time-ordered raw outcomes and treat missing replies as failures. For example, with 10,000 fresh intact trials and the one-bit conditional success cap 7/12, a one-sided Hoeffding test at 1% requires a rate above 7/12 + sqrt(log(100)/(2 × 10000)), about 59.851%. This test presupposes the conditional cap given all earlier trials. It does not apply to the public, repeated-shot calibration schedule. Beating the cap would disfavor the specified one-bit model. Independent controls are still required to attribute an effect to coherence on a particular link.
