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
    label(R, 744, 'COMPUTATIONAL CONTINUITY     /     SUPPLEMENT     /     REV. 2', 'Helvetica-Bold', 9, gray, True)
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
    page(1, 'Experiments 32 through 34')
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
    y = para(y, '<b>What if the schedule is wrong?</b> An incorrect starting identity can make a completely intact message produce a wrong answer. The experiment tests this failure independently of the injected memory faults. Pages 2 and 3 give the proof and machine evidence. Page 4 shows how the receiver can correct its assumption.')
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


if __name__ == '__main__':
    os.environ['SOURCE_DATE_EPOCH'] = '1798761600'
    if not __debug__:
        raise SystemExit('Run without -O to validate the archived results')
    c = Canvas(str(HERE / 'handoffs.pdf'), pagesize=(612, 792), invariant=1)
    c.setCreator("Free Computation")
    c.setTitle(TITLE)
    c.setAuthor('Free Computation')
    c.setSubject('Supplement to The Mathematics of Computational Continuity, Experiments 32 through 34')
    first()
    second()
    third()
    fourth()
    c.save()
