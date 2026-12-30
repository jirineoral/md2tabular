"""Fingerprint of a parsed MD project (md.ir.json), so data-driven inputs written by check_sql.py
(sql-checks.json) are applied by cli.py convert only to the same project they were read for."""
import hashlib
import json
import os

REPORT_ONLY = ("project_folder", "mining_structures", "drillthrough")


def of_ir(ir):
    """Hash of the project content; the folder and the spelling of the project file path are left out,
    so the same project gives the same fingerprint however its path was typed."""
    # these only feed report items; leaving them out keeps fingerprints of older sql-checks.json valid
    data = {k: v for k, v in ir.items() if k not in REPORT_ONLY}
    if data.get("project_file"):
        data["project_file"] = os.path.basename(data["project_file"].replace("\\", "/"))
    return _hash(data)


def legacy_of_ir(ir):
    """Fingerprint written before 2026-11-10: the project file path as it was typed then."""
    return _hash({k: v for k, v in ir.items() if k not in REPORT_ONLY})


def matches(fingerprint, ir, previous_ir=None):
    """True when sql-checks.json with this fingerprint was read for the project `ir`.

    `previous_ir` is the md.ir.json that check_sql.py fingerprinted (the one in the output folder
    before convert overwrites it). An old fingerprint over the typed path is accepted when it matches
    that file and the file is the same project as `ir`."""
    if fingerprint is None:
        return False
    if fingerprint == of_ir(ir):
        return True
    if previous_ir is not None:
        return fingerprint == legacy_of_ir(previous_ir) and of_ir(previous_ir) == of_ir(ir)
    return fingerprint == legacy_of_ir(ir)


def previous_ir(out_dir):
    path = os.path.join(out_dir, "md.ir.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def of_out_dir(out_dir):
    path = os.path.join(out_dir, "md.ir.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return of_ir(json.load(f))
