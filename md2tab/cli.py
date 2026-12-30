"""md2tab CLI: convert an SSAS Multidimensional project folder to a Tabular TMDL folder + report.

Usage:
  python cli.py analyze <md_project_folder> --out <out_dir> [--cube NAME] [--fiscal-year-end 6/30]
  python cli.py convert <md_project_folder> --out <out_dir> [--target ssas|pbi] [--cube NAME]
                        [--server localhost] [--database AdventureWorksDW2022] [--name DbName]
                        [--pc-depth 6] [--no-validate] [--no-mdx-patterns] [--time-shift dateadd|positional] [--role-playing merge|copy] [--current-member slicer|grouping] [--fiscal-year-end 6/30]
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import parse_md  # noqa: E402
import gen_tmdl  # noqa: E402
import write_tmdl  # noqa: E402


def hierarchy_order_checks(gen):
    """Consecutive levels of every user hierarchy with their order columns (sortBy, else the column)."""
    out = []
    for t in gen.tables.values():
        for h in t.hierarchies:
            if h.description == "Naturalized MD parent-child hierarchy":
                continue
            for (pname, pcol), (cname, ccol) in zip(h.levels, h.levels[1:]):
                out.append({"table": t.name, "hierarchy": h.name, "parent": pname, "child": cname,
                            "parent_sort": t.columns[pcol].sort_by or pcol,
                            "child_sort": t.columns[ccol].sort_by or ccol})
    return out


def write_report(gen, out_dir, validation, stats):
    items = gen.report.items
    with open(os.path.join(out_dir, "conversion-report.json"), "w", encoding="utf-8") as f:
        json.dump({"validation": validation, "stats": stats, "items": items,
                   # compare.py / check_sql.py read the mode; absent = merge (the default output stays as it was)
                   **({"role_playing": "copy"} if gen.opt.get("role_playing") == "copy" else {}),
                   "sort_checks": gen.pending_sort_checks,
                   "attribute_relationship_checks": gen.attr_rel_checks,
                   "utility_checks": getattr(gen, "utility_checks", []),
                   "hierarchy_order_checks": hierarchy_order_checks(gen)}, f, indent=1, ensure_ascii=False)
    by_level = collections.Counter(i["automation"] for i in items)
    by_status = collections.Counter(i["status"] for i in items)
    L = [f"# Conversion report – {gen.cube['name'] if gen.cube else 'dimensions only'}", "",
         f"- Source: `{gen.ir['project_folder']}`",
         f"- Target: `{gen.target}`",
         f"- TMDL validation (TOM deserialize): **{validation}**",
         "- Model: " + (", ".join(f"{k} {v}" for k, v in stats.items()) or "not counted (TOM validation did not run)"),
         f"- Items by automation level: " + ", ".join(f"{k}={v}" for k, v in sorted(by_level.items())),
         f"- Items by status: " + ", ".join(f"{k}={v}" for k, v in sorted(by_status.items())),
         "",
         "Automation levels: **A** deterministic, **B** pattern + agent judgment, **C** manual redesign.",
         "Statuses: `converted` done, `placeholder` object exists with BLANK()/FALSE() body, `manual` not generated, "
         "`review` generated but semantics may differ, `info` FYI, `dropped`/`skipped` not carried over.", ""]
    order = ["placeholder", "manual", "review", "pattern", "skipped", "dropped", "converted", "info"]
    for st in order:
        sel = [i for i in items if i["status"] == st]
        if not sel:
            continue
        L.append(f"## {st} ({len(sel)})")
        L.append("")
        L.append("| id | area | object | feature | lvl | detail |")
        L.append("|---|---|---|---|---|---|")
        for i in sel:
            det = (i["detail"] or "").replace("|", "\\|").replace("\n", " ")
            L.append(f"| {i['id']} | {i['area']} | `{i['object']}` | {i['feature']} | {i['automation']} | {det} |")
        L.append("")
    work = [i for i in items if i["status"] in ("placeholder", "manual", "review") and (i["original"] or i["suggestion"])]
    if work:
        L.append("## Work items (detail)")
        L.append("")
        for i in work:
            L.append(f"### {i['id']} {i['object']} – {i['feature']} ({i['automation']}, {i['status']})")
            L.append("")
            L.append(i["detail"] or "")
            if i["original"]:
                L.append("")
                L.append("Original:")
                L.append("```mdx")
                L.append(i["original"].strip())
                L.append("```")
            if i["suggestion"]:
                L.append("")
                L.append("Suggestion: " + i["suggestion"])
            L.append("")
    if gen.pending_sort_checks:
        L.append("## Data checks to run (sortByColumn uniqueness)")
        L.append("")
        for t, c, s in gen.pending_sort_checks:
            L.append(f"- `{t}[{c}]` sorted by `{t}[{s}]`: each value must map to one sort value.")
    with open(os.path.join(out_dir, "conversion-report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def convert(args):
    import ir_fingerprint
    ir = parse_md.parse_project(args.project)
    os.makedirs(args.out, exist_ok=True)
    prev_ir = ir_fingerprint.previous_ir(args.out)  # what check_sql.py fingerprinted, read before overwriting
    with open(os.path.join(args.out, "md.ir.json"), "w", encoding="utf-8") as f:
        json.dump(ir, f, indent=1, ensure_ascii=False)
    customs, utility_members = [], {}
    checks = os.path.join(args.out, "sql-checks.json")
    stale = False
    if os.path.exists(checks):  # custom rollup formulas read from the data by a previous check_sql.py run
        with open(checks, encoding="utf-8") as f:
            prev = json.load(f)
        if ir_fingerprint.matches(prev.get("ir_fingerprint"), ir, prev_ir):
            customs = prev.get("custom_rollups", [])
            utility_members = prev.get("utility_members", {})
            if prev.get("ir_fingerprint") != ir_fingerprint.of_ir(ir):  # migrate an old fingerprint once
                prev["ir_fingerprint"] = ir_fingerprint.of_ir(ir)
                with open(checks, "w", encoding="utf-8") as f:
                    json.dump(prev, f, indent=1, ensure_ascii=False)
        else:
            stale = bool(prev.get("custom_rollups") or prev.get("utility_members"))
    gen = gen_tmdl.Generator(ir, cube_name=args.cube, target=args.target,
                             options={"parent_child_depth": args.pc_depth, "mdx_patterns": args.mdx_patterns,
                                      "fiscal_year_end": args.fiscal_year_end, "time_shift": args.time_shift,
                                      "current_member": args.current_member,
                                      "role_playing": args.role_playing,
                                      "custom_rollups": customs, "utility_members": utility_members}).build()
    if stale:
        gen.report.add("model", "sql-checks.json", "custom rollup formulas", "C", "manual",
                       "sql-checks.json in the output folder was written for a different version of the MD project; "
                       "its custom rollup formulas and utility-dimension members were ignored. Run check_sql.py and "
                       "convert again.")
    name = args.name or (ir["database"]["name"] if ir.get("database") else None) or \
        (gen.cube["name"] if gen.cube else "Model")
    tmdl_dir = os.path.join(args.out, "tmdl")
    write_tmdl.write(gen, tmdl_dir, name, server=args.server, database=args.database)
    validation, stats = "skipped", {}
    if not args.no_validate:
        import tom
        db, err = tom.validate_tmdl(tmdl_dir)
        validation = "OK" if db is not None else f"FAILED: {err}"
        if db is not None:
            stats = tom.model_stats(db)
    pbip = None
    if gen.target == "pbi" and not args.no_pbip:
        import write_pbip
        if validation not in ("OK", "skipped"):
            write_pbip.remove(args.out, name)  # no stale project next to a model that failed validation
    if gen.target == "pbi" and validation in ("OK", "skipped") and not args.no_pbip:
        import write_pbip
        pbip = write_pbip.write(tmdl_dir, args.out, name)
        gen.report.add("model", os.path.basename(pbip), "Power BI project", "A", "info",
                       "PBIP wrapper: open the .pbip in Power BI Desktop; the semantic model folder holds a copy of "
                       "tmdl/. Set the Server and Database parameters, then refresh.")
    write_report(gen, args.out, validation, stats)
    print(f"{name}: validation={validation} stats={stats} report items={len(gen.report.items)}"
          + (f" pbip={os.path.basename(pbip)}" if pbip else ""))
    return 0 if validation in ("OK", "skipped") else 1


def analyze(args):
    """MDX script + KPI analysis: what maps to which Tabular object, with which class and DAX."""
    import mdx_map
    ir = parse_md.parse_project(args.project)
    gen = gen_tmdl.Generator(ir, cube_name=args.cube, options={"time_shift": args.time_shift,
                                                               "current_member": args.current_member,
                                                               "fiscal_year_end": args.fiscal_year_end,
                                                               "role_playing": args.role_playing,
                                                               "mdx_patterns": False}).build()
    if gen.cube is None:
        print("no cube in the project")
        return 1
    checks = os.path.join(args.out, "sql-checks.json")
    if os.path.exists(checks):  # utility dimensions are confirmed by data (check_sql.py on a convert output)
        import ir_fingerprint
        import mdx_scope
        with open(checks, encoding="utf-8") as f:
            prev = json.load(f)
        if ir_fingerprint.matches(prev.get("ir_fingerprint"), ir, ir_fingerprint.previous_ir(args.out)):
            gen.utility = mdx_scope.confirmed_utility(mdx_scope.utility_dimensions(ir, gen.cube),
                                                      prev.get("utility_members") or {})
    spec = mdx_map.spec_from_generator(gen, fiscal_year_end=args.fiscal_year_end, time_shift=args.time_shift,
                                       current_member=args.current_member)
    res = mdx_map.map_cube(spec, gen.cube)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "mdx-mapping.json"), "w", encoding="utf-8") as f:
        json.dump([{k: v for k, v in r.items() if k != "plan"} for r in res], f, indent=1, ensure_ascii=False,
                  default=str)
    by = collections.Counter((r["kind"], r["class"]) for r in res)
    L = [f"# MDX mapping – {gen.cube['name']}", "", f"- Source: `{ir['project_folder']}`",
         "- Classes: **A** deterministic and equal, **B** pattern (verify with numbers), **C** no DAX equivalent.",
         "- Counts: " + ", ".join(f"{k} {c}: {n}" for (k, c), n in sorted(by.items())), "",
         "| # | kind | object | class | status | target | reason |", "|---|---|---|---|---|---|---|"]
    for r in res:
        L.append(f"| {r['index'] if r['index'] is not None else ''} | {r['kind']} | `{r['object']}` | {r['class']} | "
                 f"{r['status']} | {r['target']} | {(r.get('reason') or '').replace('|', '/')} |")
    # the whole script as a dependency graph: what each statement writes and reads, in script order
    L += ["", "## Script order and dependencies", "",
          "Every statement in script order with the measures it assigns / defines (writes) and reads. A statement "
          "that reads a measure which is not converted is `blocked` (its numbers would be wrong); stored measures "
          "with refused assignments are read with a note.", "",
          "| # | object | writes | reads | class | status |", "|---|---|---|---|---|---|"]
    for r in res:
        if r["kind"] in ("CALCULATE", "SCOPE steps"):
            continue
        L.append(f"| {r['index'] if r['index'] is not None else ''} | `{r['object']}` | "
                 f"{', '.join(r.get('writes') or []) or '-'} | {', '.join(r.get('reads') or []) or '-'} | "
                 f"{r['class']} | {r['status']} |")
    L.append("")
    for r in res:
        L += [f"## {r['object']} ({r['kind']}, {r['class']}, {r['status']})", "", "```mdx", (r["original"] or "").strip(),
              "```", ""]
        if r.get("tmdl") or r.get("dax"):
            L += ["```dax" if not r.get("tmdl") else "```tmdl", r.get("tmdl") or r["dax"], "```", ""]
        if r.get("reason"):
            L += [f"Not mapped: {r['reason']}", ""]
        L += [f"- {n}" for n in r["notes"]] + [""]
    with open(os.path.join(args.out, "mdx-mapping.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(f"{gen.cube['name']}: " + ", ".join(f"{c}={n}" for c, n in
                                             sorted(collections.Counter(r['class'] for r in res).items())))
    return 0


def main():
    p = argparse.ArgumentParser(prog="md2tab")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert")
    c.add_argument("project")
    c.add_argument("--out", required=True)
    c.add_argument("--target", choices=["ssas", "pbi"], default="ssas")
    c.add_argument("--cube")
    c.add_argument("--server", default="localhost")
    c.add_argument("--database")
    c.add_argument("--name")
    c.add_argument("--pc-depth", type=int, default=6)
    c.add_argument("--no-validate", action="store_true")
    c.add_argument("--no-pbip", action="store_true", help="--target pbi: TMDL only, no Power BI project wrapper")
    c.add_argument("--mdx-patterns", action="store_true", default=True,
                   help="apply mdx_map patterns (default; navigation, calculation groups, named sets, KPIs)")
    c.add_argument("--no-mdx-patterns", dest="mdx_patterns", action="store_false",
                   help="v0 behaviour: deterministic MDX subset only, everything else as placeholders")
    c.add_argument("--fiscal-year-end", help='fiscal year end for --time-shift dateadd, e.g. "6/30"')
    c.add_argument("--time-shift", choices=["positional", "dateadd"], default="dateadd",
                   help="PrevMember/Lag/PeriodsToDate/ParallelPeriod: DAX time intelligence (DATEADD/DATESYTD, "
                        "default) or hierarchy order (positional, matches irregular calendars)")
    c.add_argument("--current-member", choices=["slicer", "grouping"], default="slicer",
                   help="CurrentMember level: grouped or filtered to one value (default) or grouped only "
                        "(ISINSCOPE; assignment steps and calculation items always follow a filter on one member too)")
    c.add_argument("--role-playing", choices=["merge", "copy"], default="merge",
                   help="database dimension used by several cube dimensions (roles): one table with one active and "
                        "inactive relationships (merge, default) or one table per cube dimension (copy)")
    an = sub.add_parser("analyze")
    an.add_argument("project")
    an.add_argument("--out", required=True)
    an.add_argument("--cube")
    an.add_argument("--fiscal-year-end")
    an.add_argument("--time-shift", choices=["positional", "dateadd"], default="dateadd")
    an.add_argument("--current-member", choices=["slicer", "grouping"], default="slicer")
    an.add_argument("--role-playing", choices=["merge", "copy"], default="merge")
    args = p.parse_args()
    try:
        args.project = parse_md.resolve_project_folder(args.project)
    except ValueError as e:
        p.error(str(e))
    try:
        if args.cmd == "convert":
            sys.exit(convert(args))
        if args.cmd == "analyze":
            sys.exit(analyze(args))
    except gen_tmdl.CubeNotFound as e:   # an unknown --cube name: a message, not a traceback
        p.error(str(e))


if __name__ == "__main__":
    main()
