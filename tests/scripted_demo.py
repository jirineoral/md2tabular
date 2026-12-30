"""The synthetic scope-demo cube converted with another MDX script (shared by the tests)."""
import html
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
DEMO = os.path.join(ROOT, "samples", "scope-demo", "RetailPlanning")


def convert_script(tmp_path, script, name="conv", utility_members=None, flags=()):
    """Convert the demo cube with its MDX script replaced by `script`; returns the output folder. `utility_members`:
    what check_sql.py would have read from the data (without it no dimension becomes a calculation group)."""
    src = tmp_path / (name + "-src")
    shutil.copytree(DEMO, src)
    cube = next(src.rglob("*.cube"))
    text = cube.read_text("utf-8-sig")
    new = re.sub(r"(<Command><Text>).*?(</Text>)", lambda m: m[1] + html.escape(script, quote=False) + m[2], text,
                 flags=re.S)
    assert new != text
    cube.write_text(new, encoding="utf-8")
    out = tmp_path / name
    if utility_members:
        import ir_fingerprint
        import parse_md
        out.mkdir()
        (out / "sql-checks.json").write_text(json.dumps(
            {"ir_fingerprint": ir_fingerprint.of_ir(parse_md.parse_project(str(src))),
             "utility_members": utility_members}), encoding="utf-8")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "md2tab", "cli.py"), "convert", str(src), "--out", str(out),
                        "--no-validate", *flags], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    return out
