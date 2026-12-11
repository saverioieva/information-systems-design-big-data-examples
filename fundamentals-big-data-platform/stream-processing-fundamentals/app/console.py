"""Compact, valid JSON for classroom CLI output (not API serialization)."""
import json


def compact_json(value, width=96):
    """Keep small arrays/records together; expand top-level fields and rows."""
    def scalar(item):
        return not isinstance(item, (list, tuple, dict))

    def render(item, depth=0, prefix='', expand=False):
        pad = '  ' * depth
        compact = json.dumps(item, ensure_ascii=False)
        if scalar(item) or not item or (not expand and len(pad + prefix + compact) <= width):
            return compact
        child_pad = pad + '  '
        if isinstance(item, dict):
            lines = []
            for key, val in item.items():
                label = json.dumps(key, ensure_ascii=False) + ': '
                rows = isinstance(val, (list, tuple)) and any(not scalar(v) for v in val)
                lines.append(child_pad + label + render(val, depth + 1, label, expand=rows))
            return '{\n' + ',\n'.join(lines) + '\n' + pad + '}'
        # Pack scalar values and short key-value pairs, but keep documents and
        # event/window records on distinct lines.
        pairs = all(isinstance(v, (list, tuple)) and len(v) == 2 and all(scalar(x) for x in v) for v in item)
        values = all(scalar(v) for v in item)
        if pairs or values:
            lines, pending = [], []
            for val in item:
                part = json.dumps(val, ensure_ascii=False)
                if pending and ((pairs and len(pending) == 3) or
                                len(child_pad + ', '.join(pending + [part]) + ',') > width):
                    lines.append(child_pad + ', '.join(pending))
                    pending = []
                pending.append(part)
            if pending:
                lines.append(child_pad + ', '.join(pending))
        else:
            lines = [child_pad + render(v, depth + 1) for v in item]
        return '[\n' + ',\n'.join(lines) + '\n' + pad + ']'

    return render(value, expand=True)
