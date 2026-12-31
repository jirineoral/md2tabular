"""Generate a Tabular model (TMDL folder) + conversion report from the MD intermediate representation.

Design defaults (see docs/design-decisions.md):
- one table per database dimension; role-playing cube dimensions -> one active + inactive relationships
- snowflaked dimension tables are flattened with LEFT JOINs following DSV relationships
- reference dimensions stay separate tables related to the intermediate dimension table
- degenerate (fact) dimensions become visible columns on the fact table
- measure groups sharing a fact table are merged into one Tabular table
- parent-child dimensions are naturalized with PATH / PATHITEM calculated columns
- MDX calculated measures: deterministic translation of a safe subset, otherwise BLANK() placeholder
  with the original MDX kept in an annotation and a work item in the report
"""
import json
import os
import re
import uuid
from collections import OrderedDict, defaultdict

import mdx

# ---------------------------------------------------------------- helpers

NAMED_FORMATS = {
    "currency": "\\$#,0.00;(\\$#,0.00);\\$#,0.00",
    "percent": "0.00%",
    "standard": "#,0.00",
    "fixed": "0.00",
    "general number": "General",
    "short date": "Short Date",
    "long date": "Long Date",
}

ASSL_TO_TABULAR_TYPE = {
    "BigInt": "int64", "Integer": "int64", "SmallInt": "int64", "TinyInt": "int64",
    "UnsignedBigInt": "int64", "UnsignedInt": "int64", "UnsignedSmallInt": "int64",
    "UnsignedTinyInt": "int64", "Boolean": "boolean", "Currency": "decimal", "Decimal": "decimal",
    "Double": "double", "Single": "double", "Date": "dateTime", "DBDate": "dateTime",
    "DBTime": "dateTime", "DBTimeStamp": "dateTime", "WChar": "string", "Char": "string",
    "BSTR": "string", "Binary": "binary",
}

NUMERIC = {"int64", "decimal", "double"}


def q(name):
    """Quote a TMDL object name when needed."""
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return name
    return "'" + name.replace("'", "''") + "'"


def _is_true(v):
    return str(v or "").strip().lower() in ("true", "1")


def dax_table(name):
    return "'" + name.replace("'", "''") + "'"


def dax_col(table, col):
    return f"{dax_table(table)}[{col.replace(']', ']]')}]"


def sql_ident(name):
    return "[" + name.replace("]", "]]") + "]"


def map_format(fs):
    if not fs:
        return None
    return NAMED_FORMATS.get(fs.strip().lower(), fs)


class UniqueNames:
    def __init__(self):
        self.used = set()

    def get(self, name, suffix=" (2)"):
        base, n, cand = name, 2, name
        while cand.lower() in self.used:
            cand = f"{base} ({n})"
            n += 1
        self.used.add(cand.lower())
        return cand

    def reserve(self, name):
        self.used.add(name.lower())


# ---------------------------------------------------------------- report


class Report:
    def __init__(self):
        self.items = []

    def add(self, area, obj, feature, level, status, detail, original=None, suggestion=None):
        self.items.append(OrderedDict(
            id=f"R{len(self.items) + 1:03d}", area=area, object=obj, feature=feature,
            automation=level, status=status, detail=detail, original=original, suggestion=suggestion))
        return self.items[-1]


# ---------------------------------------------------------------- model objects


class Column:
    def __init__(self, name, datatype, sql=None, dax=None, hidden=False, folder=None, description=None):
        self.name, self.datatype, self.sql, self.dax = name, datatype, sql, dax
        self.hidden, self.folder, self.description = hidden, folder, description
        self.sort_by = None
        self.is_key = False
        self.format = None
        self.summarize_by = None if datatype in NUMERIC else None
        self.data_category = None
        self.annotations = OrderedDict()


class Measure:
    def __init__(self, name, expr, fmt=None, folder=None, hidden=False, description=None):
        self.name, self.expr, self.format, self.folder = name, expr, fmt, folder
        self.hidden, self.description = hidden, description
        self.annotations = OrderedDict()
        self.kpi = None
        self.format_expr = None
        self.detail_rows = None


class Hierarchy:
    def __init__(self, name, levels, folder=None, hidden=False, description=None):
        self.name, self.levels, self.folder, self.hidden, self.description = name, levels, folder, hidden, description
        self.hide_members = None  # "hideBlankMembers" for ragged hierarchies (compatibility level 1400+)


class Table:
    def __init__(self, name, kind):
        self.name, self.kind = name, kind
        self.columns = OrderedDict()   # name -> Column
        self.measures = []
        self.hierarchies = []
        self.data_category = None
        self.hidden = False
        self.description = None
        self.detail_rows = None  # default detail rows expression of the table
        self.names = UniqueNames()
        self.source = None             # SqlSource
        self.annotations = OrderedDict()

    def add_column(self, col):
        col.name = self.names.get(col.name)
        self.columns[col.name] = col
        return col


class Relationship:
    def __init__(self, from_table, from_col, to_table, to_col, active=True, both=False,
                 many_to_many=False, origin=None):
        self.from_table, self.from_col, self.to_table, self.to_col = from_table, from_col, to_table, to_col
        self.active, self.both, self.many_to_many, self.origin = active, both, many_to_many, origin
        self.name = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{from_table}|{from_col}|{to_table}|{to_col}"))


# ---------------------------------------------------------------- SQL source planning


class SqlSource:
    """SELECT over a DSV table with snowflake LEFT JOINs to other DSV tables."""

    def __init__(self, gen, main_table_id):
        self.gen = gen
        self.dsv = gen.dsv
        self.main = main_table_id
        self.aliases = OrderedDict([(main_table_id, "t0")])
        self.joins = []           # (alias, table_id, [(child_alias, child_col, parent_col)])
        self.select = OrderedDict()  # alias name -> sql expression
        self.outer = OrderedDict()   # alias name -> sql expression over the inner query (alias q)
        self.partitions = []         # [(name, partition query or None)]; empty -> one partition
        self.distinct = False

    def alias_for(self, table_id):
        if table_id in self.aliases:
            return self.aliases[table_id]
        path = self.gen.join_path(self.main, table_id, list(self.aliases))
        if path is None:
            return None
        for rel in path:
            parent = rel["parent"]
            if parent in self.aliases:
                continue
            child_alias = self.aliases[rel["child"]]
            a = f"t{len(self.aliases)}"
            self.aliases[parent] = a
            on = list(zip(rel["child_keys"], rel["parent_keys"]))
            self.joins.append((a, parent, [(child_alias, c, p) for c, p in on]))
        return self.aliases[table_id]

    def col_expr(self, table_id, column_id):
        a = self.alias_for(table_id)
        if a is None:
            return None
        t = self.dsv["tables"].get(table_id)
        if t is None or column_id not in t["columns"]:
            return None
        return f"{a}.{sql_ident(self.gen.dsv_output_name(table_id, column_id))}"

    def add(self, out_name, expr):
        self.select[out_name] = expr
        return out_name

    def add_outer(self, out_name, expr):
        """Column computed over the inner SELECT (window functions over output columns)."""
        self.outer[out_name] = expr
        return out_name

    def to_sql(self, partition_query=None):
        inner = self._inner_sql(partition_query)
        if not self.outer:
            return inner
        sel = ",\n".join(f"    {expr} AS {sql_ident(name)}" for name, expr in self.outer.items())
        body = "\n".join("    " + line for line in inner.splitlines())
        return f"SELECT\n    q.*,\n{sel}\nFROM (\n{body}\n) AS q"

    def _inner_sql(self, partition_query=None):
        sel = [f"    {expr} AS {sql_ident(name)}" for name, expr in self.select.items()]
        lines = ["SELECT" + (" DISTINCT" if self.distinct else "")] + [",\n".join(sel)]
        lines.append(f"FROM {self.gen.dsv_from(self.main, partition_query)} AS t0")
        for a, tid, on in self.joins:
            cond = " AND ".join(f"{ca}.{sql_ident(self.gen.dsv_output_name(self.gen.table_of_alias(self, ca), c))} = "
                                f"{a}.{sql_ident(self.gen.dsv_output_name(tid, p))}" for ca, c, p in on)
            lines.append(f"LEFT OUTER JOIN {self.gen.dsv_from(tid)} AS {a} ON {cond}")
        return "\n".join(lines)


# ---------------------------------------------------------------- generator


def propagate_review(gen):
    """A measure that reads a `review` measure inherits its doubt: its numbers are only as good as that measure.
    `converted` and `pattern` become `review` (report item and annotation), repeated along the whole chain.
    A `converted` measure reading a `pattern` one becomes `pattern` (with a `dependency` report item for
    each change). `placeholder` and `blocked` stay as they are."""
    measures = [m for t in gen.tables.values() for m in t.measures]
    applied = {i["object"] for i in gen.report.items
               if i["feature"] == "SCOPE assignments" and i["status"] in ("pattern", "review")}
    doubtful = {m.name for m in measures if m.annotations.get("MD2TAB_Status") == "review"}
    changed = True
    while changed:
        changed = False
        for m in measures:
            if m.name in doubtful or m.annotations.get("MD2TAB_Status") not in ("converted", "pattern"):
                continue
            hit = sorted(mdx.dax_measure_refs(m.expr) & doubtful)
            if not hit:
                continue
            doubtful.add(m.name)
            changed = True
            m.annotations["MD2TAB_Status"] = "review"
            m.annotations["MD2TAB_ReviewBecause"] = json.dumps(hit, ensure_ascii=False)
            why = [("changed by a SCOPE/assignment that is reproduced as measure steps but not proven equal"
                    if f"[{h}]" in applied else
                    "changed by a SCOPE/assignment that is not reproduced, or not equal to the cube for the "
                    "reason in its own report row") for h in hit]
            gen.report.add("measure", f"[{m.name}]", "dependency", "B", "review",
                           "References " + ", ".join(f"[{h}]" for h in hit) + ", " + " / ".join(dict.fromkeys(why))
                           + ": its numbers are as uncertain as that measure.")
    for m in measures:      # changed by the script itself (apply_mdx_map.mark_assigned): the readers' list says what it reads as well
        hit = sorted(mdx.dax_measure_refs(m.expr) & doubtful - {m.name}) if m.name in getattr(gen, "assigned_measures", ()) else []
        if hit and m.annotations.get("MD2TAB_Status") == "review":
            m.annotations["MD2TAB_ReviewBecause"] = json.dumps(hit, ensure_ascii=False)
    # a `converted` measure that reads a `pattern` measure is only as exact as that pattern: it becomes `pattern`
    patterned = {m.name for m in measures if m.annotations.get("MD2TAB_Status") == "pattern"}
    changed = True
    while changed:
        changed = False
        for m in measures:
            if m.name in patterned or m.annotations.get("MD2TAB_Status") != "converted":
                continue
            hit = sorted(mdx.dax_measure_refs(m.expr) & patterned)
            if not hit:
                continue
            patterned.add(m.name)
            changed = True
            m.annotations["MD2TAB_Status"] = "pattern"
            m.annotations["MD2TAB_PatternBecause"] = ", ".join(hit)
            gen.report.add("measure", f"[{m.name}]", "dependency", "B", "pattern",
                           "References " + ", ".join(f"[{h}]" for h in hit) + ", a pattern conversion (verify with "
                           "numbers): this measure is exact only as far as that one is.")


class CubeNotFound(ValueError):
    """--cube names no cube of the project."""


class Generator:
    def __init__(self, ir, cube_name=None, target="ssas", options=None):
        self.pc_columns = {}       # (table, parent attribute) -> columns of the member itself, for its All member
        self.opt = dict(parent_child_depth=6, safe_divide=False, mdx_patterns=True, fiscal_year_end=None,
                        time_shift="dateadd", current_member="slicer")
        self.opt.update(options or {})
        if self.opt.get("role_playing") == "copy":
            import copy   # the copy mode rewrites the IR: the caller's one stays as parsed (read gen.ir afterwards)
            ir = copy.deepcopy(ir)
        self.ir = ir
        self.target = target
        cubes = ir["cubes"]
        want = (cube_name or "").lower()
        if cube_name and not any(c["name"].lower() == want for c in cubes):
            raise CubeNotFound(f"cube '{cube_name}' not found; the project has: "
                             + (", ".join(c["name"] for c in cubes) or "no cube"))
        self.cube = next((c for c in cubes if c["name"].lower() == want), cubes[0] if cubes else None)
        # a project without a data source view (e.g. one that holds only data mining structures) still gets a report
        self.dsv = ir["dsvs"][0] if ir["dsvs"] else {"id": None, "name": None, "data_source": None,
                                                    "tables": {}, "relationships": []}
        self.ds = ir["data_sources"][0] if ir["data_sources"] else {}
        self.report = Report()
        self.role_copies = []           # (database dimension name, [cube dimension names]) given one table per role
        if self.opt.get("role_playing") == "copy" and self.cube:
            self.copy_role_playing_dimensions()
        self.tables = OrderedDict()
        self.relationships = []
        self.model_measure_names = UniqueNames()
        self.dim_tables = {}            # db dimension id -> Table
        self.dim_attr_cols = defaultdict(dict)  # db dim id -> attr id -> visible column name
        self.dim_attr_keycols = defaultdict(dict)  # db dim id -> attr id -> hidden key column name
        self.dim_attr_valuecols = defaultdict(dict)  # db dim id -> attr id -> ValueColumn column name
        self.date_copies = {}   # db dim id -> hidden copy of a date key for time functions (shifted_above_its_key)
        self.cube_dims = {d["id"]: d for d in self.cube["dimensions"]} if self.cube else {}
        self.fact_tables = {}           # dsv table id -> Table
        self.mg_table = {}              # measure group id -> Table
        self.measure_by_mdname = {}     # MD measure name -> (Table, Measure)
        self.perspective_defs = []
        self.roles = []
        self.date_column = None         # (table, column) for time intelligence
        self.time_dim_id = None
        self.pending_sort_checks = []   # (table, column, sortBy column) to verify against data
        self.attr_rel_checks = []       # declared MD attribute relationships to verify against data
        self.deferred_sorts = []
        self.ragged_copies = []  # (table, level column, attribute column, report object) from ragged_levels
        self.translation_counts = 0
        self.role_playing = []
        self.reported_refs = set()
        self.degenerate_refs = []   # reference dimensions whose intermediate is a degenerate (fact) dimension
        self.degenerate_inactive = []   # their relationships no fact measure group uses: inactive, bridge via USERELATIONSHIP
        self.degenerate_done = set()
        self.degenerate_facts = defaultdict(list)   # degenerate dimension id -> fact tables that carry its columns
        self.mg_grain_guards = defaultdict(list)   # measure group id -> [(table, column)] below granularity
        self.mg_rels = defaultdict(list)           # measure group id -> relationships on its filter paths
        self._userel_reported = set()
        self._unrelated = {}
        self.guard_unrelated = self.opt.get("role_playing") == "copy" or bool(self.opt.get("unrelated_guard"))

    # ---------- role-playing: --role-playing copy
    def copy_role_playing_dimensions(self):
        """One table per cube dimension for a database dimension that several cube dimensions use (MD role-playing).

        The IR is rewritten before generation: the first cube dimension keeps the database dimension, every other
        one gets a deep copy with a new id, named after the cube dimension. Tables, keys, relationships, the MDX
        mapping spec and the guards then follow without a special case. Degenerate dimensions have no table and are
        left alone."""
        import copy
        cds = self.cube["dimensions"]
        by_id = {c["id"]: c for c in cds}
        degenerate = {by_id[md["cube_dimension"]]["dimension_id"] for g in self.cube["measure_groups"]
                      for md in g["dimensions"] if md["type"] == "Degenerate" and md["cube_dimension"] in by_id}
        roles = OrderedDict()
        for cd in cds:
            roles.setdefault(cd["dimension_id"], []).append(cd)
        for dim_id, group in roles.items():
            base = self.ir["dimensions"].get(dim_id)
            if len(group) < 2 or base is None or dim_id in degenerate:
                continue
            for cd in group[1:]:
                new = copy.deepcopy(base)
                nid, n = f"{dim_id} ({cd['name']})", 1
                while nid in self.ir["dimensions"]:
                    n += 1
                    nid = f"{dim_id} ({cd['name']}) {n}"
                new["id"], new["name"], new["copy_of"] = nid, cd["name"], dim_id
                self.ir["dimensions"][nid] = new
                cd["dimension_id"] = nid
            self.role_copies.append((base["name"], [cd["name"] for cd in group]))
            self.report.add("dimension", base["name"], "role-playing dimension (copy per role)", "A", "converted",
                            f"Database dimension '{base['name']}' is used by {len(group)} cube dimensions "
                            f"[{', '.join(cd['name'] for cd in group)}]: one table per cube dimension "
                            "(--role-playing copy). Each role has its own relationship and its own filter; a filter "
                            "on one role no longer filters the others.",
                            suggestion="Measure groups that do not use a role ignore it (REMOVEFILTERS), as MD does.")

    # ---------- DSV helpers
    def dsv_output_name(self, table_id, column_id):
        t = self.dsv["tables"][table_id]
        c = t["columns"][column_id]
        return c["id"] if (c["computed"] or t["is_named_query"]) else c["db_column"]

    def dsv_from(self, table_id, partition_query=None):
        t = self.dsv["tables"][table_id]
        if partition_query:
            base = "(\n" + partition_query.strip() + "\n)"
        elif t["is_named_query"]:
            base = "(\n" + t["query"].strip() + "\n)"
        else:
            base = f"{sql_ident(t['schema'] or 'dbo')}.{sql_ident(t['db_table'])}"
        calcs = [c for c in t["columns"].values() if c["computed"]]
        if not calcs:
            return base
        extra = ",\n        ".join(f"({c['computed']}) AS {sql_ident(c['id'])}" for c in calcs)
        return f"(SELECT src.*,\n        {extra}\n    FROM {base} AS src)"

    @staticmethod
    def table_of_alias(src, alias):
        for tid, a in src.aliases.items():
            if a == alias:
                return tid
        raise KeyError(alias)

    def join_path(self, start, target, known):
        """BFS along many-to-one DSV relationships (child -> parent) from any known table."""
        rels = self.dsv["relationships"]
        frontier = [(k, []) for k in known]
        seen = set(known)
        while frontier:
            nxt = []
            for tid, path in frontier:
                for r in rels:
                    if r["child"] == tid and r["parent"] not in seen and r["parent"] != r["child"]:
                        p = path + [r]
                        if r["parent"] == target:
                            return p
                        seen.add(r["parent"])
                        nxt.append((r["parent"], p))
            frontier = nxt
        return None

    def dsv_type(self, table_id, column_id, fallback="string"):
        t = self.dsv["tables"].get(table_id)
        if t and column_id in t["columns"]:
            return t["columns"][column_id]["datatype"]
        return fallback

    def item_type(self, di):
        b = di["binding"] or {}
        if b.get("kind") == "column":
            return self.dsv_type(b["table"], b["column"], ASSL_TO_TABULAR_TYPE.get(di["datatype"], "string"))
        return ASSL_TO_TABULAR_TYPE.get(di["datatype"], "string")

    # ---------- entry
    def report_mining_structures(self):
        for ms in self.ir.get("mining_structures") or []:
            models = ms.get("models") or []
            algos = ", ".join(f"{m['name']} ({m['algorithm']})" if m.get("algorithm") else m["name"] for m in models)
            detail = (f"Data mining structure with {len(models)} model(s)" + (f": {algos}" if algos else "")
                      if not ms.get("unreadable") else "Data mining structure (file not readable)")
            self.report.add("model", ms["name"], "data mining structure", "C", "skipped",
                            detail + ". Tabular has no data mining; the structure is not converted.",
                            suggestion="Rebuild the models outside Analysis Services (e.g. Python or Azure ML) "
                                       "on the converted model or its source tables.")

    def report_other_cubes(self):
        others = [c["name"] for c in self.ir["cubes"] if c is not self.cube]
        for name in others:
            self.report.add("model", name, "cube", "C", "skipped",
                            f"The project has {len(others) + 1} cubes; this run converts '{self.cube['name']}' only. "
                            f"'{name}' is not converted.", suggestion=f"Run the conversion again with --cube \"{name}\".")

    def build(self):
        self.report_mining_structures()
        self.report_other_cubes()
        if self.cube is None:
            self.report.add("model", "-", "cube", "C", "skipped", "Project has no cube; only dimensions converted.")
        self.plan_dimensions()
        self.plan_deferred_sorts()
        self.utility, self.utility_checks = {}, []
        candidates = {}
        if self.cube and self.opt.get("mdx_patterns"):
            import mdx_scope
            candidates = mdx_scope.utility_dimensions(self.ir, self.cube)
            self.utility = mdx_scope.confirmed_utility(candidates, self.opt.get("utility_members") or {})
        if self.cube:
            self.plan_facts()
            self.plan_relationships()
            self.check_ambiguity()
            self.plan_utility_checks(candidates)
            self.plan_measures()
            self.plan_mdx_script()
            self.plan_kpis()
            import apply_mdx_map
            if self.opt.get("mdx_patterns"):
                apply_mdx_map.apply(self, fiscal_year_end=self.opt.get("fiscal_year_end"),
                                    time_shift=self.opt.get("time_shift"),
                                    current_member=self.opt.get("current_member"))
            else:
                apply_mdx_map.mark_assigned(self, apply_mdx_map.unapplied_writes(self))      # no assignment converts in this mode
                apply_mdx_map.block_dependents(self)   # apply() ends with it; a reader of a placeholder is wrong too
            propagate_review(self)
            self.plan_perspectives()
            self.plan_actions()
        self.plan_security()
        self.plan_misc()
        return self

    # ---------- dimensions
    def used_db_dims(self):
        if not self.cube:
            return list(self.ir["dimensions"].keys())
        ids = []
        degenerate = set()
        for g in self.cube["measure_groups"]:
            for md in g["dimensions"]:
                if md["type"] == "Degenerate":
                    degenerate.add(self.cube_dims[md["cube_dimension"]]["dimension_id"])
        for cd in self.cube["dimensions"]:
            if cd["dimension_id"] not in ids:
                ids.append(cd["dimension_id"])
        self.degenerate_dims = degenerate
        return [i for i in ids if i not in degenerate]

    def table_name_for_dim(self, dim):
        roles = [cd for cd in self.cube_dims.values() if cd["dimension_id"] == dim["id"]]
        if len(roles) == 1:
            return roles[0]["name"]
        return dim["name"]

    def plan_dimensions(self):
        self.degenerate_dims = set()
        for dim_id in self.used_db_dims():
            dim = self.ir["dimensions"].get(dim_id)
            if dim is None:
                self.report.add("dimension", dim_id, "missing .dim", "C", "skipped", "Dimension file not found in project.")
                continue
            self.build_dim_table(dim)

    def attribute_source_table(self, att):
        for di in att["key_columns"] + ([att["name_column"]] if att["name_column"] else []):
            b = di["binding"] if di else None
            if b and b.get("kind") == "column":
                return b["table"]
        return None

    def build_dim_table(self, dim):
        key_attr = next((a for a in dim["attributes"] if a["usage"] == "Key"), dim["attributes"][0])
        main = self.attribute_source_table(key_attr)
        if main is None or main not in self.dsv["tables"]:
            self.report.add("dimension", dim["name"], "key binding", "C", "skipped",
                            "Key attribute is not column-bound to a DSV table.")
            return
        t = Table(self.table_name_for_dim(dim), "dimension")
        t.description = dim.get("description")
        src = SqlSource(self, main)
        src.distinct = True  # MD reads dimension members with SELECT DISTINCT
        t.source = src
        self.tables[t.name] = t
        self.dim_tables[dim["id"]] = t
        if dim["type"] == "Time":
            t.data_category = "Time"
            self.time_dim_id = self.time_dim_id or dim["id"]

        parent_attrs = [a for a in dim["attributes"] if a["usage"] == "Parent"]

        def bound_expr(di):
            b = di["binding"] if di else None
            if not b or b.get("kind") != "column":
                return None
            return src.col_expr(b["table"], b["column"])

        for att in dim["attributes"]:
            if att["usage"] == "Parent":
                continue
            keys = [bound_expr(k) for k in att["key_columns"]]
            if any(k is None for k in keys) or not keys:
                self.report.add("dimension", f"{dim['name']}.{att['name']}", "attribute binding", "C", "skipped",
                                "Attribute key not resolvable to DSV columns (expression/unreachable table).")
                continue
            name_di = att["name_column"] or (att["key_columns"][0] if len(att["key_columns"]) == 1 else None)
            name_expr = bound_expr(name_di) if name_di else None
            if name_expr is None:
                # composite key without name column: display concatenation
                name_expr = "CONCAT(" + ", ' - ', ".join(keys) + ")"
                name_type = "string"
            else:
                name_type = self.item_type(name_di)
            vis = Column(att["name"], name_type, hidden=not att["visible"] or not att["enabled"],
                         folder=att["display_folder"], description=att["description"])
            if not att["enabled"]:
                vis.annotations["MD_AttributeHierarchyEnabled"] = "false"
            t.add_column(vis)
            vis.sql = src.add(vis.name, name_expr)
            self.dim_attr_cols[dim["id"]][att["id"]] = vis.name

            same_as_name = len(keys) == 1 and keys[0] == name_expr
            key_col = None
            if same_as_name:
                key_col = vis.name
            elif len(keys) == 1:
                kc_name = self.dsv_output_name(att["key_columns"][0]["binding"]["table"],
                                               att["key_columns"][0]["binding"]["column"]) \
                    if att["usage"] == "Key" else f"{att['name']} Key"
                kc = t.add_column(Column(kc_name, self.item_type(att["key_columns"][0]), hidden=True))
                kc.sql = src.add(kc.name, keys[0])
                key_col = kc.name
            else:
                kc = t.add_column(Column(f"{att['name']} Key", "string", hidden=True))
                kc.sql = src.add(kc.name, "CONCAT(" + ", '|', ".join(keys) + ")")
                kc.annotations["MD_CompositeKey"] = str(len(keys))
                key_col = kc.name
                if att["name_column"]:
                    self.report.add("dimension", f"{t.name}[{vis.name}]", "composite key", "B", "review",
                                    f"MD key has {len(keys)} columns; the visible column groups by name only. "
                                    "Members with the same name under different parents are merged when the column "
                                    "is used outside its hierarchy.",
                                    suggestion="Keep hierarchy navigation; if uniqueness matters, make the name unique "
                                               "(e.g. append parent) or expose the key column.")
            self.dim_attr_keycols[dim["id"]][att["id"]] = key_col
            # sorting
            if att["order_by"] == "Key" and not same_as_name:
                # MD orders members by key; names may repeat under different keys (members merge in
                # Tabular), so the sort value is the minimum key rank per name -> always a valid sortBy.
                if len(keys) == 1 and t.columns[key_col].datatype in NUMERIC | {"dateTime"}:
                    base = key_col
                else:
                    rc = f"{att['name']} Key Rank"
                    src.add(rc, "DENSE_RANK() OVER (ORDER BY " + ", ".join(keys) + ")")
                    base = rc
                sc = t.add_column(Column(f"{att['name']} Sort", "int64" if base != key_col else
                                         t.columns[key_col].datatype, hidden=True))
                sc.sql = src.add_outer(sc.name, f"MIN(q.{sql_ident(base)}) OVER (PARTITION BY q.{sql_ident(vis.name)})")
                sc.sort_base = base
                vis.sort_by = sc.name
                self.pending_sort_checks.append((t.name, vis.name, vis.sort_by))
            elif att["order_by"] in ("AttributeKey", "AttributeName") and att["order_by_attribute"]:
                self.deferred_sorts.append((dim, t, vis, att))

            for extra, label in ((att["unary_operator_column"], "UnaryOperatorColumn"),
                                 (att["custom_rollup_column"], "CustomRollupColumn"),
                                 (att["custom_rollup_properties_column"], "CustomRollupPropertiesColumn"),
                                 (att["value_column"], "ValueColumn")):
                if label == "ValueColumn" and not extra and self.shifted_above_its_key(dim, att, t.columns[key_col]):
                    # DATEADD and DATESYTD filter the date column; as the key it is below the grain of that measure
                    # group, whose REMOVEFILTERS (or ISFILTERED) would then drop the shifted period (measured)
                    c = t.add_column(Column(f"{att['name']} ValueColumn", "dateTime", hidden=True))
                    c.sql = src.add(c.name, keys[0])
                    c.is_key = True     # the table is a date table by this column: DATEADD clears the other ones
                    self.dim_attr_valuecols[dim["id"]][att["id"]] = c.name
                    self.date_copies[dim["id"]] = c.name
                    self.report.add("dimension", f"{t.name}[{att['name']}]", "date column for time navigation", "B",
                                    "converted", "A measure group joins this dimension above the date. Its measures ignore "
                                    "or refuse a filter on the date key, so time functions use a hidden copy of it. A "
                                    "year-to-date of these measures on a day shows the periods up to the current one; MD "
                                    "adds the value of the period once per day.")
                if extra:
                    e = bound_expr(extra)
                    if e:
                        c = t.add_column(Column(f"{att['name']} {label}", self.item_type(extra), hidden=True))
                        c.sql = src.add(c.name, e)
                        if label == "ValueColumn":
                            self.dim_attr_valuecols[dim["id"]][att["id"]] = c.name
                    lvl = "B" if label == "ValueColumn" else "C"
                    self.report.add("dimension", f"{t.name}[{att['name']}]", label, lvl, "info" if lvl == "B" else "manual",
                                    f"{label} carried as hidden column; MD rollup/value semantics not reproduced.",
                                    suggestion="Unary operators: SQLBI parent-child pattern with signed PATH sums; "
                                               "custom rollups: rewrite as DAX measure logic." if lvl == "C" else
                                               "Use the value column in measures/sort if the display name is not the value.")
            if att["discretization_method"] and att["discretization_method"] != "None":
                self.report.add("dimension", f"{t.name}[{att['name']}]", "Discretization", "B", "manual",
                                f"DiscretizationMethod={att['discretization_method']} buckets={att['discretization_bucket_count']}.",
                                suggestion="Create a banding column (SQL CASE or DAX SWITCH) with explicit bucket boundaries.")

            if not att["is_aggregatable"]:
                self.report.add("dimension", f"{t.name}[{att['name']}]", "IsAggregatable=false", "C", "manual",
                                "MD has no All member here (typical Scenario/Currency). Tabular will sum across members.",
                                suggestion="Guard measures: IF(HASONEVALUE(col), ..., ) or force a default in CALCULATE.")

        for p in parent_attrs:
            self.build_parent_child(dim, t, src, key_attr, p)

        # declared attribute relationships (A determines B) -> data checks; MD silently picks one B per A
        for att in dim["attributes"]:
            a_col = self.dim_attr_keycols[dim["id"]].get(att["id"])
            if a_col is None or att["usage"] == "Key":
                continue
            for r in att["relationships"]:
                b = next((x for x in dim["attributes"] if x["id"] == r["attribute"]), None)
                b_col = self.dim_attr_keycols[dim["id"]].get(r["attribute"])
                if b and b_col and b_col != a_col:
                    self.attr_rel_checks.append({"table": t.name, "dimension": dim["id"], "from": att["name"],
                                                 "to": b["name"], "from_col": a_col, "to_col": b_col})

        # hierarchies
        for h in dim["hierarchies"]:
            levels = []
            for lv in h["levels"]:
                col = self.dim_attr_cols[dim["id"]].get(lv["source_attribute"])
                if col is None:
                    break
                levels.append((lv["name"], col))
            if len(levels) != len(h["levels"]):
                self.report.add("dimension", f"{t.name}.{h['name']}", "hierarchy", "C", "skipped",
                                "Hierarchy references an attribute that was not converted.")
                continue
            hn = t.names.get(h["name"])
            hier = Hierarchy(hn, levels, folder=h["display_folder"], hidden=not h["visible"],
                             description=h.get("description"))
            self.ragged_levels(dim, t, src, h, hier)
            t.hierarchies.append(hier)
        if dim.get("unknown_member") and dim["unknown_member"] != "None":
            self.report.add("dimension", t.name, "UnknownMember", "A", "info",
                            f"UnknownMember={dim['unknown_member']}: Tabular shows unmatched fact rows under the blank member.")
        if dim.get("translations"):
            self.translation_counts += dim["translations"]
        if dim.get("proactive_caching"):
            self.report.add("dimension", t.name, "ProactiveCaching", "C", "manual",
                            "Proactive caching is switched on for the dimension; Tabular refreshes on a schedule or "
                            "via DirectQuery, not on source notification.",
                            suggestion="Choose a refresh schedule, or DirectQuery / a hybrid table.")
        if dim.get("writeback") == "true":
            self.report.add("dimension", t.name, "Writeback", "C", "manual", "Dimension writeback has no Tabular equivalent.")

    RAGGED = {"NoName": "name", "OnlyChildWithNoName": "name",
              "ParentName": "parent", "OnlyChildWithParentName": "parent"}

    def ragged_levels(self, dim, t, src, h, hier):
        """HideMemberIf -> hideBlankMembers on the hierarchy, with a hidden level column per ragged level that is
        NULL where MD hides the member. The attribute column keeps its values: MD hides members only in the
        user hierarchy, the attribute hierarchy still shows them."""
        mapped = []
        attr_cols = [c for _, c in hier.levels]  # MD compares with the parent member's own name
        for i, lv in enumerate(h["levels"]):
            rule = lv.get("hide_member_if")
            if not rule or rule == "Never":
                continue
            obj = f"{t.name}.{h['name']}.{lv['name']}"
            col = t.columns.get(attr_cols[i])
            parent = t.columns.get(attr_cols[i - 1]) if i > 0 else None
            why = None
            if rule not in self.RAGGED:
                why = f"HideMemberIf={rule} is not known."
            elif col is None or col.datatype != "string" or col.sql not in src.select:
                why = "the level column is not a string column of the dimension query."
            elif self.RAGGED[rule] == "parent" and parent is not None and parent.datatype != "string":
                why = "the parent level column is not a string column (MD compares member names)."
            elif self.RAGGED[rule] == "parent" and (parent is None or parent.sql not in src.select):
                why = "the level has no parent level column in the dimension query."
            elif self.cube_names_hierarchy(dim, h):
                why = ("the MDX script or a KPI names this hierarchy or one of its level attributes; translated "
                       "navigation (CurrentMember, Parent) reads the attribute columns, which a separate level "
                       "column would bypass.")
            if why:
                self.report.add("dimension", obj, "HideMemberIf", "B", "manual",
                                f"HideMemberIf={rule} (ragged hierarchy) not converted: {why}",
                                suggestion="Blank the level where MD hides it (NULL, not an empty string) in a level "
                                           "column and set hideMembers: hideBlankMembers on the hierarchy.")
                continue
            expr = src.select[col.sql]
            if self.RAGGED[rule] == "name":
                level_expr = "NULLIF(" + expr + ", '')"
            else:
                level_expr = f"CASE WHEN {expr} = {src.select[parent.sql]} THEN NULL ELSE {expr} END"
            lc = t.add_column(Column(f"{h['name']} - {lv['name']} Level", "string", hidden=True,
                                     description=f"Level of '{h['name']}': {col.name}, blank where MD hides the "
                                                 f"member (HideMemberIf={rule})."))
            lc.sql = src.add(lc.name, level_expr)
            hier.levels[i] = (hier.levels[i][0], lc.name)
            self.ragged_copies.append((t, lc, col, obj))
            mapped.append((obj, rule))
        if not mapped:
            return
        hier.hide_members = "hideBlankMembers"
        for obj, rule in mapped:
            notes = ["hideMembers is a hierarchy property: it hides blank members on every level of the "
                     "hierarchy, also on levels without HideMemberIf, which MD shows."]
            if rule == "OnlyChildWithParentName":
                notes.append("MD hides the member only when it is the only child of its parent: a member named like "
                             "its parent that has siblings is hidden in Tabular but shown in MD.")
            if rule == "OnlyChildWithNoName":
                notes.append("MD hides an unnamed member only when it is the only child of its parent: an unnamed "
                             "member with siblings is hidden in Tabular but shown in MD.")
            if self.RAGGED[rule] == "parent":
                notes.append("The level column is blank where the name equals the parent name (SQL comparison, "
                             "collation of the source; MD compares the formatted member names). A NULL name is "
                             "hidden too.")
            else:
                notes.append("Empty names become NULL in the level column (Tabular hides NULL, not an empty string).")
            notes.append("Power BI ignores hideBlankMembers in the hierarchy slicer over a live connection to "
                         "Analysis Services (learn.microsoft.com/power-bi/create-reports/"
                         "power-bi-slicer-hierarchy-multiple-fields); check the client you use.")
            self.report.add("dimension", obj, "HideMemberIf", "B", "review",
                            f"HideMemberIf={rule} -> hidden level column + hideMembers: hideBlankMembers. "
                            + " ".join(notes))

    def cube_names_hierarchy(self, dim, h):
        """Conservative: the MDX script, KPIs or actions of any cube name `[<cube dimension>].[<hierarchy>]` or
        `[<cube dimension>].[<attribute of a ragged level>]` (comments and strings included)."""
        import json
        attrs = {a["id"]: a["name"] for a in dim["attributes"]}
        # only the ragged levels get a new column; the other levels keep their attribute columns
        parts = [h["name"]] + [attrs.get(lv["source_attribute"], "") for lv in h["levels"]
                               if lv.get("hide_member_if") not in (None, "", "Never")]
        for c in self.ir["cubes"]:
            text = json.dumps([c.get("mdx_script") or "", c.get("kpis") or [], c.get("actions") or []],
                              ensure_ascii=False).lower().replace(" ", "")
            names = {cd.get("name") for cd in c.get("dimensions", []) if cd.get("dimension_id") == dim["id"]}
            names.add(dim.get("name"))
            for cn in filter(None, names):
                for part in filter(None, parts):
                    token = ("[" + cn.replace("]", "]]") + "].[" + part.replace("]", "]]") + "]").lower()
                    if token.replace(" ", "") in text:
                        return True
        return False

    def sort_ragged_levels(self):
        """A blanked level column sorts like its attribute column: MIN of the same sort base per level value,
        so the one blank member gets one sort value (sortByColumn stays valid)."""
        for t, lc, col, obj in self.ragged_copies:
            if not col.sort_by:
                continue
            sc = t.columns.get(col.sort_by)
            base = getattr(sc, "sort_base", None) if sc else None
            if base is None and sc is not None and sc.sql in t.source.select:
                base = sc.sql
            if base is None:
                self.report.add("dimension", obj, "HideMemberIf", "B", "review",
                                f"Level column {lc.name} is sorted by name: the sort column of {col.name} "
                                "could not be reused.")
                continue
            lsc = t.add_column(Column(f"{lc.name} Sort", sc.datatype, hidden=True))
            lsc.sql = t.source.add_outer(lsc.name, f"MIN(q.{sql_ident(base)}) OVER (PARTITION BY q.{sql_ident(lc.sql)})")
            lc.sort_by = lsc.name
            self.pending_sort_checks.append((t.name, lc.name, lsc.name))

    def build_parent_child(self, dim, t, src, key_attr, p):
        key_di = key_attr["key_columns"][0]
        par_di = p["key_columns"][0]
        kb, pb = key_di["binding"], par_di["binding"]
        if kb.get("table") != pb.get("table"):
            self.report.add("dimension", f"{t.name}[{p['name']}]", "parent-child", "C", "skipped",
                            "Parent attribute bound to a different table than the key.")
            return
        key_col = self.dim_attr_keycols[dim["id"]][key_attr["id"]]
        pk = t.add_column(Column(f"{p['name']} Parent Key", self.item_type(par_di), hidden=True))
        pk.sql = src.add(pk.name, src.col_expr(pb["table"], pb["column"]))
        name_col = self.dim_attr_cols[dim["id"]][key_attr["id"]]
        path = t.add_column(Column(f"{p['name']} Path", "string", hidden=True))
        path.dax = f"PATH({dax_col(t.name, key_col)}, {dax_col(t.name, pk.name)})"
        depth = t.add_column(Column(f"{p['name']} Depth", "int64", hidden=True))
        depth.dax = f"PATHLENGTH({dax_col(t.name, path.name)})"
        numeric = t.columns[key_col].datatype in NUMERIC
        n = int(self.opt["parent_child_depth"])
        tmpl = (p.get("naming_template") or "").split(";")[0].strip()
        levels = []
        for i in range(1, n + 1):
            lname = tmpl.replace("*", f"{i:02d}") if "*" in tmpl else f"{p['name']} Level {i:02d}"
            c = t.add_column(Column(lname, "string"))
            c.dax = (f"VAR k = PATHITEM({dax_col(t.name, path.name)}, {i}, {'INTEGER' if numeric else 'TEXT'})\n"
                     f"VAR nm = LOOKUPVALUE({dax_col(t.name, name_col)}, {dax_col(t.name, key_col)}, k)\n"
                     f"VAR prev = {'BLANK()' if i == 1 else dax_col(t.name, levels[-1][1])}\n"
                     f"RETURN IF(ISBLANK(k), prev, nm)")
            levels.append((lname, c.name))
        self.pc_columns[(t.name, p["name"])] = [pk.name, path.name, depth.name, *(c for _, c in levels)]
        extras = ((p.get("unary_operator_column"), "Unary Operator"),
                  (p.get("custom_rollup_column"), "Custom Rollup")) if self.opt.get("mdx_patterns") else ()
        for di, label in extras:  # used by the account rollup of the mapping layer
            b = (di or {}).get("binding") or {}
            if b.get("kind") == "column" and b.get("table") == kb.get("table"):
                c = t.add_column(Column(f"{p['name']} {label}", "string", hidden=True))
                c.sql = src.add(c.name, src.col_expr(b["table"], b["column"]))
                c.annotations["MD_ParentChild"] = p["name"]
        hn = t.names.get(p["name"])
        t.hierarchies.append(Hierarchy(hn, levels, description="Naturalized MD parent-child hierarchy"))
        self.report.add("dimension", f"{t.name}.{hn}", "parent-child", "B", "converted",
                        f"Naturalized with PATH + {n} level columns (default depth {n}; verify max depth with data: "
                        f"EVALUATE ROW(\"max\", MAX({dax_col(t.name, depth.name)}))). Leaf levels repeat the parent name.",
                        suggestion="Add SQLBI BrowseDepth/RowDepth guard to measures to hide repeated leaves; "
                                   f"MembersWithData={p.get('members_with_data')} (NonLeafDataVisible needs a 'self' child row).")

    # ---------- facts
    def mg_source_table(self, g):
        counts = defaultdict(int)
        for m in g["measures"]:
            b = (m["source"] or {}).get("binding") or {}
            if b.get("table"):
                counts[b["table"]] += 1
        if not counts:
            for p in g["partitions"]:
                if p.get("table"):
                    counts[p["table"]] += 1
        if not counts:
            for md in g["dimensions"]:
                for a in md["attributes"]:
                    if a["type"] == "Granularity":
                        for k in a["key_columns"]:
                            b = k["binding"] or {}
                            if b.get("table"):
                                counts[b["table"]] += 1
        return max(counts, key=counts.get) if counts else None

    @staticmethod
    def partition_signature(g, tid):
        parts = []
        for p in g["partitions"]:
            if p.get("query"):
                parts.append(" ".join(p["query"].split()).lower())
            else:
                parts.append("table:" + (p.get("table") or tid))
        return tuple(sorted(parts)) or ("table:" + tid,)

    def split_writeback_partitions(self):
        """Writeback partitions hold the delta rows MD writes for cell writeback; they are a table of their own, not
        more rows of the fact table. Reading them as ordinary partitions would point them at the fact query and
        double the facts, so they are taken out of the partition list and reported as a gap. The input IR is not
        changed: `self.cube` becomes a copy whose affected measure groups carry the real partitions and the
        writeback ones under `writeback_partitions`."""
        pc_hint = ("Choose a refresh schedule, or DirectQuery / a hybrid table.")
        if self.cube.get("proactive_caching"):
            self.report.add("cube", self.cube["name"], "ProactiveCaching", "C", "manual",
                            "Proactive caching is switched on for the cube; Tabular refreshes on a schedule or via "
                            "DirectQuery, not on source notification.", suggestion=pc_hint)
        groups = []
        for g in self.cube["measure_groups"]:
            wb = [p for p in g["partitions"] if p.get("type") == "Writeback"]
            if wb:
                g = dict(g, partitions=[p for p in g["partitions"] if p.get("type") != "Writeback"],
                         writeback_partitions=wb)
                names = ", ".join(f"'{p['name']}'" for p in wb)
                self.report.add("measure group", g["name"], "Writeback", "C", "manual",
                                f"Writeback partition(s) {names} not converted: Tabular has no writeback, and the "
                                "partition is not part of the fact rows (reading it as a fact partition would "
                                "double the facts). Writes made in the cube are not in the model.",
                                suggestion="Redesign the write path outside the model (SQL table, Fabric warehouse, "
                                           "planning app) and load it into the model by refresh.")
            if g.get("proactive_caching"):
                self.report.add("measure group", g["name"], "ProactiveCaching", "C", "manual",
                                "Proactive caching is switched on for the measure group; Tabular refreshes on a "
                                "schedule or via DirectQuery, not on source notification.", suggestion=pc_hint)
            for p in g["partitions"]:
                if p.get("proactive_caching"):
                    self.report.add("measure group", g["name"], "ProactiveCaching", "C", "manual",
                                    f"Partition '{p['name']}' has proactive caching switched on; Tabular refreshes "
                                    "on a schedule or via DirectQuery, not on source notification.",
                                    suggestion=pc_hint)
            groups.append(g)
        self.cube = dict(self.cube, measure_groups=groups)

    def plan_facts(self):
        self.split_writeback_partitions()
        order = sorted(self.cube["measure_groups"], key=lambda g: -len(g["measures"]))
        for g in order:
            if g.get("is_linked"):
                self.report.add("measure group", g["name"], "linked measure group", "C", "skipped",
                                "Linked measure groups must be rebuilt from their source cube.")
                continue
            tid = self.mg_source_table(g)
            if tid is None or tid not in self.dsv["tables"]:
                self.report.add("measure group", g["name"], "source", "C", "skipped", "Cannot resolve fact table.")
                continue
            sig = self.partition_signature(g, tid)
            key = (tid, sig)
            if key not in self.fact_tables:
                name = g["name"]
                if name in self.tables:
                    name = f"{name} Facts"
                t = Table(name, "fact")
                t.source = SqlSource(self, tid)
                self.tables[t.name] = t
                self.fact_tables[key] = t
                sibling = next((ft for (tid2, sig2), ft in self.fact_tables.items() if tid2 == tid and sig2 != sig), None)
                if sibling is not None:
                    self.report.add("measure group", g["name"], "partition scope differs", "B", "review",
                                    f"Same fact table as '{sibling.name}' but different partition queries, so the MD "
                                    "measure group sees different rows. Kept as a separate table to preserve numbers.",
                                    original="\n".join(f"{p['name']}: {' '.join((p.get('query') or p.get('table') or '')[-120:].split())}"
                                                       for p in g["partitions"]),
                                    suggestion="Confirm whether the difference is intentional; if not, fix the MD "
                                               "partitions (or merge the tables) and re-validate.")
            else:
                self.report.add("measure group", g["name"], "merged", "A", "converted",
                                f"Shares fact table and partitions with '{self.fact_tables[key].name}'; measures merged into it.")
            self.mg_table[g["id"]] = self.fact_tables[key]
            ft = self.fact_tables[key]
            if not ft.source.partitions and g["partitions"]:
                parts = []
                for p in g["partitions"]:
                    if p.get("query"):
                        parts.append((p["name"], p["query"]))
                    elif p.get("table") in (None, tid):
                        parts.append((p["name"], None))
                    else:
                        parts = []
                        self.report.add("measure group", g["name"], "partitions", "B", "review",
                                        f"Partition '{p['name']}' binds another DSV table ({p['table']}); "
                                        "generated a single partition over the measure group table.")
                        break
                ft.source.partitions = parts
                if parts:
                    modes = sorted({p.get("storage_mode") or "Molap" for p in g["partitions"]})
                    self.report.add("measure group", g["name"], "partitions", "A", "converted",
                                    f"{len(parts)} MD partitions ({', '.join(modes)}) -> {len(parts)} Tabular partitions "
                                    "with the same source queries.",
                                    suggestion="Consider incremental refresh policy instead of static yearly partitions.")
            if g["aggregation_designs"]:
                self.report.add("measure group", g["name"], "aggregation designs", "C", "dropped",
                                "MD aggregation designs have no Tabular equivalent (VertiPaq scans).",
                                suggestion="For DirectQuery consider user-defined aggregations.")
            if g.get("storage_mode") and g["storage_mode"] not in ("Molap",):
                self.report.add("measure group", g["name"], "storage mode", "C", "manual",
                                f"StorageMode={g['storage_mode']} (ROLAP/HOLAP) -> decide Import vs DirectQuery.")

    def fact_column(self, table, table_id, column_id, name=None, hidden=True, folder=None):
        """Ensure a fact-table column bound to a DSV column; return its Tabular name."""
        src = table.source
        expr = src.col_expr(table_id, column_id)
        if expr is None:
            return None
        for c in table.columns.values():
            if c.sql and src.select.get(c.sql) == expr and c.hidden == hidden:
                return c.name
        cname = name or self.dsv_output_name(table_id, column_id)
        if cname.lower() in self.measure_name_set():
            cname = f"{cname} Column"  # measure names (user-facing MD names) win
        col = table.add_column(Column(cname, self.dsv_type(table_id, column_id), hidden=hidden, folder=folder))
        col.sql = src.add(col.name, expr)
        return col.name

    def fact_concat_column(self, table, key_cols, name):
        src = table.source
        exprs = []
        for di in key_cols:
            b = di["binding"] or {}
            e = src.col_expr(b.get("table"), b.get("column")) if b.get("kind") == "column" else None
            if e is None:
                return None
            exprs.append(e)
        if len(exprs) == 1:
            b = key_cols[0]["binding"]
            return self.fact_column(table, b["table"], b["column"])
        sql = "CONCAT(" + ", '|', ".join(exprs) + ")"
        for c in table.columns.values():
            if c.sql and src.select.get(c.sql) == sql:
                return c.name
        col = table.add_column(Column(name, "string", hidden=True))
        col.sql = src.add(col.name, sql)
        return col.name

    # ---------- relationships
    def dim_key_column_for(self, dim_id, attr_id, table):
        return self.dim_attr_keycols[dim_id].get(attr_id)

    def plan_relationships(self):
        seen_pairs = defaultdict(list)
        preferred = {}
        for g in self.cube["measure_groups"]:
            ft = self.mg_table.get(g["id"])
            if ft is None:
                continue
            for md in g["dimensions"]:
                cd = self.cube_dims.get(md["cube_dimension"])
                if cd is None:
                    continue
                dim = self.ir["dimensions"].get(cd["dimension_id"])
                if dim is None:
                    continue
                kind = md["type"]
                if kind == "Degenerate":
                    self.add_degenerate_columns(ft, cd, dim, md)
                    continue
                if kind == "DataMining":
                    self.report.add("dimension usage", f"{g['name']} x {cd['name']}", "data mining dimension", "C",
                                    "dropped", "Data mining dimensions are not supported in Tabular.")
                    continue
                dt = self.dim_tables.get(dim["id"])
                if dt is None:
                    continue
                if kind == "Regular":
                    self.regular_relationship(g, ft, cd, dim, dt, md, seen_pairs)
                elif kind == "Reference":
                    self.reference_relationship(g, cd, dim, dt, md)
                elif kind == "ManyToMany":
                    self.many_to_many(g, ft, cd, dim, dt, md)
        # role-playing: choose active relationship per (fact, dim) pair
        for (ft_name, dt_name), rels in seen_pairs.items():
            pref = next((r for r in rels if r.origin == dt_name), rels[0])
            for r in rels:
                r.active = r is pref
            if len(rels) > 1:
                roles = ", ".join(r.origin for r in rels)
                self.report.add("relationship", f"{ft_name} -> {dt_name}", "role-playing dimension", "A", "converted",
                                f"Cube dimensions [{roles}] share one table; active: {pref.origin}; others inactive.",
                                suggestion="Use USERELATIONSHIP in role-specific measures, or duplicate the table per role "
                                           "if users need to slice by several roles simultaneously.")
                self.role_playing.append((ft_name, dt_name, [(r.origin, r) for r in rels]))
        self.deactivate_unused_degenerate_references(seen_pairs)
        self.report_degenerate_references()   # after the roles are decided: the note names only inactive roles

    def add_rel(self, rel):
        for r in self.relationships:
            if (r.from_table, r.from_col, r.to_table, r.to_col) == (rel.from_table, rel.from_col, rel.to_table, rel.to_col):
                return r
        self.relationships.append(rel)
        return rel

    def shifted_above_its_key(self, dim, att, key_column):
        """The key of a Time dimension is a date itself and a measure group joins the dimension at another attribute."""
        if dim["type"] != "Time" or att["usage"] != "Key" or key_column.datatype != "dateTime" or not self.cube:
            return False
        for g in self.cube["measure_groups"]:
            for md in g["dimensions"]:
                cd = self.cube_dims.get(md["cube_dimension"])
                if cd and cd["dimension_id"] == dim["id"]:
                    gran = self.granularity(md)
                    if gran and gran["attribute"] != att["id"]:
                        return True
        return False

    def granularity(self, md):
        gran = [a for a in md["attributes"] if a["type"] == "Granularity"]
        return gran[0] if gran else (md["attributes"][0] if md["attributes"] else None)

    def regular_relationship(self, g, ft, cd, dim, dt, md, seen_pairs):
        gran = self.granularity(md)
        if gran is None:
            self.report.add("dimension usage", f"{g['name']} x {cd['name']}", "granularity", "C", "skipped",
                            "No granularity attribute.")
            return
        att = next((a for a in dim["attributes"] if a["id"] == gran["attribute"]), None)
        if att is None:
            return
        is_key = att["usage"] == "Key"
        if len(gran["key_columns"]) == 1 and is_key:
            b = gran["key_columns"][0]["binding"] or {}
            fcol = self.fact_column(ft, b.get("table"), b.get("column")) if b.get("kind") == "column" else None
            dcol = self.dim_attr_keycols[dim["id"]].get(att["id"])
            if fcol is None or dcol is None:
                self.report.add("dimension usage", f"{g['name']} x {cd['name']}", "binding", "C", "skipped",
                                "Fact or dimension key column could not be resolved.")
                return
            rel = self.add_rel(Relationship(ft.name, fcol, dt.name, dcol, origin=cd["name"]))
        else:
            fcol = self.fact_concat_column(ft, gran["key_columns"], f"{cd['name']} {att['name']} Key")
            dcol = self.dim_attr_keycols[dim["id"]].get(att["id"])
            if fcol is None or dcol is None:
                self.report.add("dimension usage", f"{g['name']} x {cd['name']}", "binding", "C", "skipped",
                                "Non-key granularity binding could not be resolved.")
                return
            rel = self.add_rel(Relationship(ft.name, fcol, dt.name, dcol, many_to_many=True, origin=cd["name"]))
            above, todo = {att["id"]}, [att["id"]]
            by_id = {x["id"]: x for x in dim["attributes"]}
            while todo:
                for r2 in by_id[todo.pop()]["relationships"]:
                    if r2["attribute"] not in above:
                        above.add(r2["attribute"])
                        todo.append(r2["attribute"])
            for x in dim["attributes"]:
                if x["id"] in above:
                    continue
                for c in (self.dim_attr_cols[dim["id"]].get(x["id"]), self.dim_attr_keycols[dim["id"]].get(x["id"])):
                    if c and (dt.name, c) not in self.mg_grain_guards[g["id"]]:
                        self.mg_grain_guards[g["id"]].append((dt.name, c))
            self.report.add("relationship", f"{ft.name} -> {dt.name}", "non-key granularity", "B", "converted",
                            f"Measure group '{g['name']}' joins '{cd['name']}' at attribute '{att['name']}' (not the key). "
                            "Generated a many-to-many relationship on the (concatenated) attribute key.",
                            suggestion="Measures of this table are valid only at or above that grain; hide lower levels "
                                       "with ISINSCOPE/ISFILTERED guards (SQLBI budget pattern).")
        if rel not in seen_pairs[(ft.name, dt.name)]:
            seen_pairs[(ft.name, dt.name)].append(rel)
        self.mg_rels[g["id"]].append(rel)

    def reference_relationship(self, g, cd, dim, dt, md):
        icd = self.cube_dims.get(md.get("intermediate_cube_dimension"))
        if icd is None:
            return
        idim = self.ir["dimensions"].get(icd["dimension_id"])
        it = self.dim_tables.get(icd["dimension_id"])
        gran = self.granularity(md)
        iatt_id = md.get("intermediate_granularity_attribute")
        label = f"{g['name']} x {cd['name']}"
        if idim is None or gran is None:
            self.report.add("dimension usage", label, "reference", "C", "skipped",
                            f"Reference dimension '{cd['name']}' via '{icd['name']}': intermediate dimension or "
                            "granularity attribute not found in the project.")
            return
        iatt = next((a for a in idim["attributes"] if a["id"] == iatt_id), None)
        ratt = next((a for a in dim["attributes"] if a["id"] == gran["attribute"]), None)
        if iatt is None or ratt is None:
            self.report.add("dimension usage", label, "reference", "C", "skipped",
                            f"Reference dimension '{cd['name']}' via '{icd['name']}': attribute "
                            f"'{iatt_id if iatt is None else gran['attribute']}' not found.")
            return
        if it is None:
            # the intermediate is a fact (degenerate) dimension: its attributes are columns of a fact table
            self.degenerate_reference(g, cd, icd, idim, iatt, dim, dt, ratt)
            return
        icol = self.dim_attr_keycols[idim["id"]].get(iatt["id"])
        rcol = self.dim_attr_keycols[dim["id"]].get(ratt["id"])
        if icol is None or rcol is None:
            self.report.add("dimension usage", f"{g['name']} x {cd['name']}", "reference", "C", "skipped",
                            "Reference join columns not available.")
            return
        m2m = ratt["usage"] != "Key"
        rel = self.add_rel(Relationship(it.name, icol, dt.name, rcol, many_to_many=m2m, origin=cd["name"]))
        self.mg_rels[g["id"]].append(rel)
        if md.get("materialization") == "Regular":
            pass
        key = (it.name, dt.name)
        if key not in self.reported_refs:
            self.reported_refs.add(key)
            self.report.add("relationship", f"{it.name} -> {dt.name}", "reference dimension", "A", "converted",
                            f"Reference dimension '{cd['name']}' via '{icd['name']}' became a snowflake relationship.")

    def degenerate_reference(self, g, cd, icd, idim, iatt, dim, dt, ratt):
        """Reference dimension whose intermediate dimension is a degenerate (fact) dimension.

        Found on the LA Crime cube: the bridge measure group reaches 9 dimensions through the degenerate dimension of
        the fact. The generator used to return without a word. Now the join is made from the fact table column that
        holds the intermediate attribute (the same relationship the fact table has anyway), and whether the measure
        group's own table is connected to that fact table is checked once all relationships exist."""
        ift = None
        for g2 in self.cube["measure_groups"]:
            dmd = next((x for x in g2["dimensions"] if x["cube_dimension"] == icd["id"] and x["type"] == "Degenerate"), None)
            if dmd is not None:
                ift = self.mg_table.get(g2["id"])
                if ift is not None:
                    self.add_degenerate_columns(ift, icd, idim, dmd)   # idempotent; order of measure groups is free
                break
        icol = None
        kc = iatt["key_columns"]
        if ift is not None and len(kc) == 1 and (kc[0].get("binding") or {}).get("kind") == "column":
            b = kc[0]["binding"]   # the key column, not the name column that dim_attr_cols may hold
            icol = self.fact_column(ift, b["table"], b["column"])
        rcol = self.dim_attr_keycols[dim["id"]].get(ratt["id"])
        label = f"{g['name']} x {cd['name']}"
        if ift is None or icol is None or rcol is None:
            self.report.add("dimension usage", label, "reference", "C", "skipped",
                            f"Reference dimension '{cd['name']}' via '{icd['name']}': '{icd['name']}' has no table of "
                            "its own and is not a degenerate dimension of a fact, or the key column of the intermediate "
                            "attribute (single column) or of the dimension could not be resolved.")
            return
        rel = self.add_rel(Relationship(ift.name, icol, dt.name, rcol, many_to_many=ratt["usage"] != "Key",
                                        origin=cd["name"]))
        self.mg_rels[g["id"]].append(rel)
        self.degenerate_refs.append((g, cd, icd, ift, dt, rel))

    def deactivate_unused_degenerate_references(self, seen_pairs):
        """A relationship that exists only because a bridge reaches a dimension through the degenerate dimension is new:
        no Regular usage of a fact measure group makes it. MD treats that dimension as unrelated to the fact measure
        group (IgnoreUnrelatedDimensions=true: the total on every member), so an active relationship would filter the
        fact's own measures. It is made inactive; the bridge measures get it through USERELATIONSHIP
        (mg_userelationships; it overrides an active relationship between the same two tables inside the measure).
        Decided here, after all measure groups were read: their order is free.

        Not with --role-playing copy: there the relationship stays active and the unrelated-dimension guard
        (mg_unrelated_reaching) removes its filter from the fact measures. Row-level security does not propagate over a
        relationship that is inactive in the model, even when a measure activates it, so a security filter on such a
        table would be weaker than in MD."""
        if self.opt.get("role_playing") == "copy":
            return
        degenerate = {(g["id"], id(rel)) for g, _cd, _icd, _ift, _dt, rel in self.degenerate_refs}
        elsewhere = {id(r) for rels in seen_pairs.values() for r in rels}
        for gid, rels in self.mg_rels.items():
            elsewhere |= {id(r) for r in rels if (gid, id(r)) not in degenerate}
        for g, cd, icd, ift, dt, rel in self.degenerate_refs:
            if id(rel) in elsewhere or not rel.active or any(x is rel for x in self.degenerate_inactive):
                continue
            rel.active = False
            self.degenerate_inactive.append(rel)

    def userel_plan(self, g):
        """[(relationship, state)] for the inactive relationships measure group `g` needs. State: `use` (activated by
        USERELATIONSHIP), `sibling` (an active relationship between the same tables: left alone, as before; for a
        relationship made inactive by deactivate_unused_degenerate_references only when `g` itself uses that sibling,
        since USERELATIONSHIP would switch it off), `pair` (another role between the same tables is activated)."""
        out, used = [], []
        mine = self.mg_rels.get(g["id"], [])
        for r in mine:
            if r.active or any(x is r for x, _ in out):
                continue
            sibs = [o for o in self.relationships if o is not r and o.active and
                    (o.from_table, o.to_table) == (r.from_table, r.to_table)]
            degenerate = any(x is r for x in self.degenerate_inactive)
            if sibs and (not degenerate or any(o is m for o in sibs for m in mine)):
                out.append((r, "sibling"))
            elif any(x.from_table == r.from_table and x.to_table == r.to_table for x in used):
                out.append((r, "pair"))
            else:
                used.append(r)
                out.append((r, "use"))
        return out

    def report_degenerate_references(self):
        """One item per (measure group, fact table): the reference dimensions reach the measure group through it."""
        groups = {}
        for g, cd, icd, ift, dt, rel in self.degenerate_refs:
            groups.setdefault((g["id"], ift.name), []).append((g, cd, icd, ift, dt, rel))
        for (_gid, _ift_name), items in groups.items():
            g, _, icd, ift = items[0][:4]
            gt = self.mg_table.get(g["id"])
            names = ", ".join(f"'{x[1]['name']}'" for x in items)
            if gt is ift or self.tables_connected(gt, ift):
                role_note = ""
                shared = [x for x in items if not x[5].active and sum(
                    1 for r in self.relationships if (r.from_table, r.to_table) == (x[5].from_table, x[5].to_table)) > 1]
                if shared:
                    role_note = (" " + ", ".join(f"'{x[1]['name']}'" for x in shared)
                                 + " share one table with other roles of the same dimension; Tabular reaches only "
                                   "the active role directly, the other roles need USERELATIONSHIP or "
                                   "a copy of the table per role.")
                inactive = [x for x in items if any(x[5] is r for r in self.degenerate_inactive)]
                if inactive:
                    state = {id(r): st for r, st in self.userel_plan(g)}
                    ok = [x for x in inactive if state.get(id(x[5])) == "use"]
                    role_note += (" Not used by any fact measure group (MD ignores them there), so the relationships of "
                                  + ", ".join(f"'{x[1]['name']}'" for x in inactive)
                                  + " are inactive; the measures of '" + (gt.name if gt else g['name'])
                                  + "' activate " + ("them" if len(ok) == len(inactive) else
                                                     ", ".join(f"'{x[1]['name']}'" for x in ok) or "none of them")
                                  + " with USERELATIONSHIP"
                                  + ("." if len(ok) == len(inactive) else
                                     " (the others cannot be activated together with a role the group uses: see the "
                                     "review items)."))
                    role_note += (" A row-level security filter on one of these tables does not reach the measures "
                                  "(security items).") if self.role_filters_on({x[5].to_table for x in inactive}) else ""
                self.report.add("dimension usage", f"{g['name']} x reference dimensions via {icd['name']}",
                                "reference dimension via fact dimension", "A", "converted",
                                f"{len(items)} reference dimensions ({names}) of '{g['name']}' go through the "
                                f"degenerate dimension '{icd['name']}' of '{ift.name}': served by the relationships "
                                f"'{ift.name}' -> dimension tables, reached from '{gt.name if gt else g['name']}' over "
                                f"its relationship to '{ift.name}'.{role_note}",
                                suggestion="Verify the measure group by each of these dimensions (compare.py does).")
            else:
                self.report.add("dimension usage", f"{g['name']} x reference dimensions via {icd['name']}",
                                "reference dimension via fact dimension", "C", "skipped",
                                f"{len(items)} reference dimensions ({names}) of '{g['name']}' go through the "
                                f"degenerate dimension '{icd['name']}' of '{ift.name}', but the table of "
                                f"'{g['name']}' has no relationship to '{ift.name}': the measures of '{g['name']}' "
                                "cannot be sliced by these dimensions.",
                                suggestion=f"Relate '{g['name']}' to '{ift.name}' on the intermediate key.")

    def tables_connected(self, gt, ift):
        """A filter on a table reached from `ift` gets to `gt`: relationship gt -> ift, or bidirectional."""
        if gt is None or ift is None:
            return False
        return any((r.from_table == gt.name and r.to_table == ift.name) or
                   (r.both and {r.from_table, r.to_table} == {gt.name, ift.name}) for r in self.relationships)

    def many_to_many(self, g, ft, cd, dim, dt, md):
        bridge_mg = next((x for x in self.cube["measure_groups"] if x["id"] == md.get("bridge_measure_group")), None)
        bt = self.mg_table.get(bridge_mg["id"]) if bridge_mg else None
        label = f"{g['name']} x {cd['name']} via {bridge_mg['name'] if bridge_mg else '?'}"
        if bt is None:
            self.report.add("dimension usage", label, "many-to-many", "C", "skipped", "Bridge measure group not converted.")
            return
        my_dims = {x["cube_dimension"]: x for x in g["dimensions"]}
        br_dims = {x["cube_dimension"]: x for x in bridge_mg["dimensions"]}
        shared = [c for c in br_dims if c in my_dims and c != cd["id"] and br_dims[c]["type"] == "Regular"]
        has_expr = any(m.get("measure_expression") for m in g["measures"])
        if len(shared) == 1 and my_dims[shared[0]]["type"] == "Degenerate":
            inter = shared[0]
            bgran = self.granularity(br_dims[inter])
            fgran = self.granularity(my_dims[inter])
            # the bridge may sit above the fact grain (order number vs. order line): both sides must use its attribute
            coarser = bgran["attribute"] != fgran["attribute"]
            fkeys = fgran["key_columns"]
            if coarser:
                inter_dim = self.ir["dimensions"][self.cube_dims[inter]["dimension_id"]]
                fkeys = next((a["key_columns"] for a in inter_dim["attributes"] if a["id"] == bgran["attribute"]), None)
            bcol = self.fact_concat_column(bt, bgran["key_columns"], f"{self.cube_dims[inter]['name']} Key")
            fcol = self.fact_concat_column(ft, fkeys, f"{self.cube_dims[inter]['name']} Key") if fkeys else None
            if bcol and fcol:
                self.add_rel(Relationship(bt.name, bcol, ft.name, fcol, both=True, many_to_many=coarser,
                                          origin=cd["name"]))
                self.report.add("relationship", label, "many-to-many", "B", "converted",
                                f"Bridge '{bt.name}' related to fact '{ft.name}' on the degenerate key "
                                f"'{self.cube_dims[inter]['name']}' with bidirectional filtering.",
                                suggestion="Verify totals: M2M is non-additive across the bridge dimension "
                                           "(same as MD). Consider CROSSFILTER inside measures instead of a "
                                           "bidirectional relationship if ambiguity appears.")
                return
        if has_expr or (cd["name"].lower().find("currency") >= 0):
            self.report.add("dimension usage", label, "currency conversion (M2M + MeasureExpression)", "C", "manual",
                            "MD currency conversion via many-to-many + MeasureExpression.",
                            original=md.get("direct_slice"),
                            suggestion="Implement the SQLBI currency conversion pattern "
                                       "(https://www.daxpatterns.com/currency-conversion/): rate lookup by date and "
                                       "currency with SUMX over dates/currencies; keep Destination Currency as a "
                                       "disconnected slicer table.")
            return
        inter_names = ", ".join(self.cube_dims[c]["name"] for c in shared) or "-"
        self.report.add("dimension usage", label, "many-to-many", "B", "manual",
                        f"Bridge '{bt.name}' shares dimensions [{inter_names}] with '{ft.name}'. Not auto-wired to avoid "
                        "ambiguous paths.",
                        suggestion="SQLBI many-to-many pattern: CALCULATE([measure], CROSSFILTER(bridge[key], dim[key], BOTH)) "
                                   "or a bidirectional bridge->intermediate relationship if no ambiguity arises.")

    def add_degenerate_columns(self, ft, cd, dim, md):
        key = (ft.name, dim["id"])
        if key in self.degenerate_done:
            return
        self.degenerate_done.add(key)
        self.degenerate_facts[dim["id"]].append(ft)
        for att in dim["attributes"]:
            di = att["name_column"] or (att["key_columns"][0] if len(att["key_columns"]) == 1 else None)
            b = (di or {}).get("binding") or {}
            if b.get("kind") != "column":
                continue
            name = self.fact_column(ft, b["table"], b["column"], name=att["name"],
                                    hidden=not att["visible"] or not att["enabled"], folder=cd["name"])
            if name:
                self.dim_attr_cols[dim["id"]].setdefault(att["id"], name)
        self.report.add("dimension usage", f"{ft.name} x {cd['name']}", "fact (degenerate) dimension", "A", "converted",
                        f"Attributes of '{cd['name']}' became columns of '{ft.name}' (display folder '{cd['name']}').")

    # ---------- measures
    def date_ref(self):
        """(table, column) of the date column of the time dimension, for semi-additive measures."""
        if self.date_column:
            return self.date_column
        if not self.time_dim_id:
            return None
        t = self.dim_tables[self.time_dim_id]
        dim = self.ir["dimensions"][self.time_dim_id]
        cands = []
        for att in dim["attributes"]:
            col = self.dim_attr_cols[dim["id"]].get(att["id"])
            kcol = self.dim_attr_keycols[dim["id"]].get(att["id"])
            vcol = self.dim_attr_valuecols[dim["id"]].get(att["id"])
            for c in (col, kcol, vcol):
                if c and t.columns[c].datatype == "dateTime":
                    cands.append((0 if att["usage"] == "Key" else 1 if att["type"] == "Date" else 2, c != vcol, c))
        if cands:
            cands.sort()
            self.date_column = (t.name, cands[0][2])
            if cands[0][0] == 0:
                t.columns[cands[0][2]].is_key = True
        return self.date_column

    def base_measure_expr(self, t, m, g):
        agg = m["aggregate_function"] or "Sum"
        b = (m["source"] or {}).get("binding") or {}
        colref = None
        if b.get("kind") == "column":
            cname = self.fact_column(t, b["table"], b["column"])
            if cname:
                colref = dax_col(t.name, cname)
        if agg == "Count" and (b.get("kind") == "row" or colref is None):
            return f"COUNTROWS({dax_table(t.name)})", "A", None
        if colref is None:
            return None, "C", "Measure source is not a column binding."
        simple = {"Sum": f"SUM({colref})", "Count": f"COUNT({colref})", "Min": f"MIN({colref})",
                  "Max": f"MAX({colref})", "DistinctCount": f"DISTINCTCOUNTNOBLANK({colref})"}
        if agg in simple:
            note = None
            if agg == "DistinctCount":
                note = "MD distinct count: verify NullProcessing (blank handling) matches."
            return simple[agg], "A", note
        dref = self.date_ref()
        if agg in ("LastChild", "FirstChild", "LastNonEmpty", "FirstNonEmpty", "AverageOfChildren") and dref:
            dcol = dax_col(*dref)
            s = f"SUM({colref})"
            expr = {
                "LastChild": f"CALCULATE({s}, LASTDATE({dcol}))",
                "FirstChild": f"CALCULATE({s}, FIRSTDATE({dcol}))",
                "LastNonEmpty": f"CALCULATE({s}, LASTNONBLANK({dcol}, CALCULATE({s})))",
                "FirstNonEmpty": f"CALCULATE({s}, FIRSTNONBLANK({dcol}, CALCULATE({s})))",
                "AverageOfChildren": f"AVERAGEX(VALUES({dcol}), CALCULATE({s}))",
            }[agg]
            return expr, "B", (f"Semi-additive {agg} over {dref[0]}[{dref[1]}] (active date relationship). "
                               "MD evaluates semi-additivity on the time dimension granularity; verify with data.")
        if agg == "ByAccount":
            return f"SUM({colref})", "C", ("ByAccount: aggregation depends on Account type (dimension Type=Accounts). "
                                           "Generated SUM; implement account-type switch (flow vs balance).")
        if agg == "None":
            conds = self.leaf_conditions(g, t)
            if conds:
                cond = " && ".join(f"HASONEVALUE({c})" for c in conds)
                return (f"IF(\n    {cond},\n    SUM({colref})\n)", "B",
                        "AggregateFunction=None: value only when every related dimension is at its granularity "
                        f"({len(conds)} HASONEVALUE checks). Role-playing roles share one table.")
            return f"SUM({colref})", "C", "AggregateFunction=None (values only at leaf grain). Generated SUM; guard with ISINSCOPE."
        return f"SUM({colref})", "C", f"Unsupported aggregate {agg}; generated SUM."

    def leaf_conditions(self, g, t):
        """DAX column refs that must be single-valued for a cell to be at the measure group grain."""
        refs = []
        for r in self.relationships:
            if r.from_table == t.name and not r.both:
                ref = dax_col(r.to_table, r.to_col)
                if ref not in refs:
                    refs.append(ref)
        return refs

    def plan_utility_checks(self, candidates):
        """Data checks for utility-dimension candidates (check_sql.py): member names and members with fact rows."""
        for cd in self.cube["dimensions"]:
            u = candidates.get(cd["name"])
            t = self.dim_tables.get(cd["dimension_id"])
            if not u or t is None:
                continue
            dim = self.ir["dimensions"][cd["dimension_id"]]
            key = next(a for a in dim["attributes"] if a["usage"] == "Key")
            # the SQL is kept here: once confirmed, the dimension becomes a calculation group without a partition
            facts = [[r.from_table, r.from_col, self.tables[r.from_table].source.to_sql()
                      if self.tables[r.from_table].source else None]
                     for r in self.relationships if r.to_table == t.name]
            self.utility_checks.append({"dimension": cd["name"], "table": t.name,
                                        "key_column": self.dim_attr_keycols[dim["id"]].get(key["id"]),
                                        "name_column": self.dim_attr_cols[dim["id"]].get(key["id"]),
                                        "query": t.source.to_sql() if t.source else None, "facts": facts})
            if cd["name"] not in self.utility and cd["name"] not in (self.opt.get("utility_members") or {}):
                self.report.add("dimension", cd["name"], "utility dimension", "B", "review",
                                "Members other than the default are filled by SCOPE assignments: candidate for a "
                                "calculation group. Run check_sql.py (reads the member names and confirms that the "
                                "facts carry only the default member), then convert again with the same --out.")

    def default_member_filters(self):
        """[(db dim id, table, isfiltered ref, DAX filter)] for MD default members (attribute or ALTER CUBE)."""
        if hasattr(self, "_defaults"):
            return self._defaults
        out = []
        specs = []
        for dim in self.ir["dimensions"].values():
            for att in dim["attributes"]:
                if att["default_member"]:
                    specs.append((dim, att, att["default_member"]))
        for s in mdx.parse_script(self.cube.get("mdx_script") or "") if self.cube else []:
            m = re.search(r"Update\s+Dimension\s+\[([^\]]+)\]\.\[([^\]]+)\]\s*,\s*Default_Member\s*=\s*(.+)$",
                          s["text"], re.I | re.S)
            if m:
                cd = next((c for c in self.cube_dims.values() if c["name"] == m.group(1)), None)
                dim = self.ir["dimensions"].get(cd["dimension_id"]) if cd else None
                att = next((a for a in dim["attributes"] if a["name"] == m.group(2)), None) if dim else None
                if att:
                    specs.append((dim, att, m.group(3).strip()))
        utility_ids = {cd["dimension_id"] for cd in (self.cube or {}).get("dimensions", [])
                       if cd["name"] in getattr(self, "utility", {})}
        for dim, att, member in specs:
            t = self.dim_tables.get(dim["id"])
            if t is None or dim["id"] in utility_ids:
                continue  # utility dimensions become calculation groups (mdx_scope)
            km = re.search(r"\.&\[((?:[^\]]|\]\])*)\]\s*$", member)
            nm = re.search(r"\.\[((?:[^\]]|\]\])*)\]\s*$", member)
            flt = None
            if att["usage"] == "Parent" and km:
                path = next((c for c in t.columns if c == f"{att['name']} Path"), None)
                if path:
                    flt = f"PATHCONTAINS({dax_col(t.name, path)}, {km.group(1)})"
            elif km:
                col = self.dim_attr_keycols[dim["id"]].get(att["id"])
                if col:
                    v = km.group(1)
                    lit = v if t.columns[col].datatype in NUMERIC and re.fullmatch(r"-?\d+", v) else '"' + v.replace('"', '""') + '"'
                    flt = f"{dax_col(t.name, col)} = {lit}"
            elif nm:
                col = self.dim_attr_cols[dim["id"]].get(att["id"])
                if col:
                    lit = nm.group(1).replace('"', '""')
                    flt = f'{dax_col(t.name, col)} = "{lit}"'
            if flt:
                out.append((dim["id"], t.name, dax_table(t.name), flt))
                self.report.add("dimension", f"{t.name}[{att['name']}]", "DefaultMember", "B", "converted",
                                "MD default member reproduced in related measures: "
                                f"IF(ISFILTERED({dax_table(t.name)}), <expr>, CALCULATE(<expr>, {flt})).",
                                original=member,
                                suggestion="Consider making it a report-level default filter instead of model logic.")
            else:
                self.report.add("dimension", f"{t.name}[{att['name']}]", "DefaultMember", "C", "manual",
                                "Default member expression not translatable deterministically.", original=member)
        self._defaults = out
        return out

    def mg_userelationships(self, g):
        """USERELATIONSHIP for relationships the measure group needs but that had to be inactive
        (ambiguous paths, or a reference through the degenerate dimension that no fact group uses). Role-playing
        pairs with an active sibling are left alone."""
        out = []
        for r, state in self.userel_plan(g):
            if state == "use":
                out.append(f"USERELATIONSHIP({dax_col(r.from_table, r.from_col)}, {dax_col(r.to_table, r.to_col)})")
            elif (g["id"], r.name) not in self._userel_reported and (
                    state == "pair" or any(x is r for x in self.degenerate_inactive)):
                self._userel_reported.add((g["id"], r.name))
                self.report.add("measure group", g["name"], "inactive relationship not activated", "B", "review",
                                f"'{g['name']}' needs the role '{r.origin}' and another role between "
                                f"'{r.from_table}' and '{r.to_table}', which one DAX measure cannot activate "
                                "together (USERELATIONSHIP switches the active one off); the role that is active "
                                "or activated first is used.",
                                suggestion="Convert with --role-playing copy (one table per role).")
        if out and g["id"] not in self._userel_reported:
            self._userel_reported.add(g["id"])
            why = ("ambiguous paths or not used by a fact measure group"
                   if any(x is r for r, st in self.userel_plan(g) if st == "use" for x in self.degenerate_inactive)
                   else "ambiguous paths")
            self.report.add("measure group", g["name"], "inactive relationship activated in measures", "A", "converted",
                            f"Relationships inactive because of {why} are activated inside this measure group's "
                            "measures: " + "; ".join(out))
        return out

    def mg_default_filters(self, g):
        """Default-member filters for dimensions related to g by a Regular/Reference relationship."""
        related = set()
        for md in g["dimensions"]:
            cd = self.cube_dims.get(md["cube_dimension"])
            if cd and md["type"] in ("Regular", "Reference"):
                related.add(cd["dimension_id"])
        return [d for d in self.default_member_filters() if d[0] in related]

    def mg_unrelated_reaching(self, g):
        """Tables of dimensions that MD treats as unrelated to measure group `g` (IgnoreUnrelatedDimensions=true: the
        dimension is ignored) but whose filter reaches the table of `g` over active relationships in Tabular: one-to-
        many direction or bidirectional (e.g. a date role of the fact reaching the bridge through the fact table).
        Only with --role-playing copy: with one table per role the tables are distinct, so the guard is exact. In the
        default mode the roles share one table that is related, and the output stays as it was."""
        if not self.guard_unrelated:
            return []
        if g["id"] in self._unrelated:
            return self._unrelated[g["id"]]
        gt = self.mg_table.get(g["id"])
        related = set()
        for md in g["dimensions"]:
            cd = self.cube_dims.get(md["cube_dimension"])
            if cd and md["type"] in ("Regular", "Reference", "ManyToMany") and cd["dimension_id"] in self.dim_tables:
                related.add(self.dim_tables[cd["dimension_id"]].name)
        # the relationships as the measures of THIS group see them: active ones, plus what its USERELATIONSHIPs
        # switch on, minus the active ones they switch off (same pair of tables)
        plan = [r for r, st in self.userel_plan(g) if st == "use"]
        edges = defaultdict(set)    # table -> tables its filter reaches
        for r in self.relationships:
            on = (r.active or any(r is x for x in plan)) and not any(
                x is not r and (x.from_table, x.to_table) == (r.from_table, r.to_table) for x in plan)
            if on or any(r is x for x in plan):
                edges[r.to_table].add(r.from_table)
                if r.both:
                    edges[r.from_table].add(r.to_table)
        out = []
        for t in self.dim_tables.values():
            if gt is None or t.name in related or t is gt:
                continue
            seen, todo = {t.name}, [t.name]
            while todo:
                for n in edges[todo.pop()]:
                    if n not in seen:
                        seen.add(n)
                        todo.append(n)
            if gt.name in seen:
                out.append(t.name)
        self._unrelated[g["id"]] = out
        if out:
            self.report.add("measure group", g["name"], "unrelated dimensions reaching the table", "A", "converted",
                            f"IgnoreUnrelatedDimensions=true: MD ignores the cube dimensions "
                            f"[{', '.join(repr(x) for x in out)}] in '{g['name']}', but their filter reaches "
                            f"'{gt.name}' over active relationships. The measures of '{g['name']}' remove the "
                            "filters of these tables (REMOVEFILTERS, on the columns of a table that has relationships "
                            "to other tables, so that the tables behind it keep their filters).")
        return out

    def mg_remove_calls(self, g):
        """REMOVEFILTERS calls of the 'remove' guard: the columns below the granularity (one call), then one call per
        unrelated table. REMOVEFILTERS(table) clears the whole expanded table, i.e. also the tables behind it (a table
        that has relationships to other tables): there only its own columns are removed."""
        below = [dax_col(t, c) for t, c in self.mg_grain_guards.get(g["id"], [])]
        calls = [f"REMOVEFILTERS({', '.join(below)})"] if below else []
        for name in self.mg_unrelated_reaching(g):
            if any(r.from_table == name for r in self.relationships):
                calls.append("REMOVEFILTERS(" + ", ".join(dax_col(name, c) for c in self.tables[name].columns) + ")")
            else:
                calls.append(f"REMOVEFILTERS({dax_table(name)})")
        return calls

    def role_filters_on(self, tables):
        """Does a role of the original filter rows of one of these tables? (roles are planned after the measures, so
        the answer comes from the IR: dimension or cube permissions with a set on an attribute of the table's dimension)"""
        ids = {d for d, t in self.dim_tables.items() if t.name in tables}
        for role_perm in self._permission_dims():
            if role_perm in ids:
                return True
        return False

    def _permission_dims(self):
        """Database dimension ids that have an attribute permission with an allowed or denied set."""
        out = set()
        for dim in self.ir["dimensions"].values():
            for p in dim["permissions"]:
                if any(ap.get("allowed_set") or ap.get("denied_set") for ap in p["attribute_permissions"]):
                    out.add(dim["id"])
        for p in (self.cube or {}).get("permissions", []):
            for dp in p["dimension_permissions"]:
                cd = self.cube_dims.get(dp["cube_dimension"])
                if cd and any(ap.get("allowed_set") or ap.get("denied_set") for ap in dp["attribute_permissions"]):
                    out.add(cd["dimension_id"])
        return out

    def mg_guard(self, g):
        """MD returns empty cells below granularity / for unrelated dimensions when
        IgnoreUnrelatedDimensions=false; returns (kind, [dax refs]) to reproduce it."""
        below = [dax_col(t, c) for t, c in self.mg_grain_guards.get(g["id"], [])]
        if g.get("ignore_unrelated_dimensions", True):
            refs = below + [dax_table(t) for t in self.mg_unrelated_reaching(g)]
            return ("remove", refs) if refs else (None, [])
        related = set()
        for md in g["dimensions"]:
            cd = self.cube_dims.get(md["cube_dimension"])
            if cd and cd["dimension_id"] in self.dim_tables:
                related.add(self.dim_tables[cd["dimension_id"]].name)
        unrelated = [dax_table(t.name) for dim_id, t in self.dim_tables.items() if t.name not in related]
        refs = below + unrelated
        return ("blank", refs) if refs else (None, [])

    def shifted_days(self, g):
        """A time function leaves its period as a filter on the hidden date column (ValueColumn), not on the date the
        blank guard tests: one day is refused there too. Not a period that ends within a member of the granularity: the
        last quarter of a calendar that runs up to today looks the same and has a value in MD."""
        out = []
        for md in g["dimensions"]:
            cd, gran = self.cube_dims.get(md["cube_dimension"]), self.granularity(md)
            dim = self.ir["dimensions"].get(cd["dimension_id"]) if cd else None
            t = self.dim_tables.get(cd["dimension_id"]) if cd else None
            if not dim or t is None or gran is None or dim["type"] != "Time":
                continue
            key = next((a["id"] for a in dim["attributes"] if a["usage"] == "Key"), None)
            date = self.dim_attr_valuecols[dim["id"]].get(key)
            if not date or gran["attribute"] == key or not self.mg_grain_guards.get(g["id"]):
                continue
            date = dax_col(t.name, date)
            out.append(f"(ISFILTERED({date}) && HASONEVALUE({date}))")
            self.report.add("measure group", g["name"], "periods below the granularity under a time function", "B", "review",
                            f"MD is empty below the granularity. The measures are empty there and for one shifted day, but "
                            "a year-to-date on a day, or a shifted month in a measure group by quarter, shows the value "
                            "of the whole period of the granularity.")
        return out

    def measure_name_set(self):
        if not hasattr(self, "_mnames"):
            n = set()
            if self.cube:
                n = {m["name"].lower() for g in self.cube["measure_groups"] for m in g["measures"]}
                n |= {s["name"].lower() for s in mdx.parse_script(self.cube.get("mdx_script") or "")
                      if s["kind"] == "create_member" and s.get("is_measure")}
            self._mnames = n
        return self._mnames

    def plan_measures(self):
        for g in self.cube["measure_groups"]:
            t = self.mg_table.get(g["id"])
            if t is None:
                continue
            guard_kind, guard_refs = self.mg_guard(g)
            n_reach = len(self._unrelated.get(g["id"], [])) if guard_kind == "remove" else 0
            if guard_kind and len(guard_refs) > n_reach:
                self.report.add("measure group", g["name"], "granularity / unrelated dimensions", "A", "converted",
                                f"IgnoreUnrelatedDimensions={g.get('ignore_unrelated_dimensions', True)}: measures "
                                + ("return BLANK() when filtered below grain or by unrelated tables"
                                   if guard_kind == "blank" else "ignore filters below the granularity attribute")
                                + f" ({len(guard_refs) - n_reach} columns/tables).")
            for m in g["measures"]:
                expr, level, note = self.base_measure_expr(t, m, g)
                if expr is None:
                    self.report.add("measure", m["name"], "base measure", level, "skipped", note)
                    continue
                if guard_kind == "blank":
                    cond = " || ".join([f"ISFILTERED({r})" for r in guard_refs] + self.shifted_days(g))
                    expr = f"IF(\n    {cond},\n    BLANK(),\n    {expr}\n)"
                elif guard_kind == "remove":
                    # REMOVEFILTERS takes columns or ONE table: a call per unrelated table
                    calls = self.mg_remove_calls(g)
                    expr = f"CALCULATE(\n    {expr},\n    " + ",\n    ".join(calls) + "\n)"
                userel = self.mg_userelationships(g)
                if userel:
                    expr = f"CALCULATE(\n    {expr},\n    " + ",\n    ".join(userel) + "\n)"
                for dim_id, tname, ref, flt in self.mg_default_filters(g):
                    expr = f"IF(\n    ISFILTERED({ref}),\n    {expr},\n    CALCULATE({expr}, {flt})\n)"
                name = self.model_measure_names.get(m["name"])
                if name.lower() in (c.lower() for c in t.columns):
                    name = self.model_measure_names.get(m["name"] + " ")
                meas = Measure(name, expr, map_format(m["format_string"]),
                               m["display_folder"] or None, hidden=not m["visible"], description=m.get("description"))
                meas.annotations["MD_MeasureGroup"] = g["name"]
                meas.annotations["MD_AggregateFunction"] = m["aggregate_function"]
                t.names.reserve(name)
                t.measures.append(meas)
                self.measure_by_mdname[m["name"]] = (t, meas)
                if note:
                    self.report.add("measure", f"[{name}]", f"aggregate {m['aggregate_function']}", level,
                                    "converted" if level != "C" else "review", note)
                if m.get("measure_expression"):
                    self.report.add("measure", f"[{name}]", "MeasureExpression", "B", "manual",
                                    "MeasureExpression is evaluated at fact-row x related-measure grain in MD; "
                                    "generated plain aggregation.", original=m["measure_expression"],
                                    suggestion="Rewrite as SUMX over the fact rows with the related value "
                                               "(e.g. SUMX(Fact, Fact[Amount] / RELATED(Rate[AverageRate])))."
                                               " For currency, use the currency conversion pattern.")

    # ---------- MDX script
    def translation_context(self):
        names = [m.name for t in self.tables.values() for m in t.measures]
        names += list(self.measure_by_mdname.keys())

        def degenerate_lookup(dim, attr_name):
            """Attribute of a degenerate (fact) dimension: a column of its fact table. A member key such as
            &[Night] compares with that column only when the column holds the key (no separate name column)."""
            ft = self.degenerate_facts[dim["id"]][0]
            att = next((a for a in dim["attributes"] if a["name"].lower() == attr_name.lower()), None)
            col = self.dim_attr_cols.get(dim["id"], {}).get(att["id"]) if att else None
            if col is None or col not in ft.columns or len(att["key_columns"]) != 1:
                return None
            kb = (att["key_columns"][0].get("binding") or {})
            nb = ((att["name_column"] or {}).get("binding") or {})
            if att["name_column"] is not None and nb != kb:
                return None
            return (ft.name, col, ft.columns[col].datatype in NUMERIC, "key")

        def attr_lookup(dim_name, attr_name):
            cd = next((c for c in self.cube_dims.values() if c["name"].lower() == dim_name.lower()), None)
            if cd is None:
                return None
            dim = self.ir["dimensions"].get(cd["dimension_id"])
            t = self.dim_tables.get(cd["dimension_id"])
            if dim is not None and t is None and len(self.degenerate_facts.get(dim["id"], [])) == 1:
                return degenerate_lookup(dim, attr_name)
            if dim is None or t is None or any(x[0] == t.name for x in self.pc_columns):
                return None     # parent-child: what a member clears is another rule, see Translator.around_tree()
            att = next((a for a in dim["attributes"] if a["name"].lower() == attr_name.lower()), None)
            if att is None:
                return None
            kc = self.dim_attr_keycols[dim["id"]].get(att["id"])
            if kc is None:
                return None
            return (t.name, kc, t.columns[kc].datatype in NUMERIC, "key")

        def dim_lookup(dim_name):
            cd = next((c for c in self.cube_dims.values() if c["name"].lower() == dim_name.lower()), None)
            t = self.dim_tables.get(cd["dimension_id"]) if cd else None
            return t.name if t else None

        md = (self.cube.get("default_measure") or "").strip()
        # a dot inside [..] is part of the name; so is a space in a name written without brackets
        parts = [p for p in re.findall(r"\[(?:[^\]]|\]\])*\]|[^.\[\]]+", md) if p.strip()]
        dm = mdx.unbracket(parts[-1]) if parts else None
        return mdx.TranslationContext(names, attr_lookup, dm, dim_lookup)

    def plan_mdx_script(self):
        stmts = mdx.parse_script(self.cube.get("mdx_script") or "")
        calc_props = {cp["reference"]: cp for cp in self.cube["calculation_properties"]}
        # register all calculated measure names first so they can reference each other
        pending = []
        for s in stmts:
            if s["kind"] == "create_member" and s.get("is_measure"):
                pending.append(s)
        ctx = self.translation_context()
        for s in pending:
            ctx.measure_names[s["name"].lower()] = s["name"]
        import mdx_map
        import mdx_scope
        scoped_text = mdx_scope.value_subjects(stmts)
        groups = {g["name"].lower(): {m["name"] for m in g["measures"]} for g in self.cube["measure_groups"]}
        # Measures.Members names none of them and writes all; the calculated ones are not in it, but read them
        every_stored = mdx_map.writes_stored_measures(stmts, dict.fromkeys(self.measure_by_mdname, {}), self.cube.get("name"))
        for mdname, (_, meas) in self.measure_by_mdname.items():   # stored only: calculated ones are added below
            if every_stored(mdname) or mdx.targets_measure(scoped_text, mdname, groups):
                # same doubt as a calculated measure in add_calculated_measure; propagate_review passes it on
                meas.annotations["MD2TAB_Status"] = "review"
                self.report.add("measure", f"[{meas.name}]", "stored measure changed by the script", "B", "review",
                                "A SCOPE/assignment changes the values of this stored measure; the plain aggregation "
                                "does not show that unless the assignment is applied as measure steps.")
        if mdx.targets_unbounded_measures(scoped_text, {n.lower() for n in [*self.measure_by_mdname, *(s["name"] for s in pending)]}):
            self.report.add("mdx", "SCOPE over all measures", "SCOPE", "C", "review",
                            "A SCOPE/assignment targets Measures.Members, AllMembers or Children, or a range of measures. No single "
                            "measure is marked by it and the validation gives no excuse for it: check by hand which "
                            "measures it changes.")
        for s in stmts:
            k = s["kind"]
            if k == "calculate":
                continue
            if k == "create_member" and s.get("is_measure"):
                self.add_calculated_measure(s, ctx, calc_props, scoped_text)
            elif k == "create_member":
                self.report.add("mdx", "[" + "].[".join(s.get("member_path", [])) + "]", "calculated member on non-measure dimension",
                                "C", "manual", "Calculated members on dimensions have no direct Tabular equivalent.",
                                original=s["text"],
                                suggestion="Calculation group item (if it modifies measures) or an extra row in the "
                                           "dimension table with measure logic.")
            elif k == "create_set":
                self.report.add("mdx", s.get("name") or mdx.statement_label(s), "named set", "B" if "DYNAMIC" not in s["text"].upper() else "C",
                                "manual", "Named sets have no model-level equivalent.", original=s["text"],
                                suggestion="Static list -> boolean flag column or a group column; dynamic Top-N -> "
                                           "TOPN-based measure / visual filter; or a field parameter.")
            elif k in ("scope", "assignment", "freeze", "end_scope"):
                if k == "end_scope":
                    continue
                self.report.add("mdx", mdx.statement_label(s), k.upper(), "C", "manual",
                                "SCOPE/assignment changes cube values; must be re-implemented in measure logic "
                                "(calculation group, SWITCH on ISINSCOPE, or ETL).", original=s["text"])
            elif k == "alter_cube":
                self.report.add("mdx", mdx.statement_label(s), "ALTER CUBE", "C", "manual",
                                "ALTER CUBE (default member / current cube changes).", original=s["text"])
            else:
                self.report.add("mdx", mdx.statement_label(s), k, "C", "manual", "Unclassified MDX statement.",
                                original=s["text"])

    def add_calculated_measure(self, s, ctx, calc_props, scoped_text):
        name = s["name"]
        props = s.get("properties", {})
        cp = calc_props.get(f"[Measures].[{name}]") or calc_props.get(f"[Measures].[{name.replace(']', ']]')}]") or {}
        assoc = props.get("ASSOCIATED_MEASURE_GROUP") or cp.get("associated_measure_group")
        home = None
        if assoc:
            g = next((x for x in self.cube["measure_groups"] if x["name"] == assoc or x["id"] == assoc), None)
            home = self.mg_table.get(g["id"]) if g else None
        try:
            dax, used = mdx.translate_expression(s["expression"], ctx)
            status, level, reason = "converted", "A", None
        except mdx.Unsupported as e:
            dax, used = None, e.functions
            status, level, reason = "placeholder", "B", e.reason
        if home is None:
            refs = re.findall(r"\[Measures\]\.\[((?:[^\]]|\]\])+)\]", s["expression"], re.I)
            for r in (x.replace("]]", "]") for x in refs):
                if r in self.measure_by_mdname:
                    home = self.measure_by_mdname[r][0]
                    break
        if home is None:
            home = next((t for t in self.tables.values() if t.kind == "fact"), next(iter(self.tables.values())))
        fmt = props.get("FORMAT_STRING") or cp.get("format_string")
        fmt_expr = None
        if fmt and not re.fullmatch(r"[^\[\]]*", fmt):
            fmt_expr, fmt = fmt, None
        visible = props.get("VISIBLE", cp.get("visible") or "1")
        hidden = str(visible).strip().lower() in ("0", "false") or s.get("hidden")
        folder = props.get("DISPLAY_FOLDER") or cp.get("display_folder")
        mname = self.model_measure_names.get(name)
        if mname.lower() in (c.lower() for c in home.columns):
            mname = self.model_measure_names.get(name + " ")
        meas = Measure(mname, dax if dax else "BLANK()", map_format(fmt), folder, hidden=hidden,
                       description=cp.get("description"))
        meas.annotations["MD_MDX"] = " ".join(s["expression"].split())
        in_scope = mdx.targets_measure(scoped_text, name)
        meas.annotations["MD2TAB_Status"] = "review" if (status == "converted" and in_scope) else status
        home.names.reserve(mname)
        home.measures.append(meas)
        self.measure_by_mdname[name] = (home, meas)
        if status == "converted":
            det = "Translated deterministically."
            if in_scope:
                det += " WARNING: measure is also targeted by SCOPE/assignment statements; values may differ."
                level = "B"
            self.report.add("mdx", f"[{mname}]", "calculated measure", level, "converted" if not in_scope else "review",
                            det, original=s["expression"], suggestion=dax)
        else:
            self.report.add("mdx", f"[{mname}]", "calculated measure", "B", "placeholder",
                            f"Not in deterministic subset ({reason}). Functions: {', '.join(used) or '-'}",
                            original=s["expression"],
                            suggestion="Agent task: translate using docs/feature-mapping.md and skills/md-to-tabular/references/mdx-to-dax-patterns.md.")
        if fmt_expr:
            self.report.add("mdx", f"[{mname}]", "dynamic FORMAT_STRING", "B", "manual",
                            "Format string is an expression.", original=fmt_expr,
                            suggestion="formatStringDefinition with the translated DAX expression.")
        if props.get("NON_EMPTY_BEHAVIOR"):
            meas.annotations["MD_NonEmptyBehavior"] = props["NON_EMPTY_BEHAVIOR"]

    # ---------- KPIs, perspectives, actions
    def plan_kpis(self):
        for k in self.cube["kpis"]:
            self.report.add("kpi", k["name"], "KPI", "B", "manual",
                            "KPI expressions are MDX; convert value/goal/status/trend to DAX and attach a KPI to the value measure.",
                            original=json.dumps({x: k[x] for x in ("value", "goal", "status", "trend") if k.get(x)},
                                                ensure_ascii=False),
                            suggestion="TMDL: measure <value> ... kpi (targetExpression, statusExpression, statusGraphic).")

    def plan_perspectives(self):
        for p in self.cube["perspectives"]:
            members = defaultdict(lambda: {"columns": [], "measures": [], "hierarchies": []})
            for d in p["dimensions"]:
                cd = self.cube_dims.get(d["cube_dimension"])
                if cd is None:
                    continue
                dim_id = cd["dimension_id"]
                t = self.dim_tables.get(dim_id)
                if t is None:
                    continue
                for a in d["attributes"]:
                    c = self.dim_attr_cols[dim_id].get(a)
                    if c and c in t.columns and c not in members[t.name]["columns"]:
                        members[t.name]["columns"].append(c)
                dim = self.ir["dimensions"][dim_id]
                for hid in d["hierarchies"]:
                    h = next((x for x in dim["hierarchies"] if x["id"] == hid), None)
                    if h:
                        th = next((x for x in t.hierarchies if x.name == h["name"]), None)
                        if th and th.name not in members[t.name]["hierarchies"]:
                            members[t.name]["hierarchies"].append(th.name)
            md_measures = {m["id"]: m["name"] for g in self.cube["measure_groups"] for m in g["measures"]}
            for g in p["measure_groups"]:
                for mid in g["measures"]:
                    nm = md_measures.get(mid)
                    if nm in self.measure_by_mdname:
                        t, m = self.measure_by_mdname[nm]
                        members[t.name]["measures"].append(m.name)
            for cname in p["calculations"]:
                tokens = re.findall(r"\[(?:[^\]]|\]\])*\]", cname)   # the name is the last [..], `]` in it is doubled
                nm = mdx.unbracket(tokens[-1] if tokens else cname)
                if nm in self.measure_by_mdname:
                    t, m = self.measure_by_mdname[nm]
                    members[t.name]["measures"].append(m.name)
            self.perspective_defs.append((p["name"], members))
            self.report.add("perspective", p["name"], "perspective", "A", "converted",
                            f"{len(members)} tables; KPIs ({len(p['kpis'])}) and actions ({len(p['actions'])}) not carried.")

    def plan_actions(self):
        import drillthrough
        details = (self.ir.get("drillthrough") or {}).get(self.cube["id"], {})
        known = {a["id"]: drillthrough.facts(self, a, details[a["id"]]) for a in self.cube["actions"]
                 if "DrillThrough" in (a.get("kind") or "") and a["id"] in details}
        for a in self.cube["actions"]:
            kind = (a.get("kind") or "").replace("DrillThroughAction", "Drillthrough")
            if "Drillthrough" in kind and a["id"] in details:
                f = known[a["id"]]
                # an action whose target cannot be read may cover any measure group: a rival of every one
                rivals = [known[b["id"]] for b in self.cube["actions"] if b["id"] in known and (
                    b["id"] == a["id"] or known[b["id"]]["measure_group"] == f["measure_group"]
                    or not drillthrough.named_group(b))]
                why = drillthrough.kept_back(self, a, f, rivals)
                f["written"] = None if why else drillthrough.write(self, a, f)
                f["not_written"] = why
                f["limits"] = drillthrough.limit(self, f)
                lost = [c for c in f["columns"] if "problem" in c]
                text = "Drillthrough action: " + (f"{f['problem']}." if f["problem"] else
                       f"rows of '{f['table']}' behind {len(f['measures'])} measures of '{f['measure_group']}', "
                       f"{len(f['columns'])} columns" + (f", {len(lost)} without a DAX: " + "; ".join(
                           f"{c['name']} ({c['problem']})" for c in lost) if lost else "") + ".")
                text += "".join(f" Note: {n}." for n in f["notes"])
                if f["written"]:
                    text += (f" Written as {f['written']}. The pattern was compared with DRILLTHROUGH on a sample cube, "
                             "not on your data (tools/compare_drillthrough.py).")
                    status, suggestion = "converted", None
                else:
                    text += f" Not written: {why}."
                    status = "manual"
                    suggestion = ("detailRowsDefinition of the measures (compare it with tools/compare_drillthrough.py)"
                                  + (f":\n```dax\n{f['expression']}\n```" if f["expression"] else "."))
                text += f" {f['limits']}" if f["limits"] else ""
                self.report.add("action", a["name"], kind, "B", status, text, original=a.get("condition"),
                                suggestion=suggestion)["drillthrough"] = f
                continue
            lvl = "B" if "Drillthrough" in kind else "C"
            self.report.add("action", a["name"], kind or "action", lvl, "manual",
                            "Actions are not part of the Tabular model (except drillthrough).",
                            original=a.get("expression"),
                            suggestion="Drillthrough -> detailRowsDefinition on measures; URL/report actions -> "
                                       "report-level (Power BI drillthrough pages, URL columns with dataCategory WebUrl).")

    # ---------- security
    def plan_security(self):
        role_names = {r["id"]: r["name"] for r in self.ir["roles"]}
        perms = defaultdict(list)
        if self.ir.get("database"):
            for p in self.ir["database"]["permissions"]:
                perms[p["role"]].append(("database", None, p))
        if self.cube:
            for p in self.cube["permissions"]:
                perms[p["role"]].append(("cube", None, p))
        for dim in self.ir["dimensions"].values():
            for p in dim["permissions"]:
                perms[p["role"]].append(("dimension", dim, p))
        cube_readers = {p["role"] for p in (self.cube or {}).get("permissions", [])
                        if (p.get("read") or "None") != "None"}
        for rid, rname in role_names.items():
            role = {"name": rname, "filters": defaultdict(list), "members": []}
            src_role = next(r for r in self.ir["roles"] if r["id"] == rid)
            role["members"] = src_role["members"]
            db_perms = [p for scope, _, p in perms.get(rid, []) if scope == "database"]
            if any(_is_true(p.get("administer")) for p in db_perms):
                # MD: Administer on the database = full control, dimension and cell security do not apply to it
                role["permission"] = "administrator"
                self.report.add("security", rname, "Administer on the database", "A", "converted",
                                "DatabasePermission Administer=true -> modelPermission administrator. Tabular "
                                "administrators are not restricted by row filters either, so no filters are generated.")
                if role["members"]:
                    self.report.add("security", rname, "role members", "A", "manual",
                                    f"{len(role['members'])} members not scripted (environment-specific): "
                                    + ", ".join(role["members"][:5]))
                self.roles.append(role)
                continue
            can_process = any(_is_true(p.get("process")) for p in db_perms)
            for scope, dim, p in perms.get(rid, []):
                if scope in ("cube", "dimension") and _is_true(p.get("process")):
                    self.report.add("security", rname, f"Process on a {scope} permission", "C", "manual",
                                    f"Process=true on a {scope} permission has no Tabular equivalent (modelPermission "
                                    "is per model, refresh is not per object) and is not carried over.",
                                    suggestion="Give the role Process on the database if it may refresh the whole model.")
                aps = []
                if scope == "dimension":
                    aps = [(dim, ap) for ap in p["attribute_permissions"]]
                elif scope == "cube":
                    for dp in p["dimension_permissions"]:
                        cd = self.cube_dims.get(dp["cube_dimension"])
                        d = self.ir["dimensions"].get(cd["dimension_id"]) if cd else None
                        aps += [(d, ap) for ap in dp["attribute_permissions"]] if d else []
                    if p["cell_permissions"]:
                        role["incomplete"] = True
                        self.report.add("security", rname, "cell security", "C", "manual",
                                        "Cell-level security has no Tabular equivalent.",
                                        original=json.dumps(p["cell_permissions"]),
                                        suggestion="Tabular has no explicit measure security; a measure is secured only indirectly through object-level security on a column or table it references, or by measure-level USERPRINCIPALNAME logic.")
                for d, ap in aps:
                    t = self.dim_tables.get(d["id"])
                    att = next((a for a in d["attributes"] if a["id"] == ap["attribute"]), None)
                    if t is None or att is None:
                        continue
                    if ap.get("default_member"):
                        role["incomplete"] = True
                        self.report.add("security", f"{rname} / {t.name}", "DefaultMember in role", "C", "manual",
                                        "A role-specific default member has no Tabular equivalent: the default of "
                                        "the attribute is not changed for this role.", original=ap["default_member"],
                                        suggestion="Report-level default (slicer / bookmark) or a measure that reads "
                                                   "the intended member.")
                    if not ap.get("allowed_set") and not ap.get("denied_set"):
                        continue  # an attribute listed without sets restricts nothing (not a closed table)
                    expr = self.set_to_dax(t, d, att, ap.get("allowed_set"), ap.get("denied_set"))
                    both = ap.get("allowed_set") and ap.get("denied_set")
                    source = " / ".join(x for x in (ap.get("allowed_set"), ap.get("denied_set")) if x)
                    if expr is None and ap.get("allowed_set") and not ap.get("denied_set"):
                        dyn = self.dynamic_set_to_dax(t, d, att, ap["allowed_set"])
                        if dyn:
                            role["filters"][t.name].append(dyn[0])
                            self.report.add("security", f"{rname} / {t.name}", "dimension data security (dynamic)",
                                            "B", "review", dyn[1], original=source, suggestion=dyn[0])
                            if ap.get("visual_totals") in ("true", "1"):
                                self.report.add("security", f"{rname} / {t.name}", "VisualTotals", "C", "info",
                                                "VisualTotals=true: Tabular RLS always shows visual totals "
                                                "(filtered rows only).")
                            else:
                                self.report.add("security", f"{rname} / {t.name}", "VisualTotals=false", "C", "review",
                                                "MD shows true totals for secured members; Tabular RLS totals include "
                                                "only allowed rows. Behavior change.")
                            continue
                    if expr and both:
                        role["filters"][t.name].append(expr)
                        self.report.add("security", f"{rname} / {t.name}", "AllowedSet and DeniedSet together", "B",
                                        "review", "Both sets on one attribute became allowed minus denied, the "
                                        "narrower reading. Learn describes each set alone, so check against the "
                                        "original role.", original=source, suggestion=expr)
                    elif expr:
                        role["filters"][t.name].append(expr)
                        self.report.add("security", f"{rname} / {t.name}", "dimension data security", "A", "converted",
                                        "Member-list AllowedSet/DeniedSet translated to a row filter.",
                                        original=source, suggestion=expr)
                    else:
                        role["incomplete"] = True
                        role["filters"][t.name].append("FALSE()")
                        self.report.add("security", f"{rname} / {t.name}", "dimension data security", "B", "placeholder",
                                        "Set expression not translatable deterministically; generated FALSE() filter on "
                                        "this table only (no rows). It does NOT close the role: other tables, measures "
                                        "and cells stay unrestricted by the rules that were not converted.", original=source,
                                        suggestion="Translate MDX set to a DAX row filter; USERNAME()-based sets -> "
                                                   "USERPRINCIPALNAME() with a security mapping table.")
                    if ap.get("visual_totals") in ("true", "1"):
                        self.report.add("security", f"{rname} / {t.name}", "VisualTotals", "C", "info",
                                        "VisualTotals=true: Tabular RLS always shows visual totals (filtered rows only).")
                    elif ap.get("allowed_set") or ap.get("denied_set"):
                        self.report.add("security", f"{rname} / {t.name}", "VisualTotals=false", "C", "review",
                                        "MD shows true totals for secured members; Tabular RLS totals include only "
                                        "allowed rows. Behavior change.")
            reads = self.cube is None or rid in cube_readers
            if can_process:
                role["permission"] = "readRefresh" if reads else "refresh"
                self.report.add("security", rname, "Process on the database", "A", "converted",
                                "DatabasePermission Process=true -> modelPermission "
                                + ("readRefresh (reads the cube and may refresh)." if reads
                                   else "refresh (may refresh, reads no data), as the original role has no Read on the cube."))
            elif not reads:
                role["permission"] = "none"   # never more rights than the original: the role exists but reads nothing
            if self.cube is not None and rid not in cube_readers:
                self.report.add("security", rname, "role has no read access to this cube in the original", "C", "review",
                                "The original gives this role no Read permission on the cube (no CubePermission with "
                                "Read Allowed): the engine answers that the cube does not exist. The generated role "
                                f"has modelPermission {role['permission']}, so it reads nothing in this model.",
                                suggestion="Change modelPermission to read only if the access is meant to be widened.")
            if role.get("incomplete"):
                self.report.add("security", rname, "role not equivalent to the original", "C", "review",
                                "Part of this role (cell security, a role default member or a set expression that could not be translated) "
                                "is not enforced in Tabular. Do not deploy the role before the open rules are ported.")
            if role["members"]:
                self.report.add("security", rname, "role members", "A", "manual",
                                f"{len(role['members'])} members not scripted (environment-specific): "
                                + ", ".join(role["members"][:5]))
            self.roles.append(role)
        for rel in getattr(self, "degenerate_inactive", []):   # (tests build a bare Generator)
            if self.role_filters_on({rel.to_table}):
                self.report.add("security", rel.to_table, "row filter on a table behind an inactive relationship", "B",
                                "review",
                                f"'{rel.to_table}' has a row filter in a role, but its relationship to "
                                f"'{rel.from_table}' is inactive (no fact measure group uses it) and only the bridge "
                                "measures activate it with USERELATIONSHIP. Row-level security does not propagate over "
                                "an inactive relationship, so the filter does not restrict these measures.",
                                suggestion="Convert with --role-playing copy (the relationship stays active and the "
                                           "fact measures remove its filter), or secure the fact table directly.")

    # ---- dynamic allowed set: members that have a row in a bridge measure group for the current user
    _NAME = r"(?:\[(?:[^\]]|\]\])+\]|[A-Za-z_][A-Za-z0-9_]*)"

    @staticmethod
    def _squeeze(s):
        """Drops whitespace outside strings and brackets and comments, so that spelling differences do not matter."""
        s = re.sub(r"/\*.*?\*/|//[^\n]*|--[^\n]*", " ", s or "", flags=re.S)
        out, quote, br = [], None, False
        for ch in s:
            if quote:
                out.append(ch)
                quote = None if ch == quote else quote
            elif br:
                out.append(ch)
                br = ch != "]"
            elif ch in "\"'":
                out.append(ch)
                quote = ch
            elif ch == "[":
                out.append(ch)
                br = True
            elif not ch.isspace():
                out.append(ch)
        return "".join(out)

    @staticmethod
    def _unbracket(n):
        return n[1:-1].replace("]]", "]") if n.startswith("[") else n

    def dynamic_set_to_dax(self, t, dim, att, allowed):
        """Row filter for the pattern "members of this attribute that have a row in a bridge measure group for the
        user", or None. Returns (DAX, note). Recognised, whitespace and case insensitive:

            NonEmpty(D.A.Members, (StrToMember("[U].[UA].[" + UserName() + "]"), [Measures].[BridgeCount]))
            Exists(D.A.Members, StrToMember("[U].[UA].[" + UserName() + "]"), "Bridge measure group")

        Anything that is not exactly this (other functions, a calculated measure, a measure that is not a row count,
        a bridge that does not have exactly these two dimensions, related on their key attributes through active
        single-direction relationships) gives None, so the caller keeps its placeholder. The filter is meant never to
        let more through than the original: the user is found by the name column (unique by construction when the name
        is the key; otherwise exactly one member must have the name), the bridge is a plain row count and the
        relationships are the ones the converter built; collation differences between MD and the Tabular model are not
        checked."""
        s = self._squeeze(allowed)
        if s.startswith("{") and s.endswith("}"):
            s = s[1:-1]
        m = self._match_set_pattern(s)
        if m is None:
            return None
        set_dim, set_attr, user_dim, user_attr, measure_name, mg_name = m
        if not self.cube or att["usage"] != "Key":
            return None
        pn = self._unbracket
        if pn(set_attr).lower() != att["name"].lower():
            return None
        target_cd = self._cube_dim_by_name(pn(set_dim))
        user_cd = self._cube_dim_by_name(pn(user_dim))
        if target_cd is None or user_cd is None or target_cd["dimension_id"] != dim["id"]:
            return None
        udim = self.ir["dimensions"].get(user_cd["dimension_id"])
        if udim is None or udim["id"] == dim["id"]:
            return None
        uatt = next((a for a in udim["attributes"] if a["name"].lower() == pn(user_attr).lower()), None)
        if uatt is None or uatt["usage"] != "Key":
            return None
        ut = self.dim_tables.get(udim["id"])
        ucol = self.dim_attr_cols[udim["id"]].get(uatt["id"])
        if ut is None or ucol is None or ut.columns[ucol].datatype != "string":
            return None
        ukey = self.dim_attr_keycols[udim["id"]].get(uatt["id"])
        if ukey is None:
            return None
        # name = key: the name is unique by construction. Name != key: the name can repeat (several members with the
        # same name), and MD then takes ONE of them (measured: the first, i.e. the one with the lowest key in the
        # source; engine behaviour that is not specified), so the filter looks the user up by name, requires exactly
        # one such member and filters the bridge by the key relationship; with duplicates it lets nothing through.
        name_is_key = ukey == ucol
        # the bridge measure group: found by its measure (NonEmpty) or by its name (Exists)
        cands = [g for g in self.cube["measure_groups"]
                 if (mg_name is not None and g["name"].lower() == mg_name.lower())
                 or (measure_name is not None and any(x["name"].lower() == measure_name.lower() for x in g["measures"]))]
        if len(cands) != 1:
            return None
        g = cands[0]
        if len(g["dimensions"]) != 2:
            return None   # other dimensions would bring their default members or relationships into the MD tuple
        if measure_name is not None:   # NonEmpty tests the measure: only a plain row count is the same as "has a row"
            ms = [x for x in g["measures"] if x["name"].lower() == measure_name.lower()]
            if len(ms) != 1 or ms[0]["aggregate_function"] != "Count" or ms[0].get("measure_expression") \
                    or ((ms[0]["source"] or {}).get("binding") or {}).get("kind") != "row":
                return None   # a sum or a count of a nullable column could skip rows that exist in MD
        bt = self.mg_table.get(g["id"])
        if bt is None:
            return None
        for cd, d, tab, a in ((target_cd, dim, t, att), (user_cd, udim, ut, uatt)):
            usage = [md for md in g["dimensions"] if md["cube_dimension"] == cd["id"]]
            if len(usage) != 1 or usage[0]["type"] != "Regular":
                return None
            gran = self.granularity(usage[0])
            if gran is None or gran["attribute"] != a["id"]:
                return None
            keycol = self.dim_attr_keycols[d["id"]].get(a["id"])
            rels = [r for r in self.relationships if r.from_table == bt.name and r.to_table == tab.name]
            if len(rels) != 1:
                return None
            r = rels[0]
            if not r.active or r.both or r.many_to_many or r.to_col != keycol or r.origin != cd["name"]:
                return None
        # a case-sensitive MD collation would not find "Anna" for "anna" while the Tabular comparison does
        if "_cs" in ((self.ir.get("database") or {}).get("collation") or "").lower():
            return None
        fn = self.opt.get("security_user_function") or "USERPRINCIPALNAME()"
        by_name = f"{dax_col(ut.name, ucol)} = u"
        expr = f"CALCULATE(COUNTROWS({dax_table(bt.name)}), {by_name}) > 0"
        if not name_is_key:
            # counted over ALL() as a table function, outside any filter context: neither the secured row (context
            # transition) nor a cross filter through a bidirectional relationship can narrow duplicates down to one
            expr = (f"IF(COUNTROWS(FILTER(ALL({dax_table(ut.name)}), {by_name})) = 1, "
                    f"{expr}, FALSE())")
        # DAX treats BLANK() = "" as true: an empty user name must not match users with an empty or missing name
        expr = f"VAR u = {fn} RETURN IF(LEN(u) = 0, FALSE(), {expr})"
        note = (f"The dynamic allowed set (members with a row in '{g['name']}' for the user) became a row filter that "
                f"looks the user up in {dax_table(bt.name)} through {dax_table(ut.name)}. It is equivalent when the "
                f"values of {dax_col(ut.name, ucol)} have the form that {fn} returns for the signed-in user (MD "
                "UserName() is DOMAIN\\user; USERPRINCIPALNAME() is the UPN, USERNAME() is DOMAIN\\user on an on-premises "
                "engine). If the form differs the role returns no rows. An empty user name matches nobody. Role members are not scripted. "
                "Condition: MD ignores trailing blanks when it compares names (Trimming=Right), the DAX comparison does not "
                "trim; a case-sensitive database collation is not converted.")
        if not name_is_key:
            note += (f" The user attribute '{uatt['name']}' has a key column other than its name column: the user is found "
                     f"by the name ({dax_col(ut.name, ucol)}) and the bridge is filtered through the key relationship. "
                     "Equivalent while the user names are unique. If a name belongs to several members MD takes one "
                     "of them (measured: the one with the lowest key; not a documented rule) and this filter lets "
                     "nothing through instead of guessing. Holds for USERPRINCIPALNAME() and USERNAME() and a case-insensitive collation.")
        return expr, note

    def _cube_dim_by_name(self, name):
        hit = [cd for cd in self.cube_dims.values() if cd["name"].lower() == name.lower()]
        return hit[0] if len(hit) == 1 else None

    def _match_set_pattern(self, s):
        """(set dim, set attr, user dim, user attr, measure or None, measure group or None) of the two patterns."""
        nm = self._NAME
        user = (r"StrToMember\((?P<q>['\"])(?P<prefix>.*?)(?P=q)\+UserName\(\)\+(?P=q)(?P<suffix>.*?)(?P=q)\)")
        mem = rf"(?P<m>\[Measures\]\.{nm}|Measures\.{nm})"
        setref = rf"(?P<d>{nm})\.(?P<a>{nm})\.Members"
        pats = [rf"NonEmpty\({setref},\({user},{mem}\)\)", rf"NonEmpty\({setref},\({mem},{user}\)\)",
                rf"Exists\({setref},{user},(?P<mg>(?P<q2>['\"]).*?(?P=q2))\)"]
        for pat in pats:
            m = re.fullmatch(pat, s, re.I)
            if not m:
                continue
            pm = re.fullmatch(rf"(?P<d>{nm})\.(?P<a>{nm})\.\[", m.group("prefix"))
            if not pm or m.group("suffix") != "]":
                return None
            mname = m.group("m") if "m" in m.groupdict() and m.group("m") else None
            if mname:
                mname = self._unbracket(re.sub(r"^\[?Measures\]?\.", "", mname, flags=re.I))
            mg = m.group("mg")[1:-1] if m.groupdict().get("mg") else None
            return m.group("d"), m.group("a"), pm.group("d"), pm.group("a"), mname, mg
        return None

    def set_to_dax(self, t, dim, att, allowed, denied):
        def members(s):
            if not s:
                return None
            body = s.strip()
            if body.startswith("{") and body.endswith("}"):
                body = body[1:-1]
            vals = []
            for part in mdx.split_top_level(body):
                part = part.strip()
                m = re.fullmatch(r"(?:\[[^\]]+\]\.)*\[([^\]]+)\]\.(?:&\[((?:[^\]]|\]\])*)\]|\[((?:[^\]]|\]\])*)\])", part)
                # a member of another attribute, or the All member, would filter the wrong column or nothing
                caption = (m.group(3) or "").lower() if m else ""
                if (not m or m.group(1).lower() != att["name"].lower() or caption == "all" or caption.startswith("all ")
                        or caption == (dim.get("all_member_name") or "").lower() != ""):
                    return None
                vals.append(("key", m.group(2)) if m.group(2) is not None else ("name", m.group(3)))
            return vals
        exprs = []
        for s, neg in ((allowed, False), (denied, True)):
            if not s:
                continue
            vals = members(s)
            if vals is None:
                return None
            kinds = {k for k, _ in vals}
            if len(kinds) != 1:
                return None
            kind = kinds.pop()
            col = self.dim_attr_keycols[dim["id"]].get(att["id"]) if kind == "key" else self.dim_attr_cols[dim["id"]].get(att["id"])
            if col is None:
                return None
            numeric = t.columns[col].datatype in NUMERIC
            lits = [v if (numeric and re.fullmatch(r"-?\d+(\.\d+)?", v)) else '"' + v.replace('"', '""') + '"'
                    for _, v in vals]
            expr = f"{dax_col(t.name, col)} IN {{{', '.join(lits)}}}"
            exprs.append(f"NOT ({expr})" if neg else expr)
        return " && ".join(f"({e})" for e in exprs) if len(exprs) > 1 else (exprs[0] if exprs else None)

    # ---------- checks & misc
    @staticmethod
    def _filter_edges(rel):
        """Directed filter-propagation edges of a relationship (one side filters many side)."""
        edges = [(rel.to_table, rel.from_table)]
        if rel.both:
            edges.append((rel.from_table, rel.to_table))
        return edges

    @staticmethod
    def _ambiguous(edges):
        """True if some table reaches another table through two different directed simple paths."""
        adj = defaultdict(list)
        for a, b in edges:
            adj[a].append(b)
        for start in list(adj):
            reached = defaultdict(int)

            def dfs(node, visited):
                for nxt in adj.get(node, []):
                    if nxt in visited:
                        continue
                    reached[nxt] += 1
                    if reached[nxt] > 1:
                        return True
                    if dfs(nxt, visited | {nxt}):
                        return True
                return False
            if dfs(start, {start}):
                return True
        return False

    def check_ambiguity(self):
        """Keep relationships active in priority order unless they create ambiguous filter paths."""
        accepted = []
        for r in sorted(self.relationships, key=lambda r: (not r.active, r.both, r.many_to_many)):
            if not r.active:
                continue
            trial = accepted + self._filter_edges(r)
            if self._ambiguous(trial):
                r.active = False
                self.report.add("relationship", f"{r.from_table}[{r.from_col}] -> {r.to_table}[{r.to_col}]",
                                "ambiguous path", "B", "review",
                                "Relationship would create an ambiguous filter path; generated as inactive.",
                                suggestion="Activate in measures via USERELATIONSHIP or redesign (e.g. duplicate dimension).")
            else:
                accepted = trial

    def plan_deferred_sorts(self):
        """Sort columns of attributes ordered by another attribute, once every dimension column exists. Before the MDX
        script: an expression that clears the attribute has to clear its sort column too."""
        for d, t, vis, att in self.deferred_sorts:
            col = (self.dim_attr_keycols if att["order_by"] == "AttributeKey" else self.dim_attr_cols)[d["id"]].get(att["order_by_attribute"])
            if col and col != vis.name:
                sc = t.add_column(Column(f"{vis.name} Sort", t.columns[col].datatype, hidden=True))
                sc.sql = t.source.add_outer(sc.name, f"MIN(q.{sql_ident(t.columns[col].sql)}) "
                                                     f"OVER (PARTITION BY q.{sql_ident(vis.sql)})")
                sc.sort_base = t.columns[col].sql
                vis.sort_by = sc.name
                self.pending_sort_checks.append((t.name, vis.name, sc.name))

    def plan_misc(self):
        for cd in self.cube_dims.values():
            if cd.get("translations"):
                self.translation_counts += cd["translations"]
        if self.translation_counts:
            self.report.add("model", "-", "translations", "B", "manual",
                            f"{self.translation_counts} caption translations found; not generated in v1.",
                            suggestion="Generate cultures/*.tmdl (linguisticMetadata + translations) from IR.")
        self.sort_ragged_levels()
        self.date_ref()
        if self.target == "pbi":
            self.report.add("model", "-", "data source", "A", "info",
                            "Power Query (M) partitions with Server/Database parameters.")
