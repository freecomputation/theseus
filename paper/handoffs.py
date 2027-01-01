"""Build the research supplement with Python 3.10+ and ReportLab.

From the repository root run python3 paper/handoffs.py. Run counts
come from the recorded, independently observed runs in the parent directory.
"""
import os
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
REPO = 'https://github.com/freecomputation/'
T = REPO + 'theseus/blob/64e6a0f75055ec65edcd7a3043a7569be3b119f1/'
A = REPO + 'arbiter-synthesis/blob/023dc5232db9b35dbf337384049f8f4298b037cc/'
T34 = REPO + 'theseus/blob/041f7c1ce03253ab3c5e23ff8fd46ce2c02b9d92/'
A34 = REPO + 'arbiter-synthesis/blob/579ed7e10bbd013de6b3ac2e9ac8e131e048645d/'
T35 = REPO + 'theseus/blob/00cdecde331e3f741bb60531d73ec07275fe9943/'
A35 = REPO + 'arbiter-synthesis/blob/e9703fb6eba47fe3fc7aa2375e01aef6cdd67633/'
TITLE = 'How much does a fault-tolerant handoff cost?'
ink, dark, teal, gray, line = map(HexColor, (
    '#152B40', '#17202B', '#00645F', '#40556B', '#B2C4CA'))
L, R = 68, 544
W = R - L


def measurements():
    totals = []
    for filename, marker, clean, repair, width in [
            ('shield', 'SHIELD', 'shield', 'mend', 48),
            ('phase', 'EXTENDED', 'wide', 'heal', 49),
            ('phase', 'EXTENDED', 'phase', 'pair', 48)]:
        rows = {}
        for raw in (HERE.parent / (filename + '-results.txt')).read_text().splitlines():
            if raw.startswith(marker + ' '):
                _, key, *rest = raw.split()
                assert key not in rows
                rows[key] = dict(field.split('=', 1) for field in rest)
        count = [0, 0]
        for trace in ('', 'stress-', 'sweep-'):
            for order in ('ab', 'ba'):
                u, v = (rows[trace + f + order] for f in (clean, repair))
                assert u['disk'] == v['disk']
                for i, row in enumerate((u, v)):
                    assert row['exit'] == '33'
                    assert row['inspected'] == row['accepted'] == '100'
                    assert int(row['corrected']) == 100 * i
                    assert int(row['positions']) == width * i
                    assert int(row.get('frame_bits', '48')) == width
                    assert int(row['frame_bytes']) == (width + 7) // 8
                    count[i] += int(row['accepted'])
        totals.append((width, (width + 7) // 8, *count))
    return totals


def label(x, y, txt, font='Helvetica', size=10, color=gray, right=False, link=None):
    c.setFillColor(color)
    c.setFont(font, size)
    span = c.stringWidth(txt, font, size)
    assert x - span >= L - 1 if right else x + span <= R + 1
    left = x - span if right else x
    c.drawString(left, y, txt)
    if link:
        c.linkURL(link, (left, y - 2, left + span, y + size), relative=0, thickness=0)


def rule(y, color=line):
    c.setStrokeColor(color)
    c.setLineWidth(.6)
    c.line(L, y, R, y)


def page(index, subject):
    c.bookmarkPage(str(index))
    c.addOutlineEntry(subject, str(index))
    label(L, 744, 'FREE COMPUTATION', 'Helvetica-Bold', 10, teal)
    label(R, 744, 'COMPUTATIONAL CONTINUITY     /     SUPPLEMENT     /     REV. 3', 'Helvetica-Bold', 9, gray, True)
    rule(734, ink)
    rule(57)
    label(L, 39, 'The Mathematics of Computational Continuity', 'Times-Italic', 11, teal,
          link='https://freecomputation.org/papers/continuity.pdf')
    label(R, 39, '1 January 2027      /      ' + str(index), 'Helvetica', 9, gray, True)
    label(L, 706, subject.upper(), 'Helvetica-Bold', 9, teal)


def para(y, text, size=12, leading=15.5, color=dark):
    style = ParagraphStyle('p', fontName='Times-Roman', fontSize=size,
                           leading=leading, textColor=color, splitLongWords=False)
    p = Paragraph(text, style)
    _, h = p.wrap(W, 750)
    p.drawOn(c, L, y - h)
    return y - h - 8


def heading(y, text):
    label(L, y - 14, text, 'Times-Bold', 16, ink)
    return y - 22


def table(y, rows, stops):
    rule(y, ink)
    for n, cells in enumerate(rows):
        if n:
            rule(y)
        for j, (cell, x) in enumerate(zip(cells, stops)):
            label(x, y - 15, str(cell), 'Helvetica' if n else 'Helvetica-Bold',
                  10 if n else 9, dark if n else teal, bool(j))
        y -= 22
    rule(y, ink)
    return y - 13


def finish(y, refs):
    print('Clearance above references:', round(y - 94, 1), 'points')
    if y < 94:
        raise ValueError('Page overflow')
    x = L
    for txt, url in refs:
        label(x, 76, txt, 'Helvetica-Bold', 9.5, teal, link=url)
        x += c.stringWidth(txt, 'Helvetica-Bold', 9.5) + 25
    c.showPage()


def first():
    page(1, 'Experiments 32 through 35')
    label(L, 662, 'How much does a fault-tolerant', 'Times-Bold', 30, ink)
    label(L, 630, 'handoff cost?', 'Times-Bold', 30, ink)
    label(L, 600, 'Free Computation', 'Times-Bold', 14, ink)
    label(R, 600, 'Research preprint   /   Systems and automata theory', 'Helvetica', 9.5, gray, True)
    y = para(579, 'Six bytes suffice to resume a two-task computation and correct any single flipped bit in the handoff. Can those same bytes also guarantee rejection of every two-bit error? The answer depends on what the receiver can infer locally and whether that inference is itself checked.', 13.5, 18)
    y = para(y, 'We consider the 100 live boundaries of the Theseus exchange. Before accepting a new request, the successor reports the generation, the logical position of an eight-sector device and a 32-bit stream word. The arithmetic registers follow from the generation. Every different triple therefore requires a different answer, even if the calculation will finish with the same sum.')
    y = heading(y, 'Exact minimum frame lengths, in bits')
    y = table(y-3, [('Receiver context', 'Clean', 'Detect one', 'Correct one', 'Correct one, reject two'),
                    ('No starting-order hint', 42, 43, 48, 49),
                    ('Trusted start and alternation', 41, 42, 47, 48)], [L, 242, 333, 412, R])
    y = para(y, 'Each column describes a separate guarantee under a fixed-length binary channel. A fault flips a bit at an unknown position. Neither a prior checkpoint nor a disk observation may help the decoder. The program and transfer of control are trusted. Page 4 allows an error in the receiver’s local estimate.')
    y = heading(y, 'A bit supplied by the schedule')
    y = para(y, 'When A and B alternate after every request, a receiver different from the starting owner implies an odd generation. A receiver identical to the starter implies an even one. The receiver can use this one fact to choose a smaller set of possible histories. The saved bit can carry overall parity.')
    y = para(y, '<b>What if the receiver guesses wrong?</b> A mistake about the starting kernel can change the answer even with an intact message. Page 4 checks that guess. Pages 5 and 6 let the guess and the message be wrong at the same time.')
    finish(y, [('Original paper', 'https://freecomputation.org/papers/continuity.pdf'),
               ('Ready-state proof', T+'equivalence/Private.lean'),
               ('Experiment 32', T+'shield.md'), ('Experiment 33', T+'phase.md')])


def second():
    page(2, 'Counting and construction')
    label(L, 666, 'Why the boundary falls at six bytes', 'Times-Bold', 24, ink)
    y = heading(644, '1. Count the required replies')
    y = para(y, 'After <i>g</i> requests the cursor is (<i>g</i> + <i>j</i>) modulo eight, where <i>j</i> counts two-sector commands. Each <i>j</i> from zero to <i>g</i> occurs, giving min(<i>g</i> + 1, 8) positions. Independently, the last input can force any stream word. Addition by a fixed generation modulo 2<super>32</super> and XOR with the rotated preceding stream are bijections.')
    y = para(y, 'Summing over generations 1 through 100 gives 779 generation-cursor pairs. The odd generations contribute 2 + 4 + 6 + 47 × 8 = 388. The even generations contribute 3 + 5 + 7 + 47 × 8 = 391. Each pair admits 2<super>32</super> streams. Number pairs by increasing generation, then by the least nonnegative residue of cursor minus generation modulo eight. Append the stream as the low word. The resulting rank needs 42 bits globally or 41 within a known group.')
    y = heading(y, '2. Separate messages far enough to correct a fault')
    y = para(y, 'Let <i>M</i> denote the number of replies in one context. At length <i>n</i>, each sent word can arrive unchanged or at any of its <i>n</i> one-bit neighbors. Correction requires disjoint sets, so <nobr><i>M</i>(<i>n</i> + 1)</nobr> cannot exceed 2<super>n</super>. Even the smaller phase fails at 46 bits, and the full set fails at 47.')
    y = table(y, [('Candidate', 'Required received words', 'Available words'),
                  ('Full set, 47 bits', f'{779*2**32*48:,}', f'{2**47:,}'),
                  ('Odd group, 46 bits', f'{388*2**32*47:,}', f'{2**46:,}')], [L, 355, R])
    y = para(y, 'For a matching construction number positions from one. Fill all positions except 1, 2, 4, 8, 16 and 32 with the rank, low bit first. Set the six check bits so the XOR of the occupied positions is zero. A single flip gives its position as the XOR. This takes 48 bits globally or 47 with phase.')
    y = heading(y, '3. Make every double error rejectable')
    y = para(y, 'A pair of codewords at distance three makes a two-error reception from one indistinguishable from a single error from the other. Distance four is necessary. Deleting one coordinate then leaves distance at least three, so the correction minimum plus one is a lower bound. Appending overall even parity attains it. Similarly, detecting one error alone needs one more bit than the clean minimum, by deleting one coordinate and matching the bound with parity.')
    y = para(y, 'The distance arguments and construction use classical coding theory. See R. W. Hamming, <i>Error Detecting and Error Correcting Codes</i>, Bell System Technical Journal 29 (1950), 147–160.', 10.5, 13, gray)
    finish(y, [('Hamming (1950)', 'https://doi.org/10.1002/j.1538-7305.1950.tb00463.x'),
               ('Full proof', A+'docs/protected.md'), ('Phase proof', A+'docs/phase.md'),
               ('Independent enumeration', A+'research/phase.py')])


def third():
    page(3, 'QEMU evidence and limitations')
    label(L, 666, 'Two ways a handoff can go wrong', 'Times-Bold', 24, ink)
    y = para(644, 'Two independently linked Rust kernels alternate in a single x86 virtual machine. The sender writes the frame and injects the prescribed fault into guest memory. The successor erases the old 512 KiB slot. Before decoding, a separate Go observer checks the physical bytes through QEMU. It also checks each report, live task, disk image and I/O count against an independent model.')
    y = heading(y, 'Successful handoffs by contract')
    rows = [('Frame', 'Bits', 'Bytes', 'Clean', 'One-bit repairs')]
    for name, record in zip(('Full, correction only', 'Full, correction and detection',
                             'Known phase, correction and detection'), measurements()):
        rows.append((name, *record))
    y = table(y-3, rows, [L, 322, 378, 433, R])
    y = para(y, 'Each row covers three workloads, both starting orders and 100 handoffs per run, once clean and once with one error per handoff. Every active position was flipped in each fault run. All 36 runs agreed with their steady references at all 101 reports and disk images. No disk read was needed to recover. The guest still uses its normal disk for task I/O and reserves a 4 KiB mailbox page.')
    y = heading(y, 'Two damaged check bits')
    y = para(y, 'Flipping positions 1 and 2 produces syndrome 3. In the correction-only frame the receiver toggled position 3, changing a valid stream bit. The next 100 committed reports diverged, yet the final sum was still 500,500. Both extended formats rejected that pair. Host tests checked all two-bit masks at every reachable generation-cursor prefix with a sample stream per prefix.')
    y = heading(y, 'An intact frame with a wrong starting owner')
    y = para(y, 'At the first handoff, the odd table maps prefix zero to generation 1 and cursor 1. The even table maps the same prefix to generation 2 and cursor 2. We booted A first but supplied replacement images expecting B first. The receiver accepted the undamaged frame as generation 2. After the second actual request it reported 29,565 instead of 19,810. It reached the same final sum after only 100 requests. The reference takes 101.')
    y = para(y, '<b>Scope.</b> The 83-boot suite includes earlier regressions, positive runs and controls. Counts above exclude controls and repeated builds. Frame faults were injected by software. The evidence concerns specified cooperative cuts, with one CPU and completed I/O. It does not establish physical fault rates, crash recovery, or protection against faults in the decoder or schedule.', 11, 14)
    finish(y, [('53-boot record', T+'shield-results.txt'), ('83-boot record', T+'phase-results.txt'),
               ('Run instructions', T+'exchange/README.md#reproduction'), ('Source', REPO+'theseus/blob/main/paper/handoffs.py')])


def joint_counts():
    """Check the new measurements against every positive and rejection row."""
    rows = {}
    for raw in (HERE.parent / 'side-results.txt').read_text().splitlines():
        if raw.startswith('SIDE '):
            _, key, *rest = raw.split()
            assert key not in rows
            rows[key] = dict(field.split('=', 1) for field in rest)
    assert len(rows) == 21
    totals = [0, 0, 0]
    for trace in ('', 'stress-', 'sweep-'):
        for order in ('ab', 'ba'):
            digest = rows[trace + 'side' + order]['disk']
            for i, mode in enumerate(('side', 'fix', 'skew')):
                r = rows[trace + mode + order]
                assert r['disk'] == digest and r['exit'] == '33'
                assert r['frame_bits'] == '48' and r['frame_bytes'] == '6'
                assert r['inspected'] == r['accepted'] == '100'
                assert int(r['frame_corrected']) == 100 * (i == 1)
                assert int(r['hint_corrected']) == 100 * (i == 2)
                assert int(r['positions']) == 48 * (i == 1)
                totals[i] += int(r['accepted'])
    for case in ('sdouble', 'joint', 'jointpar'):
        r = rows[case]
        assert r['exit'] == '35' and r['accepted'] == '0' and r['inspected'] == '1'
    return totals


def fourth():
    page(4, 'Experiment 34')
    label(L, 666, 'Can the receiver correct its own assumption?', 'Times-Bold', 23, ink)
    y = para(644, 'In Experiment 33, the receiver used its estimate of generation parity to choose a table. If the estimate was wrong, a perfectly intact frame could identify a different computation. We now protect the estimate with the same checks as the message. The sender still writes six bytes.')
    y = heading(y, 'Check a bit that never crossed the mailbox')
    y = para(y, 'Append the true odd or even bit to the 41-bit rank. Encode the resulting 42 bits with the 49-bit construction on page 2. Position 48 holds the true phase. Send positions 1 through 47 and 49. The receiver inserts its estimate at the missing position, checks the reconstructed word, and uses the <i>corrected</i> phase to interpret the rank.')
    y = table(y, [('Ready report (generation, cursor, stream)', 'Old six bytes', 'New six bytes'),
                  ('Even (2, 2, 0)', '00 00 00 00 00 00', '00 00 00 00 00 00'),
                  ('Odd (1, 1, 0)', '00 00 00 00 00 00', '00 80 00 80 00 80')], [L, 411, R])
    y = para(y, 'These two reports now differ at transmitted positions 16, 32 and 48. Their locally supplied phase bits differ as well. The joint distance is four. A receiver relying on just the transmitted bits would see distance three, insufficient for correction of one error and detection of two.')
    y = heading(y, 'Why six bytes remain necessary')
    y = para(y, 'For a fixed receiver, either owner may have started. All 779 prefixes remain possible. Counting the local bit along with the transmitted bits, the joint word must distinguish every report and have distance at least four. Page 2 rules out 48 joint bits, so at least 48 transmitted bits are required when one bit comes from the receiver. The construction attains this bound.')
    clean, fixed, skew = joint_counts()
    y = heading(y, 'A new control for the earlier failure')
    y = para(y, f'The 104-boot suite added 21 runs. In the new positive runs, {clean} clean transfers, {fixed} with a damaged frame and {skew} with an incorrect phase estimate all matched the reference. No extra disk read was needed. A wrong estimate paired with a flipped frame bit caused rejection. The one-error allowance is shared. Correcting an estimate for this handoff does not change the configuration.')
    y = para(y, '<b>Limit.</b> Flipping all three displayed differences can make the even report appear to be the odd report with a bad estimate. No guarantee extends to three errors.', 11, 14)
    finish(y, [('Distance proof', A34+'docs/side-bit.md'), ('Independent checks', A34+'research/side_bit.py'),
               ('104-boot record', T34+'side-results.txt'), ('Live protocol', T34+'side.md')])


def fifth():
    page(5, 'Experiment 35   /   Separate fault limits')
    label(L, 666, 'When both the message and the receiver err', 'Times-Bold', 23, ink)
    y = para(644, 'Suppose the receiver can be wrong about the starting kernel <i>and</i> a bit can flip in the message on the very same handoff. Must the sender write more? Six bytes still suffice to correct both. Rejecting every pair of damaged message bits costs one further bit.', 13, 17)
    y = heading(y, 'When does a local observation help?')
    y = para(y, 'Each continuation determines a binary frame and a binary observation at the receiver. Allow up to <i>u</i> wrong observation bits. For every such observation, require correction of up to <i>t</i> frame errors and rejection for the next <i>s</i> error counts. For any pair of distinct continuations let <i>h</i> and <i>d</i> count differing positions in their observations and frames, respectively.')
    y = para(y, '<b>Criterion.</b> A decoder exists exactly when each pair satisfies the following condition.')
    label(L+146, y-13, 'h > 2u     or     d ≥ 2t + s + 1', 'Times-BoldItalic', 16, teal)
    y -= 30
    y = para(y, '<b>Proof.</b> A common received observation is possible exactly when <i>h</i> is at most 2<i>u</i>, by splitting the differing bits between the two sources. Fix such an observation. If <i>d</i> is at most 2<i>t</i>, a midpoint of the frames needs two answers. If 2<i>t</i> &lt; <i>d</i> ≤ 2<i>t</i> + <i>s</i>, moving <i>t</i> steps from the first frame toward the second gives a word that must be corrected for the first and rejected for the second.')
    y = para(y, 'Conversely, retain all candidates consistent with the observation limit. Their frames are pairwise separated by at least 2<i>t</i> + <i>s</i> + 1. Accept a candidate within <i>t</i> frame errors if one exists. It is unique. A word in a required rejection range cannot be that close to another candidate, by the triangle inequality.')
    y = heading(y, 'Application to the two kernels')
    y = para(y, 'Here the observation is a single bit and <i>u</i> = 1. Both values are possible for every report. The receiver must obtain the full distance from the frame. Page 2 therefore gives the same 48- and 49-bit minima as for a receiver with no starting-order information.')
    y = para(y, 'For 48 bits, take the six bytes on page 4. Try both values of the missing phase. Keep the unique completion that preserves its trial phase and needs at most one frame correction. Appending the true phase at position 49 restores distance four. Both decoders compare the local estimate to the recovered phase only after decoding.')
    y = para(y, 'The independent checker compared the criterion with direct enumeration of every received word in 4,170 small cases. The proof does not assume statistically independent errors.', 10.5, 13, gray)
    finish(y, [('Proof and bounds', A35+'docs/split.md'), ('Checker', A35+'research/split.py'),
               ('Counts', A35+'results/split.txt'), ('Generated code', A35+'synthesis/generated/split.rs')])


def split_counts():
    """Account for each new QEMU boot, including the four controls."""
    rows, record = {}, (HERE.parent / 'split-results.txt').read_text().splitlines()
    for raw in record:
        if raw.startswith('SPLIT '):
            _, key, *rest = raw.split()
            assert key not in rows
            rows[key] = dict(field.split('=', 1) for field in rest)
    assert len(rows) == 40
    cases = [('bare', 48, False, False), ('blind', 48, True, True),
             ('guard', 49, False, False), ('guardfix', 49, True, False),
             ('guardbad', 49, False, True), ('guardboth', 49, True, True)]
    counts = [0] * len(cases)
    for trace in ('', 'stress-', 'sweep-'):
        for order in ('ab', 'ba'):
            baseline = rows[trace + 'bare' + order]
            for i, (mode, width, flip, wrong) in enumerate(cases):
                row = rows[trace + mode + order]
                assert all(row[k] == baseline[k] for k in ('disk', 'reads', 'writes', 'sectors'))
                assert row['exit'] == '33' and row['inspected'] == row['accepted'] == '100'
                assert int(row['frame_bits']) == width
                assert int(row['frame_bytes']) == (width + 7) // 8
                assert int(row['positions']) == width * flip
                assert int(row['frame_corrected']) == 100 * flip
                assert int(row['hint_corrected']) == 100 * wrong
                counts[i] += int(row['accepted'])
    for case in ('guarddouble', 'guardmixed', 'guardpad'):
        row = rows[case]
        assert row['inspected'] == '1' and row['accepted'] == '0' and row['exit'] == '35'
    false = rows['collision']
    assert false['frame_corrected'] == '1' and false['exit'] == '33'
    assert false['accepted'] == false['hint_corrected'] == '99'
    former, = [x.split(' ', 1)[1] for x in record if x.startswith('PHASE-CONTROL ')]
    later, = [x.split(' ', 1)[1] for x in record if x.startswith('SPLIT-CONTROL ')]
    assert former == later and later.startswith('requests=100 ') and ',29565,' in later
    # The positive baselines and the two wrong histories should also
    # agree with the earlier recordings of those same computations.
    for raw in record:
        if raw.startswith('SIDE ') and raw.split()[1].endswith(('sideab', 'sideba')):
            mode = raw.split()[1].replace('side', 'bare')
            assert rows[mode]['disk'] == raw.split('disk=')[1]
        if raw.startswith('EXTENDED shift '):
            assert false['disk'] == raw.split('disk=')[1]
    return counts


def sixth():
    page(6, 'Experiment 35   /   Machine evidence')
    label(L, 666, 'Two histories, one message', 'Times-Bold', 24, ink)
    y = para(644, 'The first request of the reference run gives stream word <font name="Courier">e2786274</font>. Consider generation 1 with cursor 1 and generation 2 with cursor 2, each with this stream. Both use prefix zero in their respective phase tables. Suppose the receiver estimates an odd generation in either case.')
    y = table(y-2, [('Generation', 'Sent bytes', 'Flips', 'Received bytes'),
                    ('1, estimate correct', 'a3 27 0c 4f 38 80', '16 and 32', 'a3 a7 0c cf 38 80'),
                    ('2, estimate wrong', 'a3 a7 0c cf 38 00', '48', 'a3 a7 0c cf 38 80')], [L, 301, 395, R])
    y = para(y, 'The second history requires correction to generation 2. The receiver must make that same decision in the first history. In QEMU we injected the first row. The receiver changed bit 48 and incorrectly blamed its own estimate. It then reproduced the entire wrong trace from page 3, finishing with 500,500 after 100 requests. The extra bit lets the longer decoder distinguish these histories. It rejected the same damaged pair even with a mistaken starting order.')
    y = heading(y, 'What the kernels recovered')
    bare, blind, guard, fixed, bad, both = split_counts()
    y = table(y-3, [('Frame', 'Clean', 'Frame fault only', 'Wrong estimate only', 'Both together'),
                    ('48 bits', bare, '—', '—', blind), ('49 bits', guard, fixed, bad, both)],
              [L, 194, 303, 433, R])
    y = para(y, 'Each count covers two starting orders, three workloads and 100 handoffs per boot. A dash marks a host-only test. Each injection run visited every active bit. All 36 positive boots matched all 101 reports and disk images without an extra recovery read.')
    y = para(y, 'The 144 boots include 104 earlier cases. Alongside the wrong continuation above, the longer decoder refused flips at 16 and 32, at 3 and 49, and in padding. The seventh byte holds one active bit. The inbox still reserves a full page.')
    y = heading(y, 'How often can a pair look like a single error?')
    y = para(y, 'For each estimate the model checked all two-bit masks on one stream at every reachable prefix. The short decoder accepted 571,104 of 878,712 pairs incorrectly. Each changed phase. The long decoder rejected all 916,104 pairs. These counts describe the chosen test set. They do not estimate hardware failure rates. Neither format guarantees rejection of three errors.', 11, 14)
    finish(y, [('Experiment 35', T35+'split.md'), ('144-boot record', T35+'split-results.txt'),
               ('Observer', T35+'exchange/verify.go'), ('Reproduction', T35+'exchange/README.md#reproduction')])


if __name__ == '__main__':
    os.environ['SOURCE_DATE_EPOCH'] = '1798761600'
    if not __debug__:
        raise SystemExit('Run without -O to validate the archived results')
    c = Canvas(str(HERE / 'handoffs.pdf'), pagesize=(612, 792), invariant=1)
    c.setCreator("Free Computation")
    c.setTitle(TITLE)
    c.setAuthor('Free Computation')
    c.setSubject('Supplement to The Mathematics of Computational Continuity, Experiments 32 through 35')
    first()
    second()
    third()
    fourth()
    fifth()
    sixth()
    c.save()
