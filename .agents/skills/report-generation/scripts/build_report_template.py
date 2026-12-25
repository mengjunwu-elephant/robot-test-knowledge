"""Export a verified, editable copy of the approved blank master."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "internal/test-item-collection/scripts"))
from report_word import TEMPLATE, master


def main():
    parser = argparse.ArgumentParser(description="核验空模板，指定 --output 时原样导出可填写的 Word 副本")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    master()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as output:
            output.write(TEMPLATE.read_bytes())
    print(args.output or TEMPLATE)


if __name__ == "__main__":
    main()
