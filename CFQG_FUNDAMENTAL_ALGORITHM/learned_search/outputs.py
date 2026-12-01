"""Small output helpers for independently inspectable stage artifacts."""
import csv
import io
import json

from cfqg.schema import plain
from cfqg.utils import _atomic_text


def csv_rows(path, rows):
    keys = list(dict.fromkeys(key for row in rows for key in row))
    buffer = io.StringIO(newline="")
    if keys:
        writer = csv.DictWriter(buffer, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(plain(v), ensure_ascii=False)
                             if isinstance(v, (list, dict, tuple)) else v for k, v in row.items()})
    _atomic_text(path, buffer.getvalue())


def report(path, title, values):
    lines = [f"# {title}", ""]
    for name, value in values.items():
        lines.append(f"- **{name}** `{json.dumps(plain(value), ensure_ascii=False)}`")
    _atomic_text(path, "\n".join(lines) + "\n")
