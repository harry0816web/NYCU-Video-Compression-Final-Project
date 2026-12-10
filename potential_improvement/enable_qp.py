"""Enable configurable QP in a checkout of the pinned team bitstream evaluator."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("checkout", type=Path)
args = parser.parse_args()
path = args.checkout / "evaluate_bitstream.py"
source = path.read_text(encoding="utf-8")
replacements = {
    '    parser.add_argument("--sequence")': (
        '    parser.add_argument("--sequence")\n'
        '    parser.add_argument("--qp", type=int, choices=range(8), default=7)'
    ),
    "{name}_qp7.gvc": "{name}_qp{args.qp}.gvc",
    "encode(partial, clip, row, 7, model, codec)":
        "encode(partial, clip, row, args.qp, model, codec)",
    "dict(sequence=name, qp=7,": "dict(sequence=name, qp=args.qp,",
}
if 'parser.add_argument("--qp",' not in source:
    for old, new in replacements.items():
        if source.count(old) != 1:
            raise SystemExit(f"Incompatible evaluator: {old}")
        source = source.replace(old, new)
    compile(source, str(path), "exec")
    path.write_text(source, encoding="utf-8")
