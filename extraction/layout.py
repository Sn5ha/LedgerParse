"""Turn positioned words into text lines (shared by the PDF and OCR paths).

Words on the same row are joined into one line, so a table row such as
"Widgets 4 10.00 40.00" stays together. A big horizontal gap (a new column,
e.g. the vendor on the left and "INVOICE" on the right) is written as THREE
spaces, which lets later code tell columns apart from normal word spacing.
"""
from statistics import median

COLUMN_GAP = "   "


def words_to_lines(words):
    """words: list of (x0, y0, x1, y1, text). Returns text with one row per line."""
    words = [w for w in words if str(w[4]).strip()]
    if not words:
        return ""
    height = median(w[3] - w[1] for w in words) or 1.0
    words.sort(key=lambda w: (w[1] + w[3]) / 2)

    rows, current, row_y = [], [], None
    for w in words:  # group by vertical centre
        centre = (w[1] + w[3]) / 2
        if current and abs(centre - row_y) > 0.8 * height:  # generous: scans can be tilted
            rows.append(current)
            current = []
        if not current:
            row_y = centre
        current.append(w)
    if current:
        rows.append(current)

    lines = []
    for row in rows:
        row.sort(key=lambda w: w[0])
        parts = [str(row[0][4])]
        for prev, w in zip(row, row[1:]):
            gap = w[0] - prev[2]
            parts.append((COLUMN_GAP if gap > 1.5 * height else " ") + str(w[4]))
        lines.append("".join(parts))
    return "\n".join(lines)
