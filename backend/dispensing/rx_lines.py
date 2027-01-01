"""Splits the text of the Rx box into medicine lines, as the source design does."""

import re

# "Drop A - 4 times a day, Drop B - at night" on one line is two medicines.
NEXT_MEDICINE = re.compile(r'\s*[,;]\s*(?=[A-Za-z][\w. ]*\s+[-–]\s+)')
# What stands between a medicine and its dosage.
DOSE_MARK = re.compile(r'\s+[-–:]\s+')


# Each medicine once: [{'medicine': ..., 'dose': ...}]. Bullets and "Review" lines are not medicines.
def medicine_lines(text):
    lines = []
    for written in text.splitlines():
        for part in NEXT_MEDICINE.split(written):
            part = part.strip()
            if not part or part[0] in '-•*' or re.match(r'review\b', part, re.I):
                continue
            medicine, *dose = DOSE_MARK.split(part)
            line = {'medicine': medicine.strip(), 'dose': ' - '.join(dose).strip()}
            if line not in lines:
                lines.append(line)
    return lines
