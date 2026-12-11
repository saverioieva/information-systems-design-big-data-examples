"""Display query results as a compact terminal table."""


def format_table(headers, rows):
    headers = [str(h) for h in headers]
    rows = [["NULL" if v is None else str(v) for v in row] for row in rows]
    widths = [max(len(h), *(len(row[i]) for row in rows)) if rows else len(h)
              for i, h in enumerate(headers)]

    def line(values):
        return ' | '.join(v.ljust(w) for v, w in zip(values, widths)).rstrip()

    return '\n'.join([line(headers), '-+-'.join('-' * w for w in widths),
                      *(line(row) for row in rows), f'({len(rows)} rows)'])
