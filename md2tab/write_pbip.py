"""Power BI project (PBIP) wrapper around a generated TMDL folder, so Power BI Desktop opens the model directly.

Layout (learn.microsoft.com/power-bi/developer/projects/projects-overview):
  <out>/<Name>.pbip
  <out>/<Name>.SemanticModel/definition.pbism, .platform, definition/ (copy of the TMDL folder)
  <out>/<Name>.Report/definition.pbir (byPath to the semantic model), .platform, definition/ (PBIR, one empty page)
  <out>/.gitignore (Desktop's local settings and data cache)
"""
import json
import os
import re
import shutil
import uuid

NS = uuid.UUID("5d3c1f0e-2b8a-4f6e-9a51-6b0d7c2e4a90")
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"


def safe_name(name):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return s or "Model"


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        if isinstance(data, str):
            f.write(data)
        else:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")


def _platform(kind, name):
    return {"$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": name},
            "config": {"version": "2.0", "logicalId": str(uuid.uuid5(NS, kind + "|" + name))}}


def remove(out_dir, name):
    """Delete a PBIP written earlier for this model name (used when the new TMDL did not validate)."""
    base = safe_name(name)
    for d in (f"{base}.SemanticModel", f"{base}.Report"):
        if os.path.isdir(os.path.join(out_dir, d)):
            shutil.rmtree(os.path.join(out_dir, d))
    p = os.path.join(out_dir, f"{base}.pbip")
    if os.path.exists(p):
        os.remove(p)


def write(tmdl_dir, out_dir, name):
    """Write the PBIP next to tmdl_dir; returns the path of the .pbip file."""
    base = safe_name(name)
    sm, rp = f"{base}.SemanticModel", f"{base}.Report"
    sm_dir, rp_dir = os.path.join(out_dir, sm), os.path.join(out_dir, rp)
    for d in (sm_dir, rp_dir):
        if os.path.isdir(d):
            shutil.rmtree(d)
    shutil.copytree(tmdl_dir, os.path.join(sm_dir, "definition"))
    _write(os.path.join(sm_dir, "definition.pbism"),
           {"$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
            "version": "4.2", "settings": {}})
    _write(os.path.join(sm_dir, ".platform"), _platform("SemanticModel", name))

    _write(os.path.join(rp_dir, "definition.pbir"),
           {"$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
            "version": "4.0", "datasetReference": {"byPath": {"path": f"../{sm}"}}})
    _write(os.path.join(rp_dir, ".platform"), _platform("Report", name))
    d = os.path.join(rp_dir, "definition")
    _write(os.path.join(d, "version.json"),
           {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    _write(os.path.join(d, "report.json"),
           {"$schema": f"{SCHEMA}/item/report/definition/report/2.0.0/schema.json",
            "themeCollection": {"baseTheme": {"name": "CY24SU06", "reportVersionAtImport": "5.55",
                                              "type": "SharedResources"}},
            "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                                  "items": [{"name": "CY24SU06", "path": "BaseThemes/CY24SU06.json",
                                             "type": "BaseTheme"}]}],
            "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                         "useEnhancedTooltips": True}})
    _write(os.path.join(d, "pages", "pages.json"),
           {"$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
            "pageOrder": ["overview"], "activePageName": "overview"})
    _write(os.path.join(d, "pages", "overview", "page.json"),
           {"$schema": f"{SCHEMA}/item/report/definition/page/2.0.0/schema.json",
            "name": "overview", "displayName": "Converted model", "displayOption": "FitToPage",
            "height": 720, "width": 1280})

    pbip = os.path.join(out_dir, f"{base}.pbip")
    _write(pbip, {"$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                  "artifacts": [{"report": {"path": rp}}], "settings": {"enableAutoRecovery": True}})
    gi = os.path.join(out_dir, ".gitignore")
    if not os.path.exists(gi):
        _write(gi, "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    return pbip
