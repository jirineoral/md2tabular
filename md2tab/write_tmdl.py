"""Serialize the Generator's planned model to a TMDL folder."""
import os
import shutil

from gen_tmdl import q

TAB = "\t"


def expr_block(expr, indent):
    """Render `= expr` (single line) or a fenced multi-line block."""
    expr = expr.replace("\r\n", "\n").replace("\r", "\n").strip()
    if "\n" not in expr and len(expr) < 200:
        return f" = {expr}"
    return f" = {fenced(expr, indent)}"


def fenced(expr, indent):
    """``` block of an expression; its lines keep their own indentation."""
    pad = TAB * (indent + 1)
    body = "\n".join(pad + line.rstrip() for line in expr.splitlines())
    return f"```\n{body}\n{pad}```"


def annotation_value(v):
    v = " ".join(str(v).split())
    return v


def doc(desc, indent):
    if not desc:
        return []
    return [TAB * indent + "/// " + line for line in desc.strip().splitlines()]


def write_table(t, target, ds_name):
    L = doc(t.description, 0)
    L.append(f"table {q(t.name)}")
    if t.data_category:
        L.append(f"{TAB}dataCategory: {t.data_category}")
    if t.hidden:
        L.append(f"{TAB}isHidden")
    if t.detail_rows:
        L.append(f"{TAB}defaultDetailRowsDefinition = {fenced(t.detail_rows, 1)}")
    L.append("")
    for m in t.measures:
        L += doc(m.description, 1)
        L.append(f"{TAB}measure {q(m.name)}{expr_block(m.expr, 1)}")
        if m.format_expr:
            L.append(f"{TAB}{TAB}formatStringDefinition{expr_block(m.format_expr, 2)}")
        elif m.format:
            L.append(f"{TAB}{TAB}formatString: {m.format}")
        if m.folder:
            L.append(f"{TAB}{TAB}displayFolder: {m.folder}")
        if m.hidden:
            L.append(f"{TAB}{TAB}isHidden")
        if m.detail_rows:
            L.append(f"{TAB}{TAB}detailRowsDefinition = {fenced(m.detail_rows, 2)}")
        for k, v in m.annotations.items():
            L.append(f"{TAB}{TAB}annotation {q(k)} = {annotation_value(v)}")
        if m.kpi:
            L.append("")
            L.append(f"{TAB}{TAB}kpi")
            if m.kpi.get("target"):
                L.append(f"{TAB}{TAB}{TAB}targetExpression{expr_block(m.kpi['target'], 3)}")
            if m.kpi.get("status"):
                L.append(f"{TAB}{TAB}{TAB}statusExpression{expr_block(m.kpi['status'], 3)}")
                if m.kpi.get("status_graphic"):
                    L.append(f"{TAB}{TAB}{TAB}statusGraphic: {m.kpi['status_graphic']}")
            if m.kpi.get("trend"):
                L.append(f"{TAB}{TAB}{TAB}trendExpression{expr_block(m.kpi['trend'], 3)}")
                if m.kpi.get("trend_graphic"):
                    L.append(f"{TAB}{TAB}{TAB}trendGraphic: {m.kpi['trend_graphic']}")
        L.append("")
    for c in t.columns.values():
        L += doc(c.description, 1)
        head = f"{TAB}column {q(c.name)}"
        if c.dax:
            head += expr_block(c.dax, 1)
        L.append(head)
        L.append(f"{TAB}{TAB}dataType: {c.datatype}")
        if c.is_key:
            L.append(f"{TAB}{TAB}isKey")
        if c.hidden:
            L.append(f"{TAB}{TAB}isHidden")
        if c.format:
            L.append(f"{TAB}{TAB}formatString: {c.format}")
        if c.folder:
            L.append(f"{TAB}{TAB}displayFolder: {c.folder}")
        if c.sql:
            L.append(f"{TAB}{TAB}sourceColumn: {c.sql}")
        if c.sort_by:
            L.append(f"{TAB}{TAB}sortByColumn: {q(c.sort_by)}")
        L.append(f"{TAB}{TAB}summarizeBy: none")
        for k, v in c.annotations.items():
            L.append(f"{TAB}{TAB}annotation {q(k)} = {annotation_value(v)}")
        L.append("")
    for h in t.hierarchies:
        L += doc(h.description, 1)
        L.append(f"{TAB}hierarchy {q(h.name)}")
        if h.folder:
            L.append(f"{TAB}{TAB}displayFolder: {h.folder}")
        if h.hidden:
            L.append(f"{TAB}{TAB}isHidden")
        if getattr(h, "hide_members", None):
            L.append(f"{TAB}{TAB}hideMembers: {h.hide_members}")
        L.append("")
        for lname, col in h.levels:
            L.append(f"{TAB}{TAB}level {q(lname)}")
            L.append(f"{TAB}{TAB}{TAB}column: {q(col)}")
            L.append("")
    parts = (t.source.partitions or [(t.name, None)]) if t.source else []
    for pname, pquery in parts:
        sql = t.source.to_sql(pquery)
        if target == "ssas":
            L.append(f"{TAB}partition {q(pname)} = query")
            L.append(f"{TAB}{TAB}mode: import")
            L.append(f"{TAB}{TAB}source")
            L.append(f"{TAB}{TAB}{TAB}query{expr_block(sql, 3)}")
            L.append(f"{TAB}{TAB}{TAB}dataSource: {q(ds_name)}")
        else:
            m_sql = sql.replace('"', '""').replace("\r", "").replace("\n", "#(lf)")
            m = ("let\n"
                 f"    Source = Sql.Database(Server, Database, [Query = \"{m_sql}\"])\n"
                 "in\n"
                 "    Source")
            L.append(f"{TAB}partition {q(pname)} = m")
            L.append(f"{TAB}{TAB}mode: import")
            L.append(f"{TAB}{TAB}source{expr_block(m, 2)}")
        L.append("")
    for k, v in t.annotations.items():
        L.append(f"{TAB}annotation {q(k)} = {annotation_value(v)}")
    return "\n".join(L).rstrip() + "\n"


def write_calc_group(g, precedence):
    L = [f"table {q(g.name)}", "", f"{TAB}calculationGroup", f"{TAB}{TAB}precedence: {precedence}", ""]
    for name, expr, fmt in g.items:
        L.append(f"{TAB}{TAB}calculationItem {q(name)}{expr_block(expr, 2)}")
        if fmt:
            L.append(f"{TAB}{TAB}{TAB}formatStringDefinition{expr_block(fmt, 3)}")
        L.append("")
    L += [f"{TAB}column {q(g.column)}", f"{TAB}{TAB}dataType: string", f"{TAB}{TAB}summarizeBy: none",
          f"{TAB}{TAB}sourceColumn: Name", f"{TAB}{TAB}sortByColumn: Ordinal", "",
          f"{TAB}column Ordinal", f"{TAB}{TAB}dataType: int64", f"{TAB}{TAB}isHidden", f"{TAB}{TAB}summarizeBy: none",
          f"{TAB}{TAB}sourceColumn: Ordinal", ""]
    for k, v in g.annotations.items():
        L.append(f"{TAB}annotation {q(k)} = {annotation_value(v)}")
    return "\n".join(L).rstrip() + "\n"


def write_calc_table(ct):
    L = [f"table {q(ct.name)}", "", f"{TAB}partition {q(ct.name)} = calculated", f"{TAB}{TAB}mode: import",
         f"{TAB}{TAB}source{expr_block(ct.expr, 2)}", ""]
    for k, v in ct.annotations.items():
        L.append(f"{TAB}annotation {q(k)} = {annotation_value(v)}")
    return "\n".join(L).rstrip() + "\n"


def write(gen, folder, database_name, server="localhost", database=None, compatibility_level=1600):
    target = gen.target
    database = database or gen.ds.get("database") or "AdventureWorksDW"
    # TOM deserialization rejects level 1600 when measures and calculation items both have
    # formatStringDefinition (each alone passes; checked 2026-10-21) -> use 1601 when any is present
    if any(m.format_expr for t in gen.tables.values() for m in t.measures) or             any(fmt for g in getattr(gen, "calc_groups", []) for _, _, fmt in g.items):
        compatibility_level = max(compatibility_level, 1601)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(os.path.join(folder, "tables"))
    ds_name = "SqlServer"

    with open(os.path.join(folder, "database.tmdl"), "w", encoding="utf-8") as f:
        f.write(f"database {q(database_name)}\n{TAB}compatibilityLevel: {compatibility_level}\n")

    model = ["model Model", f"{TAB}culture: en-US",
             f"{TAB}defaultPowerBIDataSourceVersion: powerBI_V3" if target == "pbi" else None,
             f"{TAB}discourageImplicitMeasures", ""]
    model = [x for x in model if x is not None]
    model.append("annotation MD2TAB_Source = " + annotation_value(gen.ir["project_folder"]))
    if target == "pbi":
        # without it Power BI Desktop adds a hidden LocalDateTable for every date column on the first refresh
        # (31 tables on Adventure Works); the model already has its own Date dimension
        model.append("annotation __PBI_TimeIntelligenceEnabled = 0")
    model.append("")
    for t in gen.tables.values():
        model.append(f"ref table {q(t.name)}")
    extra = [(g.name, write_calc_group(g, i + 1)) for i, g in enumerate(getattr(gen, "calc_groups", []))]
    extra += [(ct.name, write_calc_table(ct)) for ct in getattr(gen, "calc_tables", [])]
    for name, _ in extra:
        model.append(f"ref table {q(name)}")
    if gen.perspective_defs:
        model.append("")
        for name, _ in gen.perspective_defs:
            model.append(f"ref perspective {q(name)}")
    if gen.roles:
        model.append("")
        for r in gen.roles:
            model.append(f"ref role {q(r['name'])}")
    with open(os.path.join(folder, "model.tmdl"), "w", encoding="utf-8") as f:
        f.write("\n".join(model) + "\n")

    if target == "ssas":
        cs = (f"Provider=MSOLEDBSQL;Data Source={server};Initial Catalog={database};"
              "Integrated Security=SSPI;Persist Security Info=false")
        with open(os.path.join(folder, "dataSources.tmdl"), "w", encoding="utf-8") as f:
            f.write(f"dataSource {q(ds_name)} = provider\n{TAB}connectionString: {cs}\n"
                    f"{TAB}impersonationMode: impersonateServiceAccount\n")
    else:
        with open(os.path.join(folder, "expressions.tmdl"), "w", encoding="utf-8") as f:
            for n, v in (("Server", server), ("Database", database)):
                f.write(f"expression {n} = \"{v}\" meta [IsParameterQuery=true, Type=\"Text\", "
                        f"IsParameterQueryRequired=true]\n\n")

    for t in gen.tables.values():
        fn = "".join(ch if ch not in '<>:"/\\|?*' else "_" for ch in t.name)
        with open(os.path.join(folder, "tables", fn + ".tmdl"), "w", encoding="utf-8") as f:
            f.write(write_table(t, target, ds_name))

    for name, text in extra:
        fn = "".join(ch if ch not in '<>:"/\\|?*' else "_" for ch in name)
        with open(os.path.join(folder, "tables", fn + ".tmdl"), "w", encoding="utf-8") as f:
            f.write(text)

    rel_lines = []
    for r in gen.relationships:
        rel_lines.append(f"relationship {r.name}")
        if not r.active:
            rel_lines.append(f"{TAB}isActive: false")
        if r.both:
            rel_lines.append(f"{TAB}crossFilteringBehavior: bothDirections")
        if r.many_to_many:
            rel_lines.append(f"{TAB}fromCardinality: many")
            rel_lines.append(f"{TAB}toCardinality: many")
        rel_lines.append(f"{TAB}fromColumn: {q(r.from_table)}.{q(r.from_col)}")
        rel_lines.append(f"{TAB}toColumn: {q(r.to_table)}.{q(r.to_col)}")
        if r.origin:
            rel_lines.append(f"{TAB}annotation MD_CubeDimension = {annotation_value(r.origin)}")
        rel_lines.append("")
    if rel_lines:
        with open(os.path.join(folder, "relationships.tmdl"), "w", encoding="utf-8") as f:
            f.write("\n".join(rel_lines))

    if gen.perspective_defs:
        os.makedirs(os.path.join(folder, "perspectives"))
        for name, members in gen.perspective_defs:
            L = [f"perspective {q(name)}", ""]
            for tname, mem in members.items():
                L.append(f"{TAB}perspectiveTable {q(tname)}")
                L.append("")
                for m in dict.fromkeys(mem["measures"]):
                    L.append(f"{TAB}{TAB}perspectiveMeasure {q(m)}")
                for c in dict.fromkeys(mem["columns"]):
                    L.append(f"{TAB}{TAB}perspectiveColumn {q(c)}")
                for h in dict.fromkeys(mem["hierarchies"]):
                    L.append(f"{TAB}{TAB}perspectiveHierarchy {q(h)}")
                L.append("")
            fn = "".join(ch if ch not in '<>:"/\\|?*' else "_" for ch in name)
            with open(os.path.join(folder, "perspectives", fn + ".tmdl"), "w", encoding="utf-8") as f:
                f.write("\n".join(L))

    if gen.roles:
        os.makedirs(os.path.join(folder, "roles"))
        for r in gen.roles:
            L = [f"role {q(r['name'])}", f"{TAB}modelPermission: {r.get('permission', 'read')}", ""]
            for tname, filters in r["filters"].items():
                expr = " && ".join(f"({x})" for x in filters) if len(filters) > 1 else filters[0]
                L.append(f"{TAB}tablePermission {q(tname)} = {expr}")
                L.append("")
            fn = "".join(ch if ch not in '<>:"/\\|?*' else "_" for ch in r["name"])
            with open(os.path.join(folder, "roles", fn + ".tmdl"), "w", encoding="utf-8") as f:
                f.write("\n".join(L))
