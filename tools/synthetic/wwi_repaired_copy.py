"""Copy of the WWI cube project with the two defects behind the YTD errors repaired: the Date dimension gets the type
Time (attribute types Years ... Date on the Calendar levels) and the script's [Date].[Calendar], which names no cube
dimension, becomes [Transaction Date].[Calendar].

The original cube answers these measures with an error in (almost) every cell, so there is nothing to compare a DAX
translation with. The repaired copy shows what the author meant; it is a proposal for the model owner, not the original.

Usage: python tools/synthetic/wwi_repaired_copy.py <wwi project folder> <new folder>
"""
import os
import re
import shutil
import sys

ATTRIBUTE_TYPES = {"Calendar Year": "Years", "Half Of Year": "HalfYears", "Quarter": "Quarters", "Month": "Months",
                   "Date": "Date"}


def repair_dimension(text):
    """Date.dim with Type = Time and the attribute types of the Calendar hierarchy."""
    text, n = re.subn(r"(<Dimension\b[^>]*>.*?</Name>)", r"\1\n  <Type>Time</Type>", text, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("no <Dimension> with a <Name>")
    for attr, kind in ATTRIBUTE_TYPES.items():
        text, n = re.subn(rf"(<Attribute\b[^>]*>\s*<ID>{re.escape(attr)}</ID>\s*<Name>[^<]*</Name>)",
                          rf"\1\n      <Type>{kind}</Type>", text)
        if n != 1:
            raise SystemExit(f"attribute {attr}: {n} matches, expected 1")
    return text


def repair_script(text):
    """The cube with [Date].[Calendar] of the script pointed at the role that Transaction and Purchase use."""
    return re.subn(r"(?<!\.)\[Date\]\.\[Calendar\]", "[Transaction Date].[Calendar]", text)


def main(src, dst):
    if os.path.exists(dst):
        raise SystemExit(f"{dst} exists already")
    shutil.copytree(src, dst)
    for name, fix in (("Date.dim", lambda t: (repair_dimension(t), 6)),
                      ("Wide World Importers.cube", repair_script)):
        path = os.path.join(dst, name)
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        text, n = fix(text)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        print(f"{name}: {n} changes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
