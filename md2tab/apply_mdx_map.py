"""Apply mdx_map results to the Generator's model (opt-in: --mdx-patterns).

What is applied (everything else stays a report item):
- calculated measures the deterministic translator left as BLANK() placeholders -> mapped DAX
  (annotation MD2TAB_Status = pattern / converted),
- calculated members on non-measure dimensions -> calculation group per hierarchy,
- conditional FORMAT_STRING on those members -> formatStringDefinition of the calculation item,
- SCOPE FORMAT_STRING over measures -> formatStringDefinition of the measure,
- named sets -> flag columns / flag measures / calculated tables,
- KPIs -> kpi on the value measure + hidden goal measure.
Earlier generator report items for objects covered here get status `superseded`.
"""
import re
from collections import OrderedDict

import mdx
import mdx_map
from gen_tmdl import Column, Measure, map_format


class CalcGroup:
    def __init__(self, name, column):
        self.name, self.column = name, column
        self.items = []            # [name, expr, format expression or None]
        self.annotations = OrderedDict()


class CalcTable:
    def __init__(self, name, expr):
        self.name, self.expr = name, expr
        self.annotations = OrderedDict()


def dax_str(text):
    return '"' + text.replace('"', '""') + '"'


def apply(gen, fiscal_year_end=None, time_shift=None, current_member=None):
    spec = mdx_map.spec_from_generator(gen, fiscal_year_end=fiscal_year_end, time_shift=time_shift,
                                       current_member=current_member)
    positions = {}
    results = mdx_map.map_cube(spec, gen.cube, positions)
    for (table, name), dax in positions.items():  # hierarchy-order position columns used by navigation
        t = gen.tables.get(table)
        if t is not None and name not in t.columns:
            c = t.add_column(Column(name, "int64", dax=dax, hidden=True))
            c.annotations["MD2TAB_Status"] = "pattern"
            c.annotations["MD2TAB_Purpose"] = "position in MDX hierarchy order (PrevMember/Lag/PeriodsToDate/ParallelPeriod)"
    gen.calc_groups = getattr(gen, "calc_groups", [])
    gen.calc_tables = getattr(gen, "calc_tables", [])
    groups = {}
    applied = 0
    used_tables = {n.lower() for n in gen.tables}
    applied += apply_account_rollup(gen, spec)

    def note(r, obj, detail, status="pattern"):
        gen.report.add("mdx", obj, r["kind"], r["class"], status,
                       detail + (" Notes: " + " ".join(r["notes"]) if r["notes"] else ""),
                       original=r.get("original"), suggestion=r.get("dax"))

    def supersede(obj, feature=None):
        """Earlier generator items for an object the mapping layer now covers."""
        for i in gen.report.items:
            if (i["object"] == obj or i["object"].startswith(obj + " (")) and i["status"] in ("placeholder", "manual") and \
                    (feature is None or i["feature"] == feature):
                i["status"] = "superseded"

    def claim_table_name(name):
        if name.lower() in used_tables:
            return False
        used_tables.add(name.lower())
        return True

    # calculation items first (format string assignments refer to them)
    for r in results:
        if r["kind"] == "calculated member (non-measure)" and r["status"] == "pattern":
            dim, hier = r["dimension"]
            tname, cname = mdx_map.calc_group_names(dim, hier)
            key = (dim.lower(), hier.lower())
            g = groups.get(key)
            if g is None:
                if not claim_table_name(tname):
                    note(r, tname, "Not applied: a table with this name already exists.", "manual")
                    continue
                g = groups[key] = CalcGroup(tname, cname)
                gen.calc_groups.append(g)
            fmt = map_format(r.get("format_string"))
            g.items.append([r["name"], r["dax"], dax_str(fmt) if fmt else None])
            note(r, f"{tname}[{r['name']}]", "Calculation item generated from the calculated member.")
            supersede("[" + "].[".join([dim, hier, r["name"]]) + "]")
            applied += 1
    for r in results:
        kind, status = r["kind"], r["status"]
        if kind == "SCOPE steps":
            applied += apply_scope_plan(gen, r["plan"], note, claim_table_name, used_tables, groups)
            continue
        if kind == "KPI" and status == "manual":
            # say why the mapping layer gave up: the generator item only carries the generic "convert by hand"
            why = " ".join(r["notes"]) or r.get("reason") or ""
            for i in gen.report.items:
                if i["feature"] == "KPI" and i["status"] == "manual" and i["object"] == r["object"] and why \
                        and "Mapping layer:" not in i["detail"]:
                    i["detail"] += " Mapping layer: " + why
        if kind == "SCOPE" and status == "manual" and r.get("reason"):      # the row of the statement carries only a general text
            for i in gen.report.items:
                if str(i["object"]).startswith(f"statement {r['object'].removeprefix('SCOPE ')} (") and i["status"] == "manual" \
                        and "Mapping layer:" not in i["detail"]:
                    i["detail"] += " Mapping layer: " + r["reason"]
        if kind == "calculated member" and status == "manual" and r.get("reason"):
            # the generator item only names the MDX functions; the mapping layer knows why they cannot be mapped here
            hit = gen.measure_by_mdname.get(r["object"].removeprefix("[Measures].[").removesuffix("]"))
            for i in gen.report.items if hit else ():
                if i["object"] == f"[{hit[1].name}]" and i["feature"] == "calculated measure" \
                        and i["status"] == "placeholder" and "Mapping layer:" not in i["detail"]:
                    i["detail"] += " Mapping layer: " + r["reason"]
        for mname, reason in r.get("measures_refused", {}).items():   # the statement rows do not say why
            own = next((m for t in gen.tables.values() for m in t.measures if m.name == mname), None)
            kept = "the measure keeps its stored aggregation"
            if own is not None and "MD_MDX" in own.annotations:          # calculated: it has no stored aggregation
                kept = "the calculated measure is a BLANK() placeholder" \
                    if own.annotations.get("MD2TAB_Status") == "placeholder" else \
                    "the calculated measure keeps its formula without them"
            gen.report.add("mdx", f"[{mname}]", "SCOPE assignments", "C", "manual",
                           f"Not converted, {kept}: {reason}.")
        if r.get("no_effect"):        # FREEZE with no effect: say so in the report, the statement is covered
            where = ", ".join(f"#{i}" for i in r["freezes"])
            note(r | {"kind": "FREEZE", "dax": None}, ", ".join(f"[{n}]" for n in r["no_effect"]),
                 f"Statement {where}.", "dropped")
            if status == "dropped":
                for i in r.get("statements") or []:
                    supersede(f"statement #{i}")
        if r.get("stale_freeze"):   # the deterministic translation is in the model already: it must not stay
            hit = gen.measure_by_mdname.get(r["name"])
            if hit:
                refuse_stale(gen, hit[1], r)
        if status not in ("pattern", "converted"):
            continue
        if kind == "calculated member":
            hit = gen.measure_by_mdname.get(r["name"])
            if not hit:
                continue
            t, m = hit
            if r.get("scope_targeted") or m.annotations.get("MD2TAB_Status") == "review":
                status = "review"   # a SCOPE/assignment changes the values: the mapped DAX stays unproven
            if m.annotations.get("MD2TAB_Status") != "placeholder":
                # a deterministic translation exists; tuples with members need the attribute overwrite of the
                # related attributes, which only the mapping layer does - its DAX wins there
                if not has_member_tuple(r.get("original")) or m.expr == r["dax"]:
                    continue
                gen.report.add("mdx", f"[{m.name}]", "calculated member", r["class"], status,
                               "Deterministic translation replaced: a member in a tuple overwrites its related "
                               "attributes in MDX (e.g. a category member resets the product), which the mapping "
                               "layer reproduces.", original=r.get("original"), suggestion=r["dax"])
            m.expr = r["dax"]
            m.annotations["MD2TAB_Status"] = status
            if r["patterns"]:
                m.annotations["MD2TAB_Patterns"] = "; ".join(r["patterns"])
            supersede(f"[{m.name}]")
            note(r, f"[{m.name}]", "Placeholder replaced by mapped DAX (verify with validate_patterns.py).", status)
            applied += 1
        elif kind == "assignment" and r["target"] == "format string expression":
            mm = re.match(r"FORMAT_STRING\((.+)\)$", r["object"])
            path = [mdx.unbracket(p) for p in re.findall(r"\[(?:[^\]]|\]\])*\]", mm.group(1))] if mm else []
            g = groups.get((path[0].lower(), path[1].lower())) if len(path) >= 3 else None
            item = next((i for i in g.items if i[0] == path[-1]), None) if g else None
            if item:
                item[2] = r["dax"].replace("SELECTEDMEASUREFORMATSTRING()", item[2] or
                                           "SELECTEDMEASUREFORMATSTRING()")
                note(r, f"{g.name}[{item[0]}]", "Format string expression of the calculation item.")
                applied += 1
            else:
                note(r, r["object"], "Not applied: the target is not a generated calculation item.", "manual")
        elif kind == "SCOPE" and r.get("measures") and r["target"].startswith("format string expression"):
            for t in gen.tables.values():
                for m in t.measures:
                    if m.name in r["measures"]:
                        m.format_expr = r["dax"]
                        note(r, f"[{m.name}]", "Dynamic format string from SCOPE FORMAT_STRING.")
                        applied += 1
        elif kind.startswith("named set"):
            name = r["object"][1:-1]
            if r["target"] == "calculated column (flag)":
                t = gen.tables.get(r.get("table"))
                if t is None:
                    note(r, r["object"], "Not applied: dimension table not found.", "manual")
                    continue
                c = t.add_column(Column(name, "boolean", dax=r["dax"], folder="Sets"))
                c.annotations["MD_NamedSet"] = " ".join(r["original"].split())
                note(r, f"{t.name}[{c.name}]", "Named set -> boolean calculated column.")
                supersede(name, "named set")
                applied += 1
            elif r["target"] == "flag measure":
                table = re.search(r"ISINSCOPE\('((?:[^']|'')+)'", r["dax"]).group(1).replace("''", "'")
                t = gen.tables.get(table)
                if t is None:
                    note(r, r["object"], "Not applied: dimension table not found.", "manual")
                    continue
                mname = gen.model_measure_names.get(name)
                meas = Measure(mname, r["dax"], "0", "Sets")
                meas.annotations["MD_NamedSet"] = " ".join(r["original"].split())
                meas.annotations["MD2TAB_Status"] = "pattern"
                t.names.reserve(mname)
                t.measures.append(meas)
                note(r, f"[{mname}]", "Dynamic named set -> flag measure (visual-level filter = 1).")
                supersede(name, "named set")
                applied += 1
            elif r["target"] == "calculated table":
                if not claim_table_name(name):
                    note(r, name, "Not applied: a table with this name already exists.", "manual")
                    continue
                ct = CalcTable(name, r["dax"])
                ct.annotations["MD_NamedSet"] = " ".join(r["original"].split())
                gen.calc_tables.append(ct)
                note(r, name, "Named set -> calculated table.")
                supersede(name, "named set")
                applied += 1
        elif kind in ("SCOPE", "FREEZE") and r.get("patterns") and r["target"].startswith("measure steps"):
            for i in r.get("statements") or []:
                supersede(f"statement #{i}")
        elif kind == "KPI" and status == "pattern":
            n = apply_kpi(gen, r, note)
            if n:
                supersede(r["object"], "KPI")
            applied += n
    mark_assigned(gen, [d for r in results for d in (r.get("doubts") or {}).items()])
    block_dependents(gen)
    expand_calculated_in_utility_items(gen)
    return results, applied


def refuse_stale(gen, m, r):
    """A calculated measure a FREEZE holds back (mdx_scope.stale_readers) or an assignment that does not convert writes
    (mdx_map.unconverted_writes) becomes a BLANK() placeholder: MD shows the frozen or the assigned value, the formula
    another one. MD2TAB_HandOff says why, so that it is
    not translated from the formula again; block_dependents passes it on to the readers."""
    for i in gen.report.items:
        if i["object"] == f"[{m.name}]" and i["feature"] == "calculated measure":
            i["status"] = "superseded"
    m.expr = "BLANK()"
    m.annotations["MD2TAB_Status"] = "placeholder"
    m.annotations["MD2TAB_HandOff"] = " ".join(r["reason"].split())
    m.annotations.pop("MD2TAB_Patterns", None)
    gen.report.add("mdx", f"[{m.name}]", "calculated measure", "C", "placeholder",
                   f"Not converted: {r['reason']}.", original=r.get("original"))


def unapplied_writes(gen):
    """[(statement label, model names of the measures it writes)] of every assignment of the script."""
    spec = mdx_map.spec_from_generator(gen)
    stmts = mdx.parse_script(gen.cube.get("mdx_script") or "")
    return [(mdx.statement_label(w.statement), [m["name"] for k, m in spec["measures"].items() if w.writes(k)])
            for w in mdx_map.cell_writes(stmts, spec["measures"], gen.cube.get("name")) if w.statement["kind"] != "freeze"]


def mark_assigned(gen, doubts):
    """`review` for the measures whose cells a statement writes without the DAX showing it, also by no name (SCOPE of members
    only, a tuple without a measure, a named set). `doubts`: [(statement label, model names)]. The generator marked those the
    script names; a placeholder stays one."""
    found = OrderedDict()
    gen.assigned_measures = set()        # read by gen_tmdl.propagate_review()
    for label, names in doubts:
        for n in names:
            found.setdefault(n, []).append(label)
    for m in [m for t in gen.tables.values() for m in t.measures if m.name in found]:
        if m.annotations.get("MD2TAB_Status") not in (None, "converted", "pattern"):       # None: a stored measure the script leaves alone
            continue
        m.annotations["MD2TAB_Status"] = "review"
        gen.assigned_measures.add(m.name)
        stored = bool(m.annotations.get("MD_MeasureGroup"))
        gen.report.add("measure", f"[{m.name}]", ("stored" if stored else "calculated") + " measure changed by the script", "B", "review",
                       f"A SCOPE/assignment changes the values of this {'stored' if stored else 'calculated'} measure and is not converted: "
                       + ", ".join(found[m.name][:3]) + (f" and {len(found[m.name]) - 3} more" if len(found[m.name]) > 3 else "")
                       + ". MD shows the assigned value in those cells, the model another one.")


def has_member_tuple(text):
    """The expression has a tuple with a dimension member (or Root()), i.e. an attribute overwrite."""
    try:
        node = mdx_map.parse(text or "")
    except mdx_map.Unsupported:
        return False

    def walk(n):
        if n.t == "tuple" and any(it.t == "path" and it.a[0][-1][0] == "key" or
                                  it.t == "call" and it.a[0] == "ROOT" for it in n.a[0]):
            return True
        if n.t == "call" and n.a[0] == "ROOT":
            return True
        for x in n.a:
            if isinstance(x, mdx_map.Node) and walk(x):
                return True
            if isinstance(x, list) and any(isinstance(y, mdx_map.Node) and walk(y) for y in x):
                return True
        return False
    return walk(node)


MAX_ITEM_CHARS = 2_000_000  # beyond this the expanded item is not practical in a model


def expand_calculated_in_utility_items(gen):
    """In MD the SCOPEs of a utility dimension assign stored measures only; a calculated measure keeps its formula and
    runs it on the transformed stored measures. A DAX calculation item transforms only the measure it is applied to,
    so each non-default item gets one branch per converted calculated measure: its formula (calculated measures it
    references expanded too) with every stored measure replaced by this item's expression for that measure (DAX
    ignores an item applied to itself, so CALCULATE(<measure>, <this item>) would not work inside the item)."""
    ms = {m.name: m for t in gen.tables.values() for m in t.measures}
    missing = {n for n, m in ms.items() if m.annotations.get("MD2TAB_Status") in ("placeholder", "blocked")}
    stored = {n for n, m in ms.items() if m.annotations.get("MD_MeasureGroup")}
    calc = [n for n, m in ms.items() if n not in stored and not m.annotations.get("MD2TAB_Purpose")
            and m.annotations.get("MD2TAB_Status") not in ("placeholder", "blocked") and m.expr]
    rx = re.compile(r"(?<!')\[((?:[^\]]|\]\])+)\]")

    def specialize(item_expr, measure):
        """The item's expression for one stored measure: ISSELECTEDMEASURE(...) decided, SELECTEDMEASURE() -> it."""
        def isel(mm):
            names = [x.replace("]]", "]") for x in rx.findall(mm.group(1))]
            return "TRUE()" if measure in names else "FALSE()"
        # measure names may hold parentheses: [Amount (USD)]
        out = re.sub(r"ISSELECTEDMEASURE\(((?:\[(?:[^\]]|\]\])+\]|[^()\[\]])*)\)", isel, item_expr)
        return out.replace("SELECTEDMEASURE()", mdx_map.mref(measure))

    def expand(name, item_expr, fixed, depth=0):
        if depth > 20:
            raise RecursionError(name)
        if name in fixed:                     # names the utility member itself in everything it reads
            return ms[name].expr

        def sub(mm):
            n = mm.group(1).replace("]]", "]")
            # CALCULATE keeps the context transition of a measure reference (inside SUMX / FILTER)
            if n in stored:
                return "CALCULATE(" + specialize(item_expr, n) + ")"
            if n in missing:
                raise LookupError(n)
            if n in ms and n != name:
                return "CALCULATE(" + expand(n, item_expr, fixed, depth + 1) + ")"
            return mm.group(0)
        return rx.sub(sub, ms[name].expr)

    for g in getattr(gen, "calc_groups", []):
        if not g.annotations.get("MD2TAB_Purpose", "").startswith("utility dimension") or not calc:
            continue
        for item in g.items:
            if item[0] not in getattr(g, "expand", {}) or item[1].strip() == "SELECTEDMEASURE()":
                continue  # the default member: measures as they are
            try:
                test, at_grain = g.expand.get(item[0]) or (None, None)
                branches = []
                for n in calc:
                    try:
                        body = expand(n, item[1], getattr(g, "fixed", set()))
                    except LookupError:
                        continue  # reads a measure that is not converted: blocked already, no branch
                    if test and at_grain:  # the cell at the item's grain is assigned per cell, like in MD
                        body = f"IF({test},\n    {at_grain},\n    {body})"
                    branches.append(f"ISSELECTEDMEASURE({mdx_map.mref(n)}),\n        " +
                                    body.replace("\n", "\n        "))
            except RecursionError:
                gen.report.add("calculation item", f"{g.name}[{item[0]}]", "calculated measures", "C", "manual",
                               "Calculated measures reference each other too deeply to expand; not converted for "
                               "this item.")
                continue
            new = "SWITCH(TRUE(),\n    " + ",\n    ".join(branches) + ",\n    " + item[1].replace("\n", "\n    ") + ")"
            if len(new) > MAX_ITEM_CHARS:
                gen.report.add("calculation item", f"{g.name}[{item[0]}]", "calculated measures", "C", "manual",
                               f"Expanding the calculated measures makes this item {len(new) // 1000} kB of DAX "
                               f"(limit {MAX_ITEM_CHARS // 1000} kB); calculated measures are not converted for this "
                               "item. Rewrite the item by hand.")
                continue
            item[1] = new


def block_dependents(gen):
    """A converted measure that references a measure left as a placeholder (not converted) gives wrong numbers:
    mark it `blocked`, report it with the reason, and repeat until nothing changes (the whole dependency chain)."""
    def refs(expr, names):
        return mdx.dax_measure_refs(expr) & names
    measures = [(t, m) for t in gen.tables.values() for m in t.measures]
    bad = {m.name for t, m in measures if m.annotations.get("MD2TAB_Status") in ("placeholder", "blocked")}
    changed = True
    while changed:
        changed = False
        for t, m in measures:
            if m.name in bad:
                continue
            hit = refs(m.expr, bad)
            if hit:
                bad.add(m.name)
                changed = True
                m.annotations["MD2TAB_Status"] = "blocked"
                m.annotations["MD2TAB_BlockedBy"] = ", ".join(sorted(hit))
                gen.report.add("measure", f"[{m.name}]", "dependency", "C", "blocked",
                               "Converted, but it references " + ", ".join(f"[{h}]" for h in sorted(hit)) +
                               " which is not converted (placeholder) - its numbers are wrong until that is done.")
    # named sets built as a calculated table or a flag column (a flag measure is a measure above)
    sets = [(ct.name, ct, ct.expr) for ct in getattr(gen, "calc_tables", []) if "MD_NamedSet" in ct.annotations]
    sets += [(f"{t.name}[{c.name}]", c, c.dax) for t in gen.tables.values() for c in t.columns.values()
             if "MD_NamedSet" in c.annotations]
    for obj, item, expr in sets:
        hit = refs(expr, bad)
        if not hit:
            continue
        item.annotations["MD2TAB_Status"] = "blocked"
        item.annotations["MD2TAB_BlockedBy"] = ", ".join(sorted(hit))
        for i in gen.report.items:
            if i["object"] == obj and i["feature"].startswith("named set") and i["status"] == "pattern":
                i["status"] = "superseded"
        gen.report.add("named set", obj, "dependency", "C", "blocked",
                       "Converted, but it references " + ", ".join(f"[{h}]" for h in sorted(hit)) +
                       " which is not converted (placeholder) - its members are wrong until that is done.")
    for g in getattr(gen, "calc_groups", []):
        for item in g.items:
            hit = refs(item[1], bad)
            if hit:
                gen.report.add("calculation item", f"{g.name}[{item[0]}]", "dependency", "C", "blocked",
                               "References " + ", ".join(f"[{h}]" for h in sorted(hit)) + " which is not converted.")


def apply_scope_plan(gen, plan, note, claim_table_name, used_tables, groups):
    """SCOPE value assignments (mdx_scope.plan): measure steps and utility-dimension calculation groups."""
    done = 0
    for mname, chain in plan["steps"].items():
        hit = next(((t, m) for t in gen.tables.values() for m in t.measures if m.name == mname), None)
        if hit is None:
            continue
        home, m = hit
        if m.annotations.get("MD2TAB_Status") == "placeholder":
            gen.report.add("mdx", f"[{mname}]", "SCOPE assignments", "C", "manual",
                           "Not applied: the calculated measure itself is not converted, so its assignments cannot "
                           "be layered on it.")
            continue
        names = [chain["base"]] + [s["name"] for s in chain["steps"][:-1]]
        if any(n.lower() in (x.name.lower() for x in home.measures) or n.lower() in (c.lower() for c in home.columns)
               for n in names):
            gen.report.add("mdx", f"[{mname}]", "SCOPE assignments", "C", "manual",
                           "Not applied: a measure or column named like a step measure already exists ("
                           + ", ".join(names) + ").")
            m.annotations["MD2TAB_Status"] = "review"
            continue
        base = Measure(chain["base"], m.expr, m.format, m.folder, hidden=True)
        base.annotations["MD2TAB_Status"] = "converted"
        base.annotations["MD2TAB_Purpose"] = "stored aggregation before the MDX script assignments"
        home.names.reserve(base.name)
        home.measures.append(base)
        for s in chain["steps"][:-1]:
            sm = Measure(s["name"], s["dax"], m.format, m.folder, hidden=True)
            sm.annotations["MD2TAB_Status"] = "pattern"
            sm.annotations["MD2TAB_Purpose"] = f"MDX script assignment, statement #{s['index']}"
            home.names.reserve(sm.name)
            home.measures.append(sm)
        last = chain["steps"][-1]
        m.expr = last["dax"]
        # the assignments are reproduced as measure steps, but never proven equal: a measure that the script
        # overwrites stays `review` (set by the generator), it does not become a plain `pattern`
        limits = chain.get("limits") or []
        final = "review" if limits or m.annotations.get("MD2TAB_Status") == "review" else "pattern"
        m.annotations["MD2TAB_Status"] = final
        m.annotations["MD2TAB_Patterns"] = "; ".join(dict.fromkeys(p for s in chain["steps"] for p in s["patterns"]))
        gen.report.add("mdx", f"[{mname}]", "SCOPE assignments", "B", final,
                       f"{len(chain['steps'])} script assignment(s) applied as measure steps "
                       f"(statements {', '.join('#' + str(s['index']) for s in chain['steps'])}); stored aggregation "
                       f"kept as hidden [{chain['base']}]. Verify with validate_scope.py."
                       + (" Not reproduced: refused assignments on the cells of " + "; ".join(limits) + "."
                          if limits else ""))
        done += 1
    for dname, reason in plan.get("groups_refused", {}).items():
        gen.report.add("mdx", dname, "utility dimension", "C", "manual",
                       f"No calculation group, [{dname}] stays a plain dimension: {reason}.")
    for g in plan["groups"]:
        t = gen.tables.get(g["table"])
        if t is not None:
            del gen.tables[g["table"]]
            gen.relationships = [r for r in gen.relationships if g["table"] not in (r.from_table, r.to_table)]
            gen.dim_tables = {k: v for k, v in gen.dim_tables.items() if v.name != g["table"]}
            used_tables.discard(g["table"].lower())
        if not claim_table_name(g["table"]):
            gen.report.add("mdx", g["table"], "utility dimension", "C", "manual",
                           "Not applied: a table with this name already exists.")
            continue
        cg = CalcGroup(g["table"], g["column"])
        cg.fixed = set(g.get("fixed") or ())
        cg.expand = {it["name"]: (it.get("grain_test"), it.get("grain_expr")) for it in g["items"] if it.get("expand")}
        for it in g["items"]:
            cg.items.append([it["name"], it["dax"], dax_str(it["format"]) if it.get("format") else None])
        cg.annotations["MD2TAB_Purpose"] = f"utility dimension [{g['dimension']}] filled by MDX script assignments"
        gen.calc_groups.append(cg)
        groups[(g["dimension"].lower(), g["column"].lower())] = cg
        gen.report.add("mdx", g["table"], "utility dimension", "B", "pattern", " ".join(g["notes"]) + (
            # read by gap_check.py: no measure step came from these statements
            f" Calculation items only (statements {', '.join('#' + str(n) for n in g['statements'])})."
            if g["statements"] else ""))
        done += 1
    return done


# Learn (BI Wizard - Add Account Intelligence): default aggregation per server account type. Account type
# member names that match no server type (and no alias) aggregate with the AggregationFunction default, Sum.
SERVER_ACCOUNT_TYPES = {"asset": "LastNonEmpty", "liability": "LastNonEmpty", "balance": "LastNonEmpty",
                        "statistical": "None", "flow": "Sum", "expense": "Sum", "income": "Sum"}


def apply_account_rollup(gen, spec):
    """ByAccount measures over a parent-child account dimension with unary operators.

    MD rolls a member up from its children combined by their unary operators (+ add, - subtract, ~ ignore).
    For every naturalized level L the account gets a sign column = product of the operators on its path below
    level L (1 when the account sits at or above L). The measure finds the level of the current member (deepest
    common ancestor of the accounts in the filter context, 0 = All) and sums the accounts with that sign. The original
    measure stays as hidden '<name> Base' and is evaluated per account, so the time aggregation of the account
    type (LastNonEmpty for Asset/Liability/Balance) is applied per account like in MD."""
    from gen_tmdl import dax_col, dax_table
    done = 0
    for dim in gen.ir["dimensions"].values():
        if dim["id"] not in gen.dim_tables:
            continue
        if dim.get("type") != "Accounts":
            pc = next((a for a in dim["attributes"] if a["usage"] == "Parent" and
                       (a.get("unary_operator_column") or a.get("custom_rollup_column"))), None)
            if pc:
                gen.report.add("dimension", f"{dim['name']}.{pc['name']}", "unary operators / custom rollup", "C",
                               "manual", "Parent-child rollup with unary operators, weights or custom rollup "
                               "formulas on a non-account dimension is not reproduced: measures sum the subtree. "
                               f"Operators are kept in hidden column '{pc['name']} Unary Operator' "
                               "(check_sql.py lists the values).",
                               suggestion="Signed/weighted rollup like the account pattern (product of operators "
                                          "along the path) - weights need multiplication, not just signs.")
            continue
        t = gen.dim_tables[dim["id"]]
        p = next((a for a in dim["attributes"] if a["usage"] == "Parent"), None)
        key = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
        unary = next((c.name for c in t.columns.values() if p and c.annotations.get("MD_ParentChild") == p["name"]
                      and c.name.startswith(f"{p['name']} Unary Operator")), None)
        if not p or not key:
            continue
        if unary is None:
            if p.get("unary_operator_column"):
                gen.report.add("measure", dim["name"], "ByAccount + unary operators", "C", "manual",
                               "Unary operator column is not on the dimension's main table (snowflake) or not "
                               "bound to a column; signed rollup not generated.")
            continue
        hier = next((h for h in t.hierarchies if h.name == p["name"]), None)
        path = f"{p['name']} Path"
        keycol = gen.dim_attr_keycols[dim["id"]].get(key["id"])
        if hier is None or path not in t.columns or keycol is None:
            gen.report.add("measure", dim["name"], "ByAccount + unary operators", "C", "manual",
                           "Parent-child naturalization (path / hierarchy / key column) missing; signed rollup "
                           "not generated.")
            continue
        related = {cd["id"] for cd in gen.cube_dims.values() if cd["dimension_id"] == dim["id"]}
        type_attr = next((a for a in dim["attributes"] if a["type"] == "AccountType"), None)
        type_col = gen.dim_attr_cols[dim["id"]].get(type_attr["id"]) if type_attr else None
        n = len(hier.levels)
        K, P, U = dax_col(t.name, keycol), dax_col(t.name, path), dax_col(t.name, unary)
        ktype = "INTEGER" if t.columns[keycol].datatype in ("int64", "double", "decimal") else "TEXT"
        signs = []
        for lvl in range(n + 1):
            c = t.add_column(Column(f"{p['name']} Sign {lvl:02d}", "int64", hidden=True))
            c.dax = (f"VAR d = PATHLENGTH({P})\n"
                     f"RETURN IF(d <= {lvl}, 1,\n"
                     f"    PRODUCTX(GENERATESERIES({lvl + 1}, d),\n"
                     f"        VAR op = TRIM(LOOKUPVALUE({U}, {K}, PATHITEM({P}, [Value], {ktype})))\n"
                     f"        RETURN SWITCH(op, \"+\", 1, \"\", 1, \"-\", -1, \"~\", 0,\n"
                     f"            ERROR(\"md2tab: unary operator other than + - ~ (not converted, see the "
                     f"conversion report)\"))))")
            c.annotations["MD2TAB_Status"] = "pattern"
            signs.append(c.name)
        # the member whose value is computed = the deepest common ancestor of all accounts in the filter
        # context (works for grouped rows, slicers and tuple filters alike); 0 = All
        node_level = (f"MAXX(\n        FILTER(GENERATESERIES(1, {n}),\n"
                      f"            VAR L = [Value]\n"
                      f"            RETURN ISEMPTY(FILTER(VALUES({P}), PATHLENGTH({P}) < L))\n"
                      f"                && COUNTROWS(DISTINCT(SELECTCOLUMNS(VALUES({P}), \"@a\", "
                      f"PATHITEM({P}, L, {ktype})))) = 1),\n        [Value])")
        sign_switch = ", ".join(f"{i}, LOOKUPVALUE({dax_col(t.name, s)}, {K}, {K})" for i, s in enumerate(signs))
        lne_types = []
        if type_col:
            lne_types = [k.title() for k, v in SERVER_ACCOUNT_TYPES.items() if v == "LastNonEmpty"]
        date = (spec.get("date") or {})
        for g in gen.cube["measure_groups"]:
            if not any(md["cube_dimension"] in related and md["type"] in ("Regular", "Reference")
                       for md in g["dimensions"]):
                continue  # ByAccount needs this account dimension in the measure group
            for mdm in g["measures"]:
                if mdm["aggregate_function"] != "ByAccount" or mdm["name"] not in gen.measure_by_mdname:
                    continue
                home, m = gen.measure_by_mdname[mdm["name"]]
                if m.annotations.get("MD2TAB_Patterns", "").startswith("ByAccount"):
                    gen.report.add("measure", f"[{m.name}]", "ByAccount + unary operators", "C", "manual",
                                   f"Measure group relates to more than one account dimension; signed rollup kept "
                                   f"for the first, not combined with {dim['name']}.")
                    continue
                base_name = gen.model_measure_names.get(f"{m.name} Base")
                base = Measure(base_name, m.expr, m.format, m.folder, hidden=True)
                base.annotations["MD2TAB_Status"] = "converted"
                home.names.reserve(base_name)
                home.measures.append(base)
                per_account = mdx_map.mref(base_name)
                lne_used = bool(lne_types and date.get("column"))
                if lne_used:
                    dcol = dax_col(date["table"], date["column"])
                    types = ", ".join(f'"{x}"' for x in lne_types)
                    per_account = (f"IF(LOOKUPVALUE({dax_col(t.name, type_col)}, {K}, {K}) IN {{{types}}},\n"
                                   f"            CALCULATE({mdx_map.mref(base_name)}, LASTNONBLANK({dcol}, "
                                   f"{mdx_map.mref(base_name)})),\n            {mdx_map.mref(base_name)})")
                rollup = (f"VAR lvl = COALESCE({node_level}, 0)\n"
                          f"RETURN SUMX(VALUES({K}),\n"
                          f"    VAR s = SWITCH(lvl, {sign_switch})\n"
                          f"    RETURN IF(s <> 0, s * {per_account}))")
                # the account default member: inside SUMX the account table is always filtered, so the
                # base measure's own default-member guard never fires; apply it around the rollup instead
                defaults = [d for d in gen.default_member_filters() if d[0] == dim["id"]]
                if defaults:
                    _, _, ref, flt = defaults[0]
                    body = "\n    ".join(rollup.splitlines())
                    rollup = (f"IF(ISFILTERED({ref}),\n    {body},\n"
                              f"    CALCULATE(\n    {body},\n    {flt}))")
                customs = [c for c in gen.opt.get("custom_rollups") or [] if c.get("table") == t.name]
                rname = None
                branches = []
                for c in customs:
                    if not c.get("dax"):
                        gen.report.add("measure", f"[{m.name}]", "custom rollup formula", "C", "manual",
                                       f"Formula of member {c['key']} not translated: {c.get('reason')}",
                                       original=c["formula"])
                        continue
                    if mdx_map.mref(m.name) in c["dax"]:
                        gen.report.add("measure", f"[{m.name}]", "custom rollup formula", "C", "manual",
                                       f"Formula of member {c['key']} names the measure itself (circular in DAX).",
                                       original=c["formula"])
                        continue
                    if rname is None:
                        rname = gen.model_measure_names.get(f"{m.name} Rollup")
                    for pt, pcn, pdax in c.get("positions") or []:
                        pt_t = gen.tables.get(pt)
                        if pt_t is not None and pcn not in pt_t.columns:
                            pc_ = pt_t.add_column(Column(pcn, "int64", dax=pdax, hidden=True))
                            pc_.annotations["MD2TAB_Status"] = "pattern"
                    key = c["key"] if ktype == "INTEGER" else '"' + str(c["key"]).replace('"', '""') + '"'
                    f_dax = c["dax"].replace(mdx_map.CURRENT_MEASURE, mdx_map.mref(rname))
                    branches.append(f"{key}, {f_dax}")
                    gen.report.add("measure", f"[{m.name}]", "custom rollup formula", "B", "pattern",
                                   f"Member {c['key']} uses its custom rollup formula (read from the data by "
                                   "check_sql.py). Its ancestors aggregate the regular rollup of its children "
                                   "(equal to MD only when the member's unary operator is ~); a formula that refers "
                                   "to another custom member gets that member's regular rollup; a default member "
                                   "with a formula is not covered.",
                                   original=c["formula"], suggestion=f_dax)
                if branches:
                    rm = Measure(rname, rollup, m.format, m.folder, hidden=True)
                    rm.annotations["MD2TAB_Status"] = "pattern"
                    home.names.reserve(rname)
                    home.measures.append(rm)
                    body = ",\n        ".join(branches)
                    rollup = (f"VAR lvl = COALESCE({node_level}, 0)\n"
                              f"VAR node = IF(lvl > 0, MAXX(VALUES({P}), PATHITEM({P}, lvl, {ktype})))\n"
                              f"RETURN IF(ISBLANK(node), {mdx_map.mref(rname)},\n"
                              f"    SWITCH(node,\n        {body},\n        {mdx_map.mref(rname)}))")
                m.expr = rollup
                # like the SCOPE steps: a stored measure the script changes stays `review`
                m.annotations["MD2TAB_Status"] = "review" if m.annotations.get("MD2TAB_Status") == "review" else "pattern"
                m.annotations["MD2TAB_Patterns"] = "ByAccount + unary operators -> signed SUMX over accounts"
                for i in gen.report.items:
                    if i["object"] == f"[{m.name}]" and i["feature"].startswith("aggregate"):
                        i["status"] = "superseded"
                gen.report.add("measure", f"[{m.name}]", "ByAccount + unary operators", "B", "pattern",
                               f"Signed rollup over {dax_table(t.name)} with {n + 1} sign columns; account "
                               f"types {', '.join(lne_types) if lne_used else '-'} use LastNonEmpty, others Sum "
                               "(Learn default "
                               "mapping; database account aliases are not read). The member = deepest common "
                               "ancestor of the accounts in the filter context. Not reproduced: custom rollup formulas "
                               f"({p['name']} Custom Rollup), operators other than + - ~, Statistical type "
                               "(None), hidden non-leaf data members; with several accounts selected that have no common "
                               "ancestor the signs are taken relative to the All member (MD aggregates each "
                               "selected member). Unknown unary operators stop the refresh with an error.",
                               original=f"AggregateFunction=ByAccount; UnaryOperatorColumn on {p['name']}",
                               suggestion=m.expr)
                done += 1
    return done


def table_of_first_measure(tables, dax):
    """Table of the first measure the expression names; columns ('Store'[Store] in a level test before it) do not count."""
    for name in re.findall(r"(?<!['\w])\[((?:[^\]]|\]\])+)\]", dax):
        home = next((t for t in tables if any(m.name == name.replace("]]", "]") for m in t.measures)), None)
        if home is not None:
            return home
    return None


def apply_kpi(gen, r, note):
    parts = r["parts"]
    home = None
    vm = None
    for t in gen.tables.values():
        for m in t.measures:
            if m.name == parts["value_measure"]:
                home, vm = t, m
    if vm is not None and vm.kpi:
        note(r, f"[{vm.name}]", "Not applied: the measure already carries another KPI (Tabular allows one per "
                                "measure); create a copy of the measure for this KPI.", "manual")
        return 0
    if vm is None:
        # new value measure: put it on the table of the first measure it references
        home = table_of_first_measure(gen.tables.values(), parts.get("value_expr") or "")
        if home is None or "value_expr" not in parts:
            note(r, r["object"], "Not applied: no home table for the KPI value measure.", "manual")
            return 0
        vname = gen.model_measure_names.get(parts["value_measure"])
        if vname != parts["value_measure"]:
            note(r, r["object"], f"Not applied: measure name '{parts['value_measure']}' is taken.", "manual")
            return 0
        vm = Measure(vname, parts["value_expr"])
        vm.annotations["MD2TAB_Status"] = "pattern"
        home.names.reserve(vm.name)
        home.measures.append(vm)
    target = None
    status, trend = parts.get("status"), parts.get("trend")
    if r.get("goal_measure"):
        gname = gen.model_measure_names.get(r["goal_measure"])
        if gname != r["goal_measure"]:  # renamed: point every reference to the real name
            old, new = mdx_map.mref(r["goal_measure"]), mdx_map.mref(gname)
            status = status.replace(old, new) if status else status
            trend = trend.replace(old, new) if trend else trend
        gm = Measure(gname, parts["goal"], hidden=True)
        gm.annotations["MD2TAB_Status"] = "pattern"
        home.names.reserve(gm.name)
        home.measures.append(gm)
        target = mdx_map.mref(gname)
    vm.kpi = {"target": target, "status": status, "trend": trend,
              "status_graphic": r.get("status_graphic"), "trend_graphic": r.get("trend_graphic")}
    note(r, f"[{vm.name}] KPI {r['object']}", "KPI attached to the value measure.")
    lost = next((n for n in r["notes"] if n.startswith("trend: not translated")), None)
    if lost:        # the item above reads as done; a user of the cube sees a KPI without its arrow
        gen.report.add("mdx", f"[{vm.name}] KPI {r['object']}", "KPI trend", "B", "manual", "The KPI has no trend: " + lost,
                       original=next((x[7:] for x in (r.get("original") or "").splitlines() if x.startswith("TREND: ")), None),
                       suggestion="trendExpression of the KPI, a DAX expression with the result -1 to 1.")
    return 1
