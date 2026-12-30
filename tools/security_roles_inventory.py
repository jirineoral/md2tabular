"""Inventory of the security roles of SSAS Multidimensional projects, read straight from the ASSL XML.

It walks the project files itself (it does not use the converter's parser), so it can be used to check that
nothing about roles is missed: .role files, inline <Roles> in .database, DatabasePermission, CubePermission
(with DimensionPermission, AttributePermission and CellPermission) and DimensionPermission in .dim files.

Usage:
  python tools/security_roles_inventory.py                      # the projects stored in samples/
  python tools/security_roles_inventory.py --project <folder>   # replaces the default list; repeatable
  python tools/security_roles_inventory.py --json out.json      # machine-readable result
  python tools/security_roles_inventory.py --converter          # also run the converter and show what it generates

The last line is "Roles: <n>" (the number of roles over all listed projects).
"""
import argparse
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "md2tab"))
import parse_md  # noqa: E402  (only project_items / resolve_project_folder: which files belong to the project)

SAMPLES = os.path.join(ROOT, "samples")
DEFAULT_PROJECTS = [
    ("AdventureWorks EE", os.path.join(SAMPLES, "adventure-works-multidimensional-model-project", "Enterprise",
                                       "AWDW2019Multidimensional-EE")),
    ("AdventureWorks SE", os.path.join(SAMPLES, "adventure-works-multidimensional-model-project", "Standard",
                                       "AWDW2019Multidimensional-SE")),
    ("AdventureWorks tutorial lesson 10", os.path.join(
        SAMPLES, "adventure-works-multidimensional-tutorial-projects",
        "adventure-works-multidimensional-tutorial-projects", "Lesson 10 Complete", "Analysis Services Tutorial")),
    ("Packt Expert Cube Development", os.path.join(SAMPLES, "downloads", "packt-src", "Adv - Cubes")),
    ("WideWorldImporters", os.path.join(SAMPLES, "downloads", "wwi-src", "samples", "databases",
                                       "wide-world-importers", "wwi-ssasmd", "wwi-ssasmd")),
]

MEMBER = r"\[(?:[^\]]|\]\])*\]|&\[(?:[^\]]|\]\])*\]"
STATIC_MEMBER = re.compile(rf"^(?:{MEMBER})(?:\s*\.\s*(?:{MEMBER}))*$")
DYNAMIC = re.compile(r"\b(UserName|UserPrincipalName|CustomData)\s*\(", re.I)
# Library.Function( : a call of a stored procedure from an assembly (MDX keywords are not qualified like this)
UDF_CALL = re.compile(r"(?<![\w.\]])[A-Za-z_]\w*\s*\.\s*[A-Za-z_]\w*\s*\(")
STR_TO = re.compile(r"\bStrTo(Member|Set)\s*\(", re.I)


def local(tag):
    return tag.split("}")[-1]


def kids(el, name):
    return [c for c in el if local(c.tag) == name] if el is not None else []


def kid(el, name):
    k = kids(el, name)
    return k[0] if k else None


def txt(el, name, default=None):
    k = kid(el, name)
    return k.text.strip() if k is not None and k.text and k.text.strip() else default


def split_top(s):
    """Split on commas outside [] and ()."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(s):
        ch = s[i]
        if ch == "[":
            j = i
            while j < len(s):
                if s[j] == "]":
                    if j + 1 < len(s) and s[j + 1] == "]":
                        j += 2
                        continue
                    break
                j += 1
            cur += s[i:j + 1]
            i = j + 1
            continue
        if ch in "({":
            depth += 1
        elif ch in ")}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    if cur.strip():
        out.append(cur)
    return out


def classify_set(expr):
    """static member list | dynamic (UserName / StrToMember on a user) | stored procedure | other MDX expression."""
    s = (expr or "").strip()
    if not s:
        return None
    if UDF_CALL.search(re.sub(r"\[(?:[^\]]|\]\])*\]", "[]", s)):
        return "stored procedure"
    if DYNAMIC.search(s):
        return "dynamic (UserName)"
    body = s[1:-1] if s.startswith("{") and s.endswith("}") else s
    parts = [p.strip() for p in split_top(body)]
    if parts and all(STATIC_MEMBER.match(p) for p in parts):
        return "static member list"
    return "MDX expression (StrToSet)" if STR_TO.search(s) else "MDX expression"


def classify_cell(expr):
    s = expr or ""
    if DYNAMIC.search(s):
        return "dynamic (UserName)"
    if UDF_CALL.search(re.sub(r"\[(?:[^\]]|\]\])*\]", "[]", s)):
        return "stored procedure"
    return "static"


def project_files(folder):
    """Files of the project: the .dwproj lists them, per-machine copies (Date-MYPC.dim) stay out."""
    projs = glob.glob(os.path.join(glob.escape(folder), "*.dwproj"))
    listed = parse_md.project_items(projs[0]) if len(projs) == 1 else None
    out = {}
    for ext in ("role", "database", "cube", "dim"):
        found = sorted(glob.glob(os.path.join(glob.escape(folder), f"*.{ext}")))
        out[ext] = found if listed is None else [f for f in found if os.path.basename(f).lower() in listed]
    return out


class Collector:
    def __init__(self):
        self.roles = {}      # role id -> dict
        self.constructs = []  # (role id, construct)

    def role(self, rid, name=None, description=None, members=None):
        r = self.roles.setdefault(rid, {"id": rid, "name": None, "description": None, "members": [],
                                        "defined": False})
        if name:
            r["name"], r["defined"] = name, True
        if description:
            r["description"] = description
        if members:
            r["members"] = members
        return r

    def add(self, rid, kind, scope, obj, detail=""):
        self.role(rid)
        self.constructs.append((rid, {"kind": kind, "scope": scope, "object": obj, "detail": detail}))


def read_role_element(col, el):
    members = [txt(m, "Name") for m in kids(kid(el, "Members"), "Member")]
    col.role(txt(el, "ID"), txt(el, "Name"), txt(el, "Description"), [m for m in members if m])


def attribute_permissions(col, rid, scope, obj, parent):
    for ap in kids(kid(parent, "AttributePermissions"), "AttributePermission"):
        attr = txt(ap, "AttributeID", "?")
        where = f"{obj} / {attr}"
        allowed, denied = txt(ap, "AllowedSet"), txt(ap, "DeniedSet")
        ka, kd = classify_set(allowed), classify_set(denied)
        if ka and kd:
            col.add(rid, f"AllowedSet and DeniedSet together ({ka} / {kd})", scope, where, f"{allowed} | {denied}")
        elif ka:
            col.add(rid, f"AllowedSet: {ka}", scope, where, allowed)
        elif kd:
            col.add(rid, f"DeniedSet: {kd}", scope, where, denied)
        else:
            col.add(rid, "AttributePermission without sets (no restriction)", scope, where)
        dm = txt(ap, "DefaultMember")
        if dm:
            col.add(rid, "DefaultMember", scope, where, dm)
        vt = (txt(ap, "VisualTotals") or "").lower()
        if ka or kd:
            col.add(rid, "VisualTotals=true" if vt in ("1", "true") else "VisualTotals=false", scope, where)
        elif vt in ("1", "true"):
            col.add(rid, "VisualTotals=true without sets", scope, where)


def dimension_permission(col, rid, scope, obj, dp):
    rd = txt(dp, "Read", "None")
    if rd != "Allowed":
        col.add(rid, f"Dimension Read={rd}", scope, obj)
    if txt(dp, "Write") not in (None, "None"):
        col.add(rid, f"Dimension Write={txt(dp, 'Write')}", scope, obj)
    if txt(dp, "ReadDefinition") not in (None, "None", "Allowed"):
        col.add(rid, f"Dimension ReadDefinition={txt(dp, 'ReadDefinition')}", scope, obj)
    attribute_permissions(col, rid, scope, obj, dp)


def read_database(col, path):
    root = ET.parse(path).getroot()
    for r in kids(kid(root, "Roles"), "Role"):
        read_role_element(col, r)
    for p in kids(kid(root, "DatabasePermissions"), "DatabasePermission"):
        rid = txt(p, "RoleID")
        if txt(p, "Administer") == "true":
            col.add(rid, "Database Administer", "database", "database")
        if txt(p, "Process") == "true":
            col.add(rid, "Database Process", "database", "database")
        if txt(p, "ReadDefinition") not in (None, "None"):
            col.add(rid, f"Database ReadDefinition={txt(p, 'ReadDefinition')}", "database", "database")
        if txt(p, "Read", "None") != "None":
            col.add(rid, f"Database Read={txt(p, 'Read')}", "database", "database")
        if txt(p, "Write") not in (None, "None"):
            col.add(rid, f"Database Write={txt(p, 'Write')}", "database", "database")


def read_cube(col, path):
    root = ET.parse(path).getroot()
    cube = txt(root, "Name", os.path.basename(path))
    for p in kids(kid(root, "CubePermissions"), "CubePermission"):
        rid = txt(p, "RoleID")
        col.add(rid, f"Cube Read={txt(p, 'Read', 'None')}", "cube", cube)
        if txt(p, "ReadSourceData") not in (None, "None"):
            col.add(rid, f"Cube ReadSourceData={txt(p, 'ReadSourceData')}", "cube", cube)
        if txt(p, "ReadDefinition") not in (None, "None", "Allowed"):
            col.add(rid, f"Cube ReadDefinition={txt(p, 'ReadDefinition')}", "cube", cube)
        if txt(p, "Write") not in (None, "None"):
            col.add(rid, f"Cube Write={txt(p, 'Write')}", "cube", cube)
        for dp in kids(kid(p, "DimensionPermissions"), "DimensionPermission"):
            dimension_permission(col, rid, "cube dimension", f"{cube} / {txt(dp, 'CubeDimensionID', '?')}", dp)
        for cp in kids(kid(p, "CellPermissions"), "CellPermission"):
            access, expr = txt(cp, "Access", "?"), txt(cp, "Expression", "")
            col.add(rid, f"CellPermission {access}: {classify_cell(expr)}", "cube", cube, expr)


def read_dimension(col, path):
    root = ET.parse(path).getroot()
    dim = txt(root, "Name", os.path.basename(path))
    for p in kids(kid(root, "DimensionPermissions"), "DimensionPermission"):
        dimension_permission(col, txt(p, "RoleID"), "database dimension", dim, p)


def inventory(folder):
    """Roles and constructs of one project folder: {"project", "roles": [{id, name, members, constructs}]}."""
    folder = parse_md.resolve_project_folder(folder)
    files = project_files(folder)
    col = Collector()
    for f in files["role"]:
        read_role_element(col, ET.parse(f).getroot())
    for f in files["database"]:
        read_database(col, f)
    for f in files["cube"]:
        read_cube(col, f)
    for f in files["dim"]:
        read_dimension(col, f)
    roles = []
    for rid, r in col.roles.items():
        cons = [c for i, c in col.constructs if i == rid]
        roles.append({**r, "name": r["name"] or rid, "constructs": cons,
                      "cubes": sorted({c["object"].split(" / ")[0] for c in cons if c["scope"].startswith("cube")})})
    roles.sort(key=lambda r: r["name"].lower())
    return {"project": os.path.basename(os.path.normpath(folder)), "roles": roles}


def converter_view(folder, role_playing="merge"):
    """What the converter generates today: {role name: {cube name: {filters, report, incomplete}}}.

    The converter converts one cube at a time (the first one by default), so every cube is converted in turn.
    """
    import gen_tmdl
    ir = parse_md.parse_project(folder)
    out = {}
    for cube in ir["cubes"] or [None]:
        gen = gen_tmdl.Generator(ir, cube_name=cube and cube["name"], options={"mdx_patterns": True, "role_playing": role_playing}).build()
        for r in gen.roles:
            items = [i for i in gen.report.items if i["area"] == "security"
                     and (i["object"] == r["name"] or i["object"].startswith(r["name"] + " / "))]
            out.setdefault(r["name"], {})[gen.cube["name"] if gen.cube else "-"] = {
                "filters": {t: " && ".join(f"({x})" for x in fs) if len(fs) > 1 else fs[0]
                            for t, fs in r["filters"].items()},
                "report": [{"object": i["object"], "feature": i["feature"], "level": i["automation"],
                            "status": i["status"]} for i in items],
                "incomplete": bool(r.get("incomplete")),
            }
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", action="append", help="project folder (replaces the default list)")
    ap.add_argument("--json", help="write the result to this file")
    ap.add_argument("--converter", action="store_true", help="also run the converter on each project")
    ap.add_argument("--role-playing", choices=["merge", "copy"], default="merge",
                    help="with --converter: the converter mode (copy = one table per role)")
    a = ap.parse_args(argv)
    projects = [(os.path.basename(os.path.normpath(p)), p) for p in a.project] if a.project else \
        [(n, p) for n, p in DEFAULT_PROJECTS if os.path.isdir(p)]
    result, total = [], 0
    for label, path in projects:
        inv = inventory(path)
        inv["label"] = label
        if a.converter:
            cv = converter_view(path, a.role_playing)
            for r in inv["roles"]:
                r["converter"] = cv.get(r["name"])
        result.append(inv)
        total += len(inv["roles"])
        print(f"\n## {label}: {len(inv['roles'])} roles")
        for r in inv["roles"]:
            print(f"- {r['name']} (id {r['id']}; {len(r['members'])} members; cubes: {', '.join(r['cubes']) or '-'})")
            for c in r["constructs"]:
                print(f"    [{c['scope']}] {c['object']}: {c['kind']}")
            if not r["constructs"]:
                print("    (no permission at all)")
            for cube, cv in (r.get("converter") or {}).items():
                for t, f in cv["filters"].items():
                    print(f"    converter [{cube}] tablePermission {t} = {f}")
                for c in cv["report"]:
                    print(f"    converter [{cube}]: {c['object']}: {c['feature']} ({c['level']}, {c['status']})")
                if not cv["report"] and not cv["filters"]:
                    print(f"    converter [{cube}]: modelPermission read, no filter, no report item")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1, ensure_ascii=False)
    print(f"\nRoles: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
