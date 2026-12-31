"""Equivalence test: original MD cube (MDX) vs converted Tabular model (DAX) on the same data.

For every converted measure (base + translated calculated measures) and every visible attribute of the
preferred role of each cube dimension, compares values per member caption. Writes validation-report.md/.json.

Usage: python compare.py <md_project_folder> <out_dir> --md localhost:55013 --md-db "AW MD EE"
                         --tab localhost:53445 --tab-db "AW MD2Tab EE" [--max-members 400]
"""
import argparse
import collections
import json
import math
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import parse_md  # noqa: E402
import gen_tmdl  # noqa: E402
import mdx  # noqa: E402
import tom  # noqa: E402


def mdx_name(s):
    return "[" + s.replace("]", "]]") + "]"


def norm_caption(v):
    if v is None:
        return "(blank)"
    s = str(v).strip()
    if s == "":
        return "(blank)"
    try:
        f = float(s)
        if not math.isnan(f) and not math.isinf(f):
            return repr(round(f, 9)).removesuffix(".0")
    except ValueError:
        pass
    return s


def num(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return None if math.isnan(f) else f


def same(a, b, rel=1e-6):
    a, b = num(a), num(b)
    if a is None or b is None:
        return (a in (None, 0, 0.0)) and (b in (None, 0, 0.0))
    if isinstance(a, str) or isinstance(b, str):
        return str(a) == str(b)
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= rel * max(1.0, abs(a), abs(b))


def m2m_wired(report_items, group_name, cube_dim_name):
    """True when the generator wired the many-to-many relationship of this group and cube dimension."""
    return any(i["feature"] == "many-to-many" and i["status"] == "converted"
               and i["object"].startswith(f"{group_name} x {cube_dim_name} via ") for i in report_items)


def scope_excuses(scope_text, names, mg_measures, applied):
    """measure -> reason for the measures whose values an unconverted SCOPE/assignment changes. A measure whose
    SCOPE was reproduced as measure steps (`applied`) is not in it: its differences stay real failures.
    Stored measures are also found through MeasureGroupMeasures("group"); calculated ones only by name."""
    return {n: "targeted by SCOPE/assignment (not converted)" for n in names
            if n not in applied and mdx.targets_measure(scope_text, n, mg_measures)}


def writeback_excuses(cube):
    """measure -> reason for the stored measures of a measure group with writeback partitions: MD adds the cell writes
    (rows of the writeback table) to the values, the conversion does not carry them. The reason is only an excuse
    where the difference fits the size of the writes (`writeback_check`)."""
    return {m["name"]: "measure group has writeback (not converted): MD includes the cell writes"
            for g in cube["measure_groups"] if g.get("writeback_partitions") for m in g["measures"]}


def writeback_check(bad, info, agg):
    """Can the writes explain the differences of one comparison? `bad` holds (member, MD value, Tabular value),
    `info` the entry of the measure in sql-checks.json (`writeback`: rows and sum of |value| of the writeback table).
    "within": every difference is at most the sum of |writes|, so the writes can account for it. "exceeds": at least
    one is larger, the writeback table is empty, or (without SQL numbers) the Tabular value is about a whole
    multiple (2x, 3x...) of MD, the signature of a fact read twice. The bound holds for Sum measures only."""
    if info is not None and "abs_sum" in info:
        if not info.get("rows") or not info["abs_sum"]:
            return "exceeds"
        limit = info["abs_sum"] if agg == "Sum" else None
    else:
        limit = None
    for _, md, tab in bad:
        m, t = num(md), num(tab)
        t = 0.0 if t is None else t
        m = 0.0 if m is None else m
        if limit is not None:
            if abs(m - t) > limit * (1 + 1e-9) + 1e-9:
                return "exceeds"
        elif m and abs(t / m - round(t / m)) < 0.02 and round(t / m) >= 2:
            return "exceeds"
    return "within"


def dependency_excuses(because, base):
    """measure -> reason for the measures that read, directly or through a chain, a measure in `base`.
    `because` maps a measure to the measures that made the generator mark it `review` (annotation
    MD2TAB_ReviewBecause). Their differences are as unproven as the measure they read; whether that holds for a
    given attribute is decided in `settle_gaps` (the measure read must not pass there)."""
    out, root, changed = {}, dict(base), True    # root: measure -> the reason at the start of its chain
    while changed:
        changed = False
        for m, hit in because.items():
            if m in root:
                continue
            src = next((h for h in hit if h in root), None)
            if src is not None:
                root[m] = root[src]
                out[m] = f"reads [{src}], whose difference is not reproduced ({root[src]})"
                changed = True
    return out


def parse_because(value):
    """MD2TAB_ReviewBecause: a JSON list (older output: names joined by ', ')."""
    try:
        v = json.loads(value)
        if isinstance(v, list):
            return [str(x) for x in v]
    except ValueError:
        pass
    return [x.strip() for x in value.split(", ")]


def read_tmdl_measures(tdir):
    """(status, patterns, because) per measure name from the table files of a TMDL folder (agents edit placeholders
    in place, so the files, not the generator, say what a measure is now)."""
    status, patterns, because = {}, {}, {}
    for fn in os.listdir(tdir):
        cur = None
        for line in open(os.path.join(tdir, fn), encoding="utf-8"):
            mm = re.match(r"\tmeasure ('(?:[^']|'')+'|[^ =]+)", line)
            if mm:
                cur = mm.group(1).strip("'").replace("''", "'")
            ms_ = re.match(r"\t\tannotation MD2TAB_Status = (\S+)", line)
            if ms_ and cur:
                status[cur] = ms_.group(1)
            mb = re.match(r"\t\tannotation MD2TAB_ReviewBecause = (.+)$", line)
            if mb and cur:
                because[cur] = parse_because(mb.group(1).strip())
            mp = re.match(r"\t\tannotation MD2TAB_Patterns = (.+)$", line)
            if mp and cur:
                patterns[cur] = mp.group(1)
    return status, patterns, because


def resolve_pins(const, cube, ir):
    """`const` with its pinned dimensions as lower-cased cube dimension names (the script may use the name or an ID).
    None when a pinned dimension is unknown, has a default member or a non-aggregatable attribute: a query without
    that dimension then sits on the default member, not on [All], so outside the SCOPE."""
    if not const:
        return None
    script, names = cube.get("mdx_script") or "", set()
    for pin in const["all_dims"]:
        hits = [c for c in cube["dimensions"] if pin in (c["name"].lower(), c["id"].lower(), c["dimension_id"].lower())]
        if not hits:
            return None
        for c in hits:
            dim = ir["dimensions"].get(c["dimension_id"])
            ids = "|".join(re.escape(x) for x in (c["name"], c["id"], c["dimension_id"]))
            moved = re.search(r"Update\s+Dimension\s+\[?(?:" + ids + r")(?=[\].\s,]).*?Default_Member", script, re.I | re.S)
            if dim is None or moved or any(a.get("default_member") or not a.get("is_aggregatable", True)
                                           for a in dim["attributes"]):
                return None
            names.add(c["name"].lower())
    return {**const, "all_dims": names}


def scope_value_check(const, cube_dim, bad, counts=None):
    """Does the value assigned by an unconverted SCOPE account for the differences of one comparison?
    `const` comes from mdx.constant_assignment, `bad` holds (member, MD value, Tabular value). The comparison sits on
    the SCOPE cells only outside the dimensions pinned to [All], so those stay unknown (None). Other attributes of a
    pinned dimension stay unknown too: slicing them may move the coordinate of the pinned attribute.
    `counts` gives how many MD members share a caption: their values are summed, so the sum is what must match.
    "explained" = MD shows the assigned value on every differing member, "contradicted" = on at least one it does not."""
    if not const or cube_dim.lower() in const["all_dims"]:
        return None

    def shows(b, v):    # an assigned 0 is a value: an empty MD cell means the SCOPE does not reach it
        n = num(b[1])
        return n is None if v is None else n is not None and same(n, v * (counts or {}).get(b[0], 1))
    ok = all(any(shows(b, v) for v in const["values"]) for b in bad)
    return "explained" if ok else "contradicted"


def leftover_status(rest, dup, agg):
    """After the member-by-member excuses: `grain` only when what is left sits on shared captions of a non-additive
    measure. Those MD values are summed per caption, which means nothing for a ratio; for Sum or Count the sum still
    has to match, so the difference stays `fail`."""
    return "grain" if agg == "calc" and dup and all(b[0] in dup for b in rest) else "fail"


def settle_gaps(results):
    """Turn raw failures into `known-gap` or `unverified` only where the excuse really covers them (mutates `results`).

    A failure carries `_attr_reason` (gap of the attribute, dimension or table: discretization, broken attribute
    relationship, M2M not wired), `_meas_reason` (gap of the measure: ByAccount, measure expression) and
    `_scope_reason` (a SCOPE/assignment changes the measure's values).
    - SCOPE: `_scope_check` (scope_value_check) binds the excuse to the assigned value where the script allows it.
      "explained" is a `known-gap`, "contradicted" stays `fail`. Without a check the difference may be caused by the
      SCOPE, but this is not shown for the members it covers: status `unverified`, never `known-gap`, counted apart.
    - An attribute-level excuse says nothing about the measure itself. It is accepted only when the same measure
      has no failure on an attribute without such a gap (a measure wrong on a clean attribute is wrong everywhere).
    - A measure-level excuse names the unconverted construct itself and is accepted, unless the SCOPE check above
      says "contradicted".
    """
    clean_fail = {r["measure"] for r in results if r.get("status") == "fail" and not r.get("_attr_reason")}
    for r in results:
        attr, meas, scope = r.pop("_attr_reason", None), r.pop("_meas_reason", None), r.pop("_scope_reason", None)
        check = r.pop("_scope_check", None)
        wb, wb_check = r.pop("_wb_reason", None), r.pop("_wb_check", None)
        if r.get("status") != "fail":
            continue
        if wb and not scope and wb_check == "within":
            r["status"], r["reason"] = "unverified", wb
        elif wb and not scope and wb_check == "exceeds":
            r["reason"] = f"not excused: {wb}, but the difference is larger than the writes (or the write table is empty)"
        elif scope and check == "explained":
            r["status"], r["reason"] = "known-gap", f"{scope}: MD shows the assigned value on every differing member"
        elif scope and check == "contradicted":
            r["reason"] = f"not excused: {scope}, but MD does not show the assigned value on every differing member"
        elif scope:
            r["status"], r["reason"] = "unverified", scope
        elif attr and r["measure"] not in clean_fail:
            r["status"], r["reason"] = "known-gap", attr
        elif meas:
            r["status"], r["reason"] = "known-gap", meas
        elif attr:
            r["reason"] = (f"not excused: {attr}, but the measure also differs on attributes without a known gap")
    # readers of an unproven measure: unverified only where the measure they read does not pass on the same
    # attribute (if it passes there, their own difference has another cause); repeated along chains of readers
    changed = True
    while changed:
        changed = False
        seen = {(r.get("dimension"), r["attribute"], r["measure"]): r["status"] for r in results
                if "measure" in r and "attribute" in r}
        for r in results:
            dep = r.pop("_dep", None) if r.get("status") != "fail" else r.get("_dep")
            if r.get("status") != "fail" or not dep or "attribute" not in r:
                continue
            reason, hits = dep
            if any((r.get("dimension"), r["attribute"], h) in seen
                   and seen[(r.get("dimension"), r["attribute"], h)] not in ("pass", "skipped") for h in hits):
                r["status"], r["reason"] = "unverified", reason
                changed = True
    for r in results:
        r.pop("_dep", None)


def md_errors(names, cells):
    """{measure: reason} of the measures that show no value and at least one cell in error. `cells` are the
    (state, value) pairs of tom.query_cells with the measures `names` on the columns axis."""
    out = {}
    for i, name in enumerate(names):
        column = cells[i::len(names)]
        errors = [v for state, v in column if state == "error"]
        if errors and not any(state == "value" for state, _ in column):
            out[name] = (f"MD returns no value: {len(errors)} of {len(column)} cells are errors, "
                         f"{len(column) - len(errors)} empty; first error: {errors[0]}")
    return out


def read_md_errors(names, server, database, q_mdx):
    """(reasons as md_errors, reason or None when the cells could not be read). A failed read must not end the run
    before validation.json is written, and it proves nothing about the cells either."""
    if not names:
        return {}, None
    try:
        return md_errors(names, tom.query_cells(server, database, q_mdx)), None
    except Exception as ex:
        return {}, "MD shows no value and its cells could not be checked for errors: " + " ".join(str(ex).splitlines()[:1])[:300]


def exit_code(counts):
    """1 when the comparison did not prove anything: a `fail`, a query that errored, or nothing compared at all
    (an MD database without a cube answers every question with an error)."""
    if counts.get("fail") or counts.get("mdx_error") or counts.get("dax_error"):
        return 1
    return 0 if counts.get("pass") else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("out_dir")
    ap.add_argument("--md", required=True)
    ap.add_argument("--md-db", required=True)
    ap.add_argument("--tab", required=True)
    ap.add_argument("--tab-db", required=True)
    ap.add_argument("--max-members", type=int, default=400)
    ap.add_argument("--role-playing", choices=["merge", "copy"], default=None,
                    help="as in `convert`; default: the mode `convert` recorded in conversion-report.json. A mode that "
                         "differs from the recorded one is refused (the tables would not match)")
    ap.add_argument("--cube", help="cube converted with `convert --cube`; default: first cube of the project")
    a = ap.parse_args()

    try:
        ir = parse_md.parse_project(a.project)
    except ValueError as e:
        ap.error(str(e))
    if a.cube and a.cube.lower() not in [c["name"].lower() for c in ir["cubes"]]:
        ap.error(f"no cube named {a.cube!r} in the project")
    recorded = "merge"
    try:
        with open(os.path.join(a.out_dir, "conversion-report.json"), encoding="utf-8") as f:
            recorded = json.load(f).get("role_playing") or "merge"
    except (OSError, ValueError):
        pass
    if a.role_playing and a.role_playing != recorded:
        ap.error(f"--role-playing {a.role_playing} but {a.out_dir} was converted with --role-playing {recorded}")
    gen = gen_tmdl.Generator(ir, cube_name=a.cube, options={"role_playing": recorded}).build()
    ir = gen.ir   # the copy mode works on its own copy of the IR (copied dimensions)
    cube = gen.cube
    md_measure_names = {m["name"] for g in cube["measure_groups"] for m in g["measures"]}
    calc_names = set()
    import mdx
    for s in mdx.parse_script(cube.get("mdx_script") or ""):
        if s["kind"] == "create_member" and s.get("is_measure"):
            calc_names.add(s["name"])

    # known semantic gaps (reported by the generator) -> classified separately from real failures
    import mdx_scope
    scope_text = mdx_scope.value_subjects(mdx.parse_script(cube.get("mdx_script") or ""))
    gap_measures = {}
    scope_measures = {}    # measures whose values a SCOPE/assignment changes and the conversion did not reproduce
    mg_measures = {g["name"].lower(): {m["name"] for m in g["measures"]} for g in cube["measure_groups"]}
    applied = set()        # SCOPE reproduced as measure steps: its value differences stay real failures
    rep_path = os.path.join(a.out_dir, "conversion-report.json")
    if os.path.exists(rep_path):
        for it in json.load(open(rep_path, encoding="utf-8")).get("items", []):
            if it.get("feature") == "SCOPE assignments" and it.get("status") in ("pattern", "review"):
                applied.add(it["object"].strip("[]"))
    unbounded = mdx.targets_unbounded_measures(scope_text)
    for g in cube["measure_groups"]:
        for m in g["measures"]:
            if m["aggregate_function"] in ("ByAccount", "None"):
                gap_measures[m["name"]] = f"AggregateFunction={m['aggregate_function']}"
            if m.get("measure_expression"):
                gap_measures[m["name"]] = "MeasureExpression"
    scope_measures.update(scope_excuses(scope_text, md_measure_names | calc_names, mg_measures, applied))
    script = mdx.parse_script(cube.get("mdx_script") or "")
    wb_measures, wb_info = writeback_excuses(cube), {}
    scope_consts = {n: resolve_pins(mdx.constant_assignment(script, n, mg_measures), cube, ir) for n in scope_measures}
    gap_attrs, gap_dims = {}, {}
    for dim in ir["dimensions"].values():
        for att in dim["attributes"]:
            if att["discretization_method"] and att["discretization_method"] != "None":
                gap_attrs[(dim["id"], att["name"])] = "discretization"

    # attributes whose MD values are unreliable because the data violates a declared attribute relationship
    sqlc = os.path.join(a.out_dir, "sql-checks.json")
    if os.path.exists(sqlc):
        chk = json.load(open(sqlc, encoding="utf-8"))
        wb_info = chk.get("writeback") or {}
        for x in chk.get("attribute_relationships", []):
            if not x.get("violations"):
                continue
            dim = ir["dimensions"][x["dimension"]]
            by_name = {att["name"]: att for att in dim["attributes"]}
            todo, seen_a = [x["to"]], set()
            while todo:
                n = todo.pop()
                if n in seen_a or n not in by_name:
                    continue
                seen_a.add(n)
                gap_attrs.setdefault((dim["id"], n), f"data violates attribute relationship {x['from']} -> {x['to']}")
                ids = {att["id"]: att["name"] for att in dim["attributes"]}
                todo += [ids.get(r["attribute"]) for r in by_name[n]["relationships"]]
    mg_by_table = collections.defaultdict(list)
    for g in cube["measure_groups"]:
        if g["id"] in gen.mg_table:
            mg_by_table[gen.mg_table[g["id"]].name].append(g)
    related = collections.defaultdict(set)      # table -> cube dimension names related in MD
    table_gap = {}
    dim_gap = {}                                # (table, cube dim) -> reason
    for tname, groups in mg_by_table.items():
        for g in groups:
            for md in g["dimensions"]:
                cdim = gen.cube_dims.get(md["cube_dimension"])
                if cdim is None:
                    continue
                if md["type"] in ("Regular", "Reference", "ManyToMany"):
                    related[tname].add(cdim["name"])
                if cdim["dimension_id"] in gap_dims:
                    if md["type"] == "ManyToMany":
                        # default member reached through M2M (e.g. DirectSlice) only matters when slicing that dim
                        dim_gap[(tname, cdim["name"])] = gap_dims[cdim["dimension_id"]]
                    else:
                        table_gap[tname] = gap_dims[cdim["dimension_id"]]
                wired = m2m_wired(gen.report.items, g["name"], cdim["name"])
                if md["type"] == "ManyToMany" and not wired:
                    dim_gap.setdefault((tname, cdim["name"]), "many-to-many dimension (not auto-wired)")

    # measure status as currently in the TMDL folder (agents edit placeholders in place)
    tmdl_status, tmdl_patterns, tmdl_because = read_tmdl_measures(os.path.join(a.out_dir, "tmdl", "tables"))
    dep_measures = dependency_excuses(tmdl_because, scope_measures)

    # measures to test, grouped by home table
    tests = collections.OrderedDict()
    for t in gen.tables.values():
        ms = []
        for m in t.measures:
            src_name = m.name.rstrip()
            if src_name not in md_measure_names and src_name not in calc_names:
                continue
            if tmdl_status.get(m.name, m.annotations.get("MD2TAB_Status")) == "placeholder":
                continue
            ms.append((src_name, m.name))
        if ms:
            tests[t.name] = ms

    # attributes: preferred role per db dimension (cube dim whose name == table, else first)
    attrs = []
    for dim_id, t in gen.dim_tables.items():
        roles = [cd for cd in cube["dimensions"] if cd["dimension_id"] == dim_id]
        cd = next((r for r in roles if r["name"] == t.name), roles[0] if roles else None)
        if cd is None:
            continue
        dim = ir["dimensions"][dim_id]
        for att in dim["attributes"]:
            if att["usage"] == "Parent" or not att["enabled"]:
                continue
            ov = cd["attributes"].get(att["id"], {})
            if ov.get("enabled") == "false":
                continue
            col = gen.dim_attr_cols[dim_id].get(att["id"])
            if col is None or t.columns[col].datatype == "dateTime":
                continue
            attrs.append((cd["name"], att["name"], t.name, col, dim_id))

    date_dim = next((d["id"] for d in ir["dimensions"].values() if d.get("type") == "Time"), None)
    results = []
    t0 = time.time()
    for cd_name, att_name, tname, col, dim_id in attrs:
        c, r = tom.query(a.tab, a.tab_db, f"EVALUATE ROW(\"n\", COUNTROWS(VALUES({gen_tmdl.dax_col(tname, col)})))")
        n = r[0][0]
        if n > a.max_members:
            results.append({"dimension": cd_name, "attribute": att_name, "status": "skipped",
                            "reason": f"{n} members > {a.max_members}"})
            continue
        _, allv = tom.query(a.tab, a.tab_db, f"EVALUATE VALUES({gen_tmdl.dax_col(tname, col)})")
        tab_members = {norm_caption(x[0]) for x in allv}
        for ft, ms in tests.items():
            if cd_name not in related.get(ft, set()):
                continue
            mdx_meas = ", ".join(f"[Measures].{mdx_name(src)}" for src, _ in ms)
            q_mdx = (f"SELECT {{{mdx_meas}}} ON 0, NON EMPTY {mdx_name(cd_name)}.{mdx_name(att_name)}."
                     f"{mdx_name(att_name)}.MEMBERS ON 1 FROM {mdx_name(cube['name'])}")
            dax_meas = ", ".join(f"\"m{i}\", {gen_tmdl.dax_table(ft)}[{tm.replace(']', ']]')}]" if False else
                                 f"\"m{i}\", [{tm.replace(']', ']]')}]" for i, (_, tm) in enumerate(ms))
            q_dax = f"EVALUATE SUMMARIZECOLUMNS({gen_tmdl.dax_col(tname, col)}, {dax_meas})"
            try:
                _, mrows = tom.query(a.md, a.md_db, q_mdx)
            except Exception as ex:
                results.append({"dimension": cd_name, "attribute": att_name, "fact": ft, "status": "mdx_error",
                                "reason": str(ex)[:300]})
                continue
            try:
                _, drows = tom.query(a.tab, a.tab_db, q_dax)
            except Exception as ex:
                results.append({"dimension": cd_name, "attribute": att_name, "fact": ft, "status": "dax_error",
                                "reason": str(ex)[:300]})
                continue
            # MDX rows: [caption, m0, m1...]; duplicated captions (composite keys) are summed for comparison
            mdv, dup = collections.defaultdict(lambda: [None] * len(ms)), set()
            seen = collections.Counter(norm_caption(x[0]) for x in mrows)
            for row in mrows:
                k = norm_caption(row[0])
                if seen[k] > 1:
                    dup.add(k)
                cur = mdv[k]
                for i in range(len(ms)):
                    v = num(row[1 + i])
                    cur[i] = v if cur[i] is None else (cur[i] + v if isinstance(v, float) and isinstance(cur[i], float) else cur[i])
            dxv = {norm_caption(row[0]): [num(v) for v in row[1:]] for row in drows}
            if "(blank)" in dxv and "Unknown" in mdv and "(blank)" not in mdv:
                dxv["Unknown"] = dxv.pop("(blank)")
            silent = [src for i, (src, _) in enumerate(ms)
                      if src in calc_names and all(v[i] is None for v in mdv.values())]
            axis0 = ", ".join(f"[Measures].{mdx_name(s)}" for s in silent)
            errors, unread = read_md_errors(
                silent, a.md, a.md_db, f"SELECT {{{axis0}}} ON 0, {mdx_name(cd_name)}.{mdx_name(att_name)}."
                                       f"{mdx_name(att_name)}.MEMBERS ON 1 FROM {mdx_name(cube['name'])}")
            for i, (src, tm) in enumerate(ms):
                keys = set(k for k, v in mdv.items() if v[i] not in (None, 0.0)) | \
                       set(k for k, v in dxv.items() if v[i] not in (None, 0.0))
                bad = []
                for k in sorted(keys):
                    mv = mdv.get(k, [None] * len(ms))[i]
                    dv = dxv.get(k, [None] * len(ms))[i]
                    if not same(mv, dv):
                        bad.append((k, mv, dv))
                agg = next((m["aggregate_function"] for g in cube["measure_groups"] for m in g["measures"]
                            if m["name"] == src), "calc")
                status = "pass" if not bad else ("grain" if dup and all(b[0] in dup for b in bad) else "fail")
                reason, all_bad = None, bad
                if src in errors:
                    # decided before any excuse: every excuse explains a difference between two numbers, and MD has
                    # none. The data reader shows the errors as empty, so an empty Tabular column is no proof either.
                    status, reason = ("fail" if bad else "unverified"), errors[src]
                elif status == "fail":
                    # explain member by member; only unexplained members keep the comparison failing
                    why = set()
                    rest = []
                    pats = tmdl_patterns.get(tm, "")
                    for b in bad:
                        if isinstance(b[1], str) and b[2] is None and "text label next to numbers" in pats:
                            why.add("MDX returns a text label, the measure returns BLANK() by design (no variant "
                                    "measures)")
                        elif dim_id == date_dim and ("DATEADD" in pats or "DATESYTD" in pats):
                            why.add("time navigation by DAX date functions (default); MD navigates members by "
                                    "position - differs where period attributes disagree with the dates "
                                    "(--time-shift positional matches)")
                        elif b[2] in (None, 0.0) and b[0] == "Unknown":
                            why.add("MD shows the Unknown member (UnknownMember=Visible) even without unmatched rows")
                        elif b[2] in (None, 0.0) and b[0] not in tab_members:
                            why.add("members without key-level rows (snowflake outrigger) are not in the flattened "
                                    "Tabular table")
                        else:
                            rest.append(b)
                    if not rest:
                        status, reason = "known-gap", "; ".join(sorted(why))
                    else:
                        bad = rest
                        status = leftover_status(rest, dup, agg)
                        if status == "grain" and why:   # the excused members stay visible on the row
                            reason = "; ".join(sorted(why))
                unchecked = bool(unread) and src in silent
                if unchecked:
                    # an excuse needs a number in MD and nobody knows whether these cells hold errors: a difference
                    # stays `fail`, everything else is unproven, and the row always says why
                    status = "fail" if status == "fail" else "unverified"
                    reason = f"{unread}; {reason}" if reason else unread
                row_ = {"dimension": cd_name, "attribute": att_name, "fact": ft, "measure": src,
                        "aggregate": agg, "members": len(keys), "status": status, "reason": reason,
                        "not_duplicated": [b[0] for b in all_bad if b[0] not in dup][:20],
                        "excused": len(all_bad) - len(bad),
                        "mismatches": len(bad), "examples": bad[:3]}
                if status == "fail" and src not in errors and not unchecked:  # excuses are settled after all comparisons (settle_gaps)
                    row_["_attr_reason"] = (gap_attrs.get((dim_id, att_name)) or dim_gap.get((ft, cd_name))
                                            or table_gap.get(ft))
                    row_["_meas_reason"] = gap_measures.get(src)
                    row_["_scope_reason"] = scope_measures.get(src)
                    row_["_scope_check"] = scope_value_check(scope_consts.get(src), cd_name, bad, seen)
                    if src in wb_measures:
                        row_["_wb_reason"] = wb_measures[src]
                        row_["_wb_check"] = writeback_check(bad, wb_info.get(src), agg)
                    if src in dep_measures:
                        row_["_dep"] = (dep_measures[src], tmdl_because[src])
                results.append(row_)
    settle_gaps(results)
    elapsed = time.time() - t0

    json.dump(results, open(os.path.join(a.out_dir, "validation.json"), "w", encoding="utf-8"), indent=1,
              default=str)
    cnt = collections.Counter(r["status"] for r in results)
    by_measure = collections.defaultdict(collections.Counter)
    for r in results:
        if "measure" in r:
            by_measure[r["measure"]][r["status"]] += 1
    L = ["# Validation report – MDX (original MD) vs DAX (converted Tabular)", "",
         f"- MD: `{a.md}` / `{a.md_db}`; Tabular: `{a.tab}` / `{a.tab_db}`; same SQL source.",
         f"- Comparisons (measure × attribute): " + ", ".join(f"{k}={v}" for k, v in sorted(cnt.items())),
         f"- Attributes tested: {len(attrs)}; measures tested: {sum(len(v) for v in tests.values())}; "
         f"elapsed {elapsed:.0f}s",
         "- `grain`: unexplained differences only on member captions that are duplicated in MD (composite key, "
         "Tabular merges by name); other differing members are counted in `excused` with their reason.", "",
         "- `unverified`: difference on a measure changed by an unconverted SCOPE, or a measure whose MD cells are "
         "errors (nothing to compare with); neither explained nor passed (see the section below).",
         "- `known-gap`: difference explained by a reported conversion gap (ByAccount, discretization, an "
         "unconverted SCOPE whose assigned value MD shows on every differing member, "
         "default member, currency conversion).", "",
         "## Per measure", "", "| measure | aggregate | pass | fail | unverified | known-gap | grain | errors |",
         "|---|---|---|---|---|---|---|---|"]
    aggs = {r["measure"]: r["aggregate"] for r in results
                if "measure" in r and "attribute" in r}
    for m, c in sorted(by_measure.items()):
        L.append(f"| {m} | {aggs[m]} | {c['pass']} | {c['fail']} | {c['unverified']} | {c['known-gap']} | {c['grain']} | "
                 f"{c['mdx_error'] + c['dax_error']} |")
    if unbounded:
        L += ["", "## Warning", "",
              "A SCOPE/assignment targets `Measures.Members`, `AllMembers` or `Children`. It is not bound to any "
              "measure here, so it excuses no difference: failures stay `fail`."]
    unver = [r for r in results if r["status"] == "unverified"]
    if unver:
        by_m = collections.defaultdict(list)
        for r in unver:
            by_m[r["measure"]].append(r)
        L += ["", f"## Unverified: {len(unver)} comparisons of {len(by_m)} measures", "",
              "Either MD and Tabular differ and the measure is changed by a SCOPE/assignment that the conversion did "
              "not reproduce (the difference is probably that SCOPE, but this is **not proven** for the members it "
              "covers), or the cube returns an error for the measure, so there is no number to compare with (the "
              "reason says which). They are not counted as known gaps and not as passed.", "",
              "| measure | comparisons | reason (first comparison) |", "|---|---|---|"]
        for m, rs in sorted(by_m.items()):
            L.append(f"| {m} | {len(rs)} | {rs[0]['reason']} |")
    fails = [r for r in results if r["status"] == "fail"]
    if fails:
        L += ["", "## Failures (first 60)", "", "| measure | dimension.attribute | mismatches | examples (member, MDX, DAX) |",
              "|---|---|---|---|"]
        for r in fails[:60]:
            ex = "; ".join(f"{k}: {mv} vs {dv}" for k, mv, dv in r["examples"])
            ex += f" ({r['reason']})" if r.get("reason") else ""
            L.append(f"| {r['measure']} | {r['dimension']}.{r['attribute']} | {r['mismatches']}/{r['members']} | {ex} |")
    errs = [r for r in results if r["status"] in ("mdx_error", "dax_error", "skipped")]
    if errs:
        L += ["", "## Errors / skipped", ""]
        for r in errs[:40]:
            L.append(f"- {r['status']} {r['dimension']}.{r['attribute']} {r.get('fact', '')}: {r.get('reason', '')}")
    open(os.path.join(a.out_dir, "validation-report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(dict(cnt), f"{elapsed:.0f}s")
    return exit_code(cnt)


if __name__ == "__main__":
    sys.exit(main())
