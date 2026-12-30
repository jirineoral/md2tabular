"""Facts about an MD drillthrough action for the conversion report: which measures it covers, what the rows and columns
are in the Tabular model, and a DAX detail rows expression to start from.

MD returns the rows of the measure group behind one cell; in Tabular that is a `detailRowsDefinition` of a measure or the
`defaultDetailRowsDefinition` of a table. A column the converter cannot reach from a fact row is listed with the
reason. The expression is written to the model (`write`) only where the pattern was compared with DRILLTHROUGH on an
engine (docs/measurements/detail-rows-write-2026-12-28.txt); everywhere else it stays a proposal in the report."""
import re

from gen_tmdl import dax_col, dax_table, q

MANY_TO_MANY = "many-to-many dimension: one fact row has several members"
# aggregations of the measure group whose drillthrough rows were compared; semi-additive and distinct count were not
COMPARED_AGGREGATES = {"sum", "count", "none", "byaccount"}
# MD2TAB_DrillthroughVerified of an expression the converter wrote; gap_check.py accepts it only for the unchanged
# expression of the report
BY_CONVERTER = "converter"


def group_of(gen, action, bound):
    """(measure group, why it is not known). MeasureGroupMeasures("X") names it; without that the measures among the
    columns do, when they all come from one group."""
    groups = gen.cube["measure_groups"]
    target = action.get("target") or ""
    m = re.fullmatch(r"\s*MeasureGroupMeasures\s*\(\s*([\"'])(.*?)\1\s*\)\s*", target, re.I | re.S)
    if m:
        g = next((g for g in groups if g["name"].lower() == m.group(2).replace(m.group(1) * 2, m.group(1)).lower()), None)
        return g, None if g else f"measure group '{m.group(2)}' of the target is not in the cube"
    of = {g["id"]: g for g in groups for x in g["measures"] if x["id"] in bound}
    if len(of) == 1:
        return next(iter(of.values())), None
    return None, f"the target `{target or 'none'}` does not name one measure group"


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


class Facts:
    def __init__(self, gen, g, ft):
        self.gen, self.g, self.ft = gen, g, ft
        self.usage = {md["cube_dimension"]: md for md in g["dimensions"]}

    def relationship(self, cd, dt):
        """The relationship that brings the rows of this role to the measure group, found by its columns: two roles on one
        fact column share a relationship, and a role whose key the converter could not resolve has none, whatever other
        role reaches the same table."""
        gen, md = self.gen, self.usage[cd["id"]]
        gran = gen.granularity(md)
        mine = [r for r in gen.mg_rels.get(self.g["id"], []) if r.to_table == dt.name]
        if gran is None:
            return None
        to_col = gen.dim_attr_keycols[cd["dimension_id"]].get(gran["attribute"])
        if md["type"] == "Reference":
            via = gen.cube_dims.get(md.get("intermediate_cube_dimension"))
            t = gen.dim_tables.get(via["dimension_id"]) if via else None
            pair = t and (t.name, gen.dim_attr_keycols[via["dimension_id"]].get(md.get("intermediate_granularity_attribute")))
        else:
            b = (gran["key_columns"][0].get("binding") or {}) if len(gran["key_columns"]) == 1 else {}
            pair = b.get("kind") == "column" and (self.ft.name, gen.fact_column(self.ft, b["table"], b["column"]))
        found = next((r for r in mine if pair and (r.from_table, r.from_col, r.to_col) == (*pair, to_col)), None)
        return found or next((r for r in mine if r.many_to_many and r.origin == cd["name"]), None)

    def reach(self, cd_id, column):
        """(DAX of the column on a fact row, [(table, column)] it reads, every step active) or (None, reason, None)."""
        gen = self.gen
        cd, md = gen.cube_dims.get(cd_id), self.usage.get(cd_id)
        dt = gen.dim_tables.get(cd["dimension_id"]) if cd else None
        if md is None or dt is None:
            return None, "the dimension is not related to the measure group", None
        if md["type"] == "ManyToMany":
            return None, MANY_TO_MANY, None
        r = self.relationship(cd, dt)
        if r is None:
            return None, "the model has no relationship for this dimension", None
        if r.many_to_many:
            return None, "the measure group joins the dimension above its key: a fact row has no single row there", None
        if r.from_table == self.ft.name:
            inner, reads, active = dax_col(r.from_table, r.from_col), [(r.from_table, r.from_col)], r.active
        else:
            via = md.get("intermediate_cube_dimension")
            t = gen.dim_tables.get(gen.cube_dims[via]["dimension_id"]) if via in gen.cube_dims else None
            if t is None or t.name != r.from_table or via == cd_id:
                return None, f"reached through '{r.from_table}', which is not on the path of a fact row", None
            inner, reads, active = self.reach(via, r.from_col)
            if inner is None:
                return None, reads, None
            active = active and r.active
        target = dax_col(dt.name, column)
        if active:
            return f"RELATED({target})", [(dt.name, column)], True
        return (f"LOOKUPVALUE({target}, {dax_col(dt.name, r.to_col)}, {inner})",
                [(dt.name, column), (dt.name, r.to_col), *reads], False)

    def attribute(self, c):
        """(name, MDX name for RETURN, DAX, reads or reason)"""
        gen, cd = self.gen, self.gen.cube_dims.get(c["cube_dimension"])
        dim = gen.ir["dimensions"].get(cd["dimension_id"]) if cd else None
        att = next((a for a in dim["attributes"] if a["id"] == c["attribute"]), None) if dim else None
        if att is None:
            return c["attribute"] or "?", None, None, "the attribute is not in the project"
        md = self.usage.get(cd["id"])
        source = f"[${cd['name'].replace(']', ']]')}].[{att['name'].replace(']', ']]')}]"
        if md is not None and md["type"] == "Degenerate":
            di = att["name_column"] or (att["key_columns"][0] if len(att["key_columns"]) == 1 else None)
            b = (di or {}).get("binding") or {}
            # the same call as add_degenerate_columns: it finds the column made there
            name = gen.fact_column(self.ft, b["table"], b["column"], name=att["name"],
                                   hidden=not att["visible"] or not att["enabled"], folder=cd["name"]) \
                if b.get("kind") == "column" and (self.ft.name, dim["id"]) in gen.degenerate_done else None
            if name is None:
                return att["name"], source, None, "no single column of the fact table holds this attribute"
            return att["name"], source, dax_col(self.ft.name, name), [(self.ft.name, name)]
        column = gen.dim_attr_cols[dim["id"]].get(att["id"])
        if column is None and att["usage"] == "Parent":
            return (att["name"], source, *self.parent(cd, dim, att))
        if column is None:
            return att["name"], source, None, "the attribute has no column in the model"
        dax, reads, _ = self.reach(cd["id"], column)
        return att["name"], source, dax, reads

    def parent(self, cd, dim, att):
        """MD returns the parent of the member of the row, a member without a parent itself (measured, Finance Details)."""
        gen, t = self.gen, self.gen.dim_tables.get(dim["id"])
        key = next((a["id"] for a in dim["attributes"] if a["usage"] == "Key"), None)
        name, code = gen.dim_attr_cols[dim["id"]].get(key), gen.dim_attr_keycols[dim["id"]].get(key)
        up = f"{att['name']} Parent Key"
        if t is None or not name or not code or up not in t.columns:
            return None, "the parent attribute of a parent-child hierarchy has no column of its own"
        parent, reads, _ = self.reach(cd["id"], up)
        if parent is None:
            return None, reads
        own, more, _ = self.reach(cd["id"], name)
        return (f"IF(ISBLANK({parent}), {own}, LOOKUPVALUE({dax_col(t.name, name)}, {dax_col(t.name, code)}, {parent}))",
                [*reads, *more, (t.name, code)])

    def rows(self):
        """(condition on a fact row, notes): the measures are blank beside an unrelated dimension and use the default member
        of a dimension while nothing of it is selected, so the rows behind them have to follow."""
        gen, g = self.gen, self.g
        parts, notes = [], []
        for dim_id, _tname, ref, flt in gen.mg_default_filters(g):
            cd = next((c for c in self.usage if gen.cube_dims[c]["dimension_id"] == dim_id), None)
            lost = []

            def related(m):
                dax = self.reach(cd, m.group(1).replace("]]", "]"))[0]
                lost.append(dax is None)
                return dax or ""
            test = re.sub(r"'(?:[^']|'')+'\[((?:[^\]]|\]\])+)\]", related, flt)
            if any(lost):
                notes.append(f"the measures use the default member of {ref} while nothing is selected; the rows are of all members")
            else:
                parts.append(f"(ISFILTERED({ref}) || {test})")
        kind, refs = gen.mg_guard(g)
        if kind == "blank":
            parts.append("NOT (" + " || ".join(f"ISFILTERED({r})" for r in refs) + ")")
        return " && ".join(parts) or None, notes

    def measure(self, m):
        source = f"[{self.g['name'].replace(']', ']]')}].[{m['name'].replace(']', ']]')}]"
        b = (m["source"] or {}).get("binding") or {}
        if (m["aggregate_function"] or "") == "Count":
            return m["name"], source, None, "the measure counts rows or values: 1 for a row it counts, no column of its own"
        name = self.gen.fact_column(self.ft, b["table"], b["column"]) if b.get("kind") == "column" else None
        if name is None:
            return m["name"], source, None, "the measure has no column of the fact table"
        return m["name"], source, dax_col(self.ft.name, name), [(self.ft.name, name)]


def facts(gen, action, details):
    """The `drillthrough` entry of the report item."""
    out = {"cube": gen.cube["name"], "measure_group": None, "table": None, "measures": [], "columns": [], "context": [], "rows": None, "expression": None,
           "condition": action.get("condition") or None, "default": (action.get("default") or "").lower() == "true",
           "maximum_rows": details.get("maximum_rows"), "problem": None, "notes": []}
    bound = {c["measure"] for c in details["columns"] if c["kind"] == "measure"}
    g, out["problem"] = group_of(gen, action, bound)
    ft = gen.mg_table.get(g["id"]) if g else None
    if g is not None and ft is None:
        out["problem"] = f"measure group '{g['name']}' has no table in the model"
    if out["problem"]:
        return out
    out["measure_group"], out["table"] = g["name"], ft.name
    out["measures"] = [gen.measure_by_mdname[m["name"]][1].name for m in g["measures"] if m["name"] in gen.measure_by_mdname]
    f, found = Facts(gen, g, ft), []
    by_id = {m["id"]: m for m in g["measures"]}
    out["converted_amounts"] = [by_id[c["measure"]]["name"] for c in details["columns"]
                                if c["kind"] == "measure" and by_id.get(c["measure"], {}).get("measure_expression")]
    for c in details["columns"]:
        if c["kind"] == "measure":
            m = by_id.get(c["measure"])
            found.append((*(f.measure(m) if m else (c["measure"] or "?", None, None, "a measure of another measure group")), None))
        elif c["kind"] == "attribute":
            cd = gen.cube_dims.get(c["cube_dimension"])
            found.append((*f.attribute(c), cd["name"] if cd else None))
        else:
            found.append((c.get("text") or "?", None, None, "unknown kind of column", None))
    names = [n.lower() for n, *_ in found]
    shared = [cd["dimension_id"] for cd in gen.cube_dims.values()]
    shared = {cd["name"] for cd in gen.cube_dims.values() if (cd["dimension_id"] in gen.dim_tables
              and shared.count(cd["dimension_id"]) > 1) or gen.ir["dimensions"].get(cd["dimension_id"], {}).get("copy_of")}
    used = set()
    for name, source, dax, reads, role in found:
        if role and (role in shared or names.count(name.lower()) > 1) and not name.lower().startswith(role.lower() + " "):
            name = f"{role} {name}"     # the year of the ship date is not taken for the year of the order
        base, n = name, 2
        while name.lower() in used:
            name, n = f"{base} ({n})", n + 1
        used.add(name.lower())
        out["columns"].append({"name": name, "source": source, "dax": dax, "reads": [list(r) for r in reads]} if dax
                              else {"name": name, "source": source, "problem": reads})
    out["context"] = [*gen.mg_remove_calls(g), *gen.mg_userelationships(g)] if gen.mg_guard(g)[0] == "remove" \
        else list(gen.mg_userelationships(g))
    out["rows"], out["notes"] = f.rows()
    good = [c for c in out["columns"] if c.get("dax")]
    if good:
        source = f"FILTER({dax_table(ft.name)}, {out['rows']})" if out["rows"] else dax_table(ft.name)
        body = ",\n    ".join([source, *(f"{quoted(c['name'])}, {c['dax']}" for c in good)])
        dax = f"SELECTCOLUMNS(\n    {body}\n)"
        if out["context"]:
            dax = "CALCULATETABLE(\n    " + ",\n    ".join([dax.replace("\n", "\n    "), *out["context"]]) + "\n)"
        out["expression"] = dax
    return out


def named_group(action):
    """Is the target of the action all measures of a measure group (not a choice of cells the converter cannot read)?"""
    return bool(re.fullmatch(r"\s*MeasureGroupMeasures\s*\(\s*([\"'])(.*?)\1\s*\)\s*", action.get("target") or "",
                             re.I | re.S))


def kept_back(gen, action, f, rivals):
    """Why the expression of `f` stays a proposal, or None. `rivals` are the facts of all actions on the same measure
    group, `f` among them."""
    if f["problem"]:
        return f["problem"].rstrip(".")
    if not named_group(action):
        return "the target of the action does not name the measure group"
    if f["condition"]:
        return "the action has a condition, a detail rows expression has none"
    if len(rivals) > 1 and not (f["default"] and sum(r["default"] for r in rivals) == 1):
        return "another action covers the same measures and this one is not the only default of them"
    if f["converted_amounts"]:
        return ("its columns have measures with a MeasureExpression (" + ", ".join(f["converted_amounts"]) + "), which is "
                "not converted: MD drills through the converted amounts")
    lost = [c["name"] for c in f["columns"] if "problem" in c and c["problem"] != MANY_TO_MANY]
    if lost:
        return "no DAX for " + ", ".join(lost)
    if not f["expression"] or not f["measures"]:
        return "no column or no measure to write"
    if f["notes"]:
        return "the rows differ from MD (see the note)"
    if f["context"]:
        return "the measures change relationships or filters (USERELATIONSHIP / REMOVEFILTERS), not compared on rows"
    g = next(g for g in gen.cube["measure_groups"] if g["name"] == f["measure_group"])
    other = sorted({a for a in (m["aggregate_function"] or "Sum" for m in g["measures"])
                    if a.lower() not in COMPARED_AGGREGATES})
    if other:
        return f"measures aggregated by {', '.join(other)}: the rows behind them were not compared"
    return unfiltered(gen, g, gen.mg_table[g["id"]])


def bridged(gen, bridge_id, cd, dt):
    """Does the dimension filter the table of the bridge measure group over an active relationship of its own role?"""
    bridge = next((x for x in gen.cube["measure_groups"] if x["id"] == bridge_id), None)
    table = gen.mg_table.get(bridge_id)
    if bridge is None or table is None or dt is None or cd["id"] not in {x["cube_dimension"] for x in bridge["dimensions"]}:
        return False
    r = Facts(gen, bridge, table).relationship(cd, dt)
    return r is not None and r.active and r.from_table == table.name


def unfiltered(gen, g, ft):
    """Why a filter of the model would not reach the rows of measure group `g` as it does in MD, or None. The table may
    be shared with other measure groups, whose relationships filter it as well."""
    reading, used, active = Facts(gen, g, ft), {ft.name}, {}
    for md in g["dimensions"]:
        cd = gen.cube_dims.get(md["cube_dimension"])
        if cd is None:
            continue
        dt = gen.dim_tables.get(cd["dimension_id"])
        if md["type"] == "ManyToMany":
            # a filter of the dimension passes the bridge: both relationships have to be there and active
            if not any(r.active and r.both and r.to_table == ft.name and r.origin == cd["name"] for r in gen.relationships):
                return (f"the many-to-many dimension '{cd['name']}' has no active relationship from its bridge to the "
                        "table: its filter would not reach the rows")
            if not bridged(gen, md.get("bridge_measure_group"), cd, dt):
                return (f"the bridge of the many-to-many dimension '{cd['name']}' has no active relationship to it: its "
                        "filter would not reach the rows")
            used.add(gen.mg_table[md["bridge_measure_group"]].name)
        if dt is None:
            continue
        used.add(dt.name)
        if md["type"] in ("Regular", "Reference"):
            r = reading.relationship(cd, dt)
            if r is None:
                return f"'{cd['name']}' has no relationship in the model: its filter would not reach the rows"
            active[dt.name] = active.get(dt.name, False) or r.active
    idle = sorted(name for name, on in active.items() if not on)
    if idle:
        return (f"the measure group has no active relationship to '{', '.join(idle)}': a filter there follows the "
                "relationship of another measure group on the same table")
    reaching, todo = {ft.name}, [ft.name]
    while todo:
        t = todo.pop()
        for r in gen.relationships:
            # a filter goes from to_table to from_table; `both` also the other way
            ways = [(r.from_table, r.to_table), *([(r.to_table, r.from_table)] if r.both else [])]
            for near, far in ways if r.active else []:
                if near == t and far not in reaching:
                    reaching.add(far)
                    todo.append(far)
    extra = sorted(reaching - used)
    if extra:
        return (f"the table is filtered by '{', '.join(extra)}', which the measure group does not use: MD ignores it, the "
                "rows would not")
    return None


def limit(gen, f):
    """What the detail rows do not do that MD does, or "" (measured on Adventure Works, 2026-12-28): for a column of a
    dimension related through a bridge MD returns a fact row once for every member of it."""
    if f["problem"]:
        return ""
    g = next(g for g in gen.cube["measure_groups"] if g["name"] == f["measure_group"])
    lost = {c["source"].split("].[")[0][2:] for c in f["columns"] if c.get("problem") == MANY_TO_MANY}
    table = gen.mg_table[g["id"]].name
    bridged = sorted(lost & {r.origin for r in gen.relationships if r.both and r.to_table == table})
    if not bridged:
        return ""
    return f"The MD action returns a row once for every member of {', '.join(bridged)}; these rows list each fact row once."


def lines(dax):
    return [x.strip() for x in (dax or "").splitlines() if x.strip()]


def snapshot(gen, f):
    """What the written rows were written against: the DAX of the measures of the action and the relationships of the
    fact table, as they stand in the TMDL. gap_check.py asks for a new comparison when they differ."""
    measures = {m.name: lines(m.expr) for t in gen.tables.values() for m in t.measures if m.name in f["measures"]}
    relationships = sorted([f"{q(r.from_table)}.{q(r.from_col)}", f"{q(r.to_table)}.{q(r.to_col)}", r.active, r.both,
                            r.many_to_many] for r in gen.relationships if f["table"] in (r.from_table, r.to_table))
    return {"measures": measures, "relationships": relationships}


def write(gen, action, f):
    """Put the expression of `f` into the model: the default of the fact table when the table holds no other measure,
    else on every measure of the action (MD cannot drill through a calculated member). Returns where it went."""
    table = gen.tables[f["table"]]
    mine = set(f["measures"])
    if all(m.name in mine for m in table.measures):
        holders, where = [table], f"defaultDetailRowsDefinition of '{table.name}'"
    else:
        holders = [m for t in gen.tables.values() for m in t.measures if m.name in mine]
        where = f"detailRowsDefinition of {len(holders)} measures of '{table.name}'"
    omitted = " | ".join(f"{c['name']}: {c['problem']}" for c in f["columns"] if "problem" in c)
    for h in holders:
        h.detail_rows = f["expression"]
        h.annotations["MD2TAB_DrillthroughOf"] = action["name"]
        if omitted:
            h.annotations["MD2TAB_DrillthroughOmitted"] = omitted
        h.annotations["MD2TAB_DrillthroughVerified"] = BY_CONVERTER
    f["snapshot"] = snapshot(gen, f)
    return where
