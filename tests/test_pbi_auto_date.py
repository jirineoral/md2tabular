"""--target pbi turns off auto date/time, so Power BI Desktop does not add a LocalDateTable per date column."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.join(ROOT, "samples", "adventure-works-multidimensional-model-project", "Enterprise")


def convert(tmp_path, target):
    out = tmp_path / target
    r = subprocess.run([sys.executable, os.path.join(ROOT, "md2tab", "cli.py"), "convert", PROJECT, "--out", str(out),
                        "--target", target, "--no-validate", "--no-pbip"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return (out / "tmdl" / "model.tmdl").read_text(encoding="utf-8")


def test_pbi_disables_auto_date_time(tmp_path):
    assert "annotation __PBI_TimeIntelligenceEnabled = 0" in convert(tmp_path, "pbi")


def test_ssas_has_no_power_bi_annotation(tmp_path):
    assert "__PBI_TimeIntelligenceEnabled" not in convert(tmp_path, "ssas")
