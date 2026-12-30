"""Check how far the gaps the converter reports are closed in a TMDL folder.

A work item of the conversion report is finished by editing the TMDL, by hand or with an agent. This script is the
acceptance test: it reads the edited TMDL and says, per gap, what is still open,
what is closed, and what was closed in a way that would ship wrong or unverifiable numbers.

    python md2tab/gap_check.py <tmdl folder> --gap placeholder|composite-key|scope|drillthrough|all [--strict] [--json] [--dax]

Exit code 1 when any finding is an `error`; with `--strict` also when a gap is still `open`. Standard library only;
it reads the files the converter writes (tab-indented TMDL), not every TMDL a human could write.

`--gap placeholder`, `--gap scope` and `--gap drillthrough` read `conversion-report.json` beside the TMDL folder (or `--report`): only the
report knows which measures were unfinished, so a missing or unreadable report is an `error`. `--gap scope` also reads
`scope-decisions.json` (the decisions about the SCOPE / ASSIGNMENT / FREEZE statements the converter refused);
`--gap all` skips the scope and the drillthrough gap when the report is missing.
"""
import argparse
import json
import os
import re
import sys

import mdx      # md2tab/mdx.py: the converter's own MDX patterns (Measures.Members and friends)
import mdx_map  # what the converter refuses: THIS on the right side of an assignment

NAME = r"'(?:[^']|'')+'|[^\s=:]+"


def unquote(name):
    name = name.strip()
    if name.startswith("'") and name.endswith("'"):
        return name[1:-1].replace("''", "'")
    return name


def indent(line):
    return len(line) - len(line.lstrip("\t"))


class Obj:
    def __init__(self, kind, name, table):
        self.kind, self.name, self.table = kind, name, table
        self.expr = None          # measure / calculated column expression
        self.detail_rows = None   # measure: detailRowsDefinition, table: defaultDetailRowsDefinition
        self.props = {}           # "sortByColumn": "X", "isHidden": True, ...
        self.annotations = {}
        self.levels = []          # hierarchy: column names of its levels
        self.source = ""          # partition: the source text (query / M)


def parse_table_file(path):
    """table name -> {"columns": {name: Obj}, "measures": {...}, "hierarchies": {...}, "partitions": {...},
    "table": Obj} (`table`: annotations and the default detail rows expression of the table itself)."""
    lines = open(path, encoding="utf-8").read().splitlines()
    table, cur, i = None, None, 0
    out = {"columns": {}, "measures": {}, "hierarchies": {}, "partitions": {}, "table": Obj("table", None, None)}

    def read_expr(start, rest, depth):
        """The expression that starts after `=` on line `start`: same line, a ``` fence, or indented lines."""
        rest = rest.strip()
        if rest.startswith("```"):
            body, j = [], start + 1
            while j < len(lines) and lines[j].strip() != "```":
                body.append(lines[j].strip("\t"))
                j += 1
            return "\n".join(body), j + 1
        if rest:
            return rest, start + 1
        body, j = [], start + 1
        while j < len(lines) and (not lines[j].strip() or indent(lines[j]) > depth + 1):
            body.append(lines[j].strip("\t"))
            j += 1
        return "\n".join(body).strip(), j

    while i < len(lines):
        line = lines[i]
        d, s = indent(line), line.strip()
        m = re.match(rf"table ({NAME})\s*$", line)
        if m:
            table = out["table"].name = out["table"].table = unquote(m.group(1))
            i += 1
            continue
        owner = out["table"] if d == 1 else cur if d == 2 and cur is not None and cur.kind == "measure" else None
        word = "defaultDetailRowsDefinition" if d == 1 else "detailRowsDefinition"
        m = re.match(word + r"\s*=\s*(.*)$", s) if owner is not None else None
        if m:
            owner.detail_rows, i = read_expr(i, m.group(1), d)
            continue
        if d == 1 and s.startswith("annotation "):
            ma = re.match(rf"annotation ({NAME}) = (.*)$", s)
            if ma:
                out["table"].annotations[unquote(ma.group(1))] = ma.group(2).strip()
            cur, i = None, i + 1
            continue
        m = re.match(rf"(column|measure|hierarchy|partition) ({NAME})(?:\s*=\s*(.*))?$", s) if d == 1 else None
        if m:
            kind = m.group(1)
            cur = Obj(kind, unquote(m.group(2)), table)
            bucket = {"column": "columns", "measure": "measures", "hierarchy": "hierarchies",
                      "partition": "partitions"}[kind]
            out[bucket][cur.name] = cur
            if m.group(3) is not None and kind in ("measure", "column"):
                cur.expr, i = read_expr(i, m.group(3), 1)
                continue
            i += 1
            continue
        if cur is not None and d >= 2:
            if cur.kind == "partition":
                cur.source += s + "\n"
                i += 1
                continue
            if cur.kind == "hierarchy":
                mc = re.match(rf"column: ({NAME})$", s)
                if mc:
                    cur.levels.append(unquote(mc.group(1)))
                i += 1
                continue
            if d == 2:
                ma = re.match(r"annotation (\S+) = (.*)$", s)
                if ma:
                    cur.annotations[ma.group(1)] = ma.group(2).strip()
                elif ":" in s:
                    k, v = s.split(":", 1)
                    cur.props[k.strip()] = unquote(v.strip())
                elif s:
                    cur.props[s] = True
            i += 1
            continue
        i += 1
    return table, out


class Model(dict):
    """table name -> content of the table file; `relationships`: [from, to, active, both, many-to-many]."""
    relationships = ()


def read_relationships(tmdl_dir):
    path, out = os.path.join(tmdl_dir, "relationships.tmdl"), []
    if not os.path.exists(path):
        return out
    for block in re.split(r"^relationship ", open(path, encoding="utf-8").read(), flags=re.M)[1:]:
        props = dict(x.strip().split(": ", 1) for x in block.splitlines() if ": " in x and not x.strip().startswith("annotation"))
        out.append([props.get("fromColumn"), props.get("toColumn"), props.get("isActive") != "false",
                    props.get("crossFilteringBehavior") == "bothDirections", props.get("toCardinality") == "many"])
    return out


def read_model(tmdl_dir):
    tdir = os.path.join(tmdl_dir, "tables")
    if not os.path.isdir(tdir):
        raise SystemExit(f"no tables/ folder in {tmdl_dir}")
    model = Model()
    model.relationships = read_relationships(tmdl_dir)
    for fn in sorted(os.listdir(tdir)):
        if fn.endswith(".tmdl"):
            name, content = parse_table_file(os.path.join(tdir, fn))
            content["_text"] = open(os.path.join(tdir, fn), encoding="utf-8").read()
            if name:
                model[name] = content
    return model


# ---- DAX references

def strip_dax(expr):
    """The expression without comments and string literals; also the string literals (names a table expression may
    give new columns, e.g. ADDCOLUMNS(..., "Share", ...) -> [Share])."""
    literals = set()

    def keep(m):    # one left-to-right pass, so a quote inside a comment or "/*" inside a string is not misread
        if m.group(1) is not None:
            literals.add(m.group(1).replace('""', '"'))
            return '""'
        return " "
    def keep_names(m):
        return m.group(0) if m.group(2) is not None else keep(m)
    # quoted table names and [names] are kept as they are (they may hold ", -- or //)
    text = re.sub(r'"((?:[^"]|"")*)"|(\'(?:[^\']|\'\')*\'|\[(?:[^\]]|\]\])*\])|/\*.*?\*/|(?://|--)[^\n]*',
                  keep_names, expr, flags=re.S)
    return text, literals


def dax_refs(expr):
    """[(table or None, name)] for every column/measure reference of a DAX expression."""
    text, _ = strip_dax(expr)
    refs = []
    # a quoted table name without a column is consumed whole: it may hold brackets itself
    for m in re.finditer(r"('(?:[^']|'')+'|\b[A-Za-z_][A-Za-z0-9_]*)?\[((?:[^\]]|\]\])+)\]|'(?:[^']|'')+'", text):
        if m.group(2) is None:
            continue
        t = unquote(m.group(1)) if m.group(1) else None
        refs.append((t, m.group(2).replace("]]", "]")))
    return refs


# ---- findings

def finding(level, gap, obj, text):
    return {"level": level, "gap": gap, "object": obj, "text": text}


VERIFIED = re.compile(r"^(compare|pattern-validation|manual-query|not-run)\b")


def is_blank(expr):
    """Does the body only return BLANK()? Sees through comments, outer parentheses and `VAR x = BLANK() RETURN x`.
    Not a DAX evaluation: IF(FALSE(), 1), 0 * BLANK() or a measure that is always empty are not recognised."""
    text = strip_dax(expr or "")[0].strip()
    m = re.fullmatch(r"VAR\s+(\w+)\s*=(.*?)\bRETURN\b(.*)", text, re.I | re.S)
    if m and re.sub(r"[\s()]", "", m.group(3)).lower() == m.group(1).lower():
        text = m.group(2)
    return bool(re.fullmatch(r"\(*BLANK\(\)\)*", re.sub(r"\s", "", text), re.I))


def verification_problem(ver, annotation="MD2TAB_Verified"):
    """Why an MD2TAB_Verified value does not count as a verification record, or None."""
    if not VERIFIED.match(ver):
        return (f"annotation {annotation} missing or unknown (compare | pattern-validation | manual-query | "
                "not-run: <reason>)")
    if ver.startswith(("not-run", "manual-query")) and len(ver.partition(":")[2].strip()) < 3:
        return f"{annotation} = {ver.partition(':')[0].strip()} needs ': <what>' (the reason or the queries)"
    return None


ORIGINAL_CELL = re.compile(r"^(value|empty|error|not-measured)\s*:\s*(.*)$", re.S)


def original_cell_finding(m):
    """(level, text) when the record of the original cube cells (MD2TAB annotations of the measure) does not let a
    calculated measure close, or None. The checker reads the record, it does not query the cube."""
    record = m.annotations.get("MD2TAB_OriginalCell", "").strip()
    found = ORIGINAL_CELL.match(record)
    if not found:
        return "error", ("annotation MD2TAB_OriginalCell missing or unknown (value | empty | error | not-measured, "
                         "each with ': <cells and what they show>'): look at the original cells first")
    kind, detail = found.group(1), found.group(2).strip()
    if len(detail) < 3:
        return "error", f"MD2TAB_OriginalCell = {kind} needs ': <cells and what they show>'"
    if kind == "error":
        return "error", ("the original cells are errors, so there is no number to match: go back to BLANK() with "
                         "status placeholder and MD2TAB_HandOff (a measure of a scope decision: make the decision a "
                         f"`question`) ({detail})")
    if is_blank(m.expr):
        if kind == "value":
            return "error", "BLANK() is a result only when the original cells are empty, the record says value"
    elif kind == "empty" and not m.annotations.get("MD2TAB_Verified", "").startswith(("compare", "manual-query")):
        return "error", ("the original cells are empty and nothing shows that the DAX is empty there too: use BLANK() "
                         "with MD2TAB_BlankReason, or run both (compare or manual-query)")
    if kind == "not-measured":
        return "open", (f"resolved, but the original cells were not measured ({detail}): the cube may return an "
                        "error there; measure them or hand the measure off as unverified")
    return None


def check_placeholders(model, calculated=None, unfinished=None):
    """Calculated measures the converter left as `BLANK()` placeholders (status `placeholder`) and their resolution
    by an agent (status `agent`). `calculated`: names of the calculated measures of the report; a measure with
    MD_MeasureGroup that is not among them is a stored measure (the scope gap changes those; they never had MDX).
    `unfinished`: {measure: status} of the measures the report lists as placeholder or blocked; only status `agent`
    finishes them, and none of them may be missing in the model."""
    gap, out, unfinished = "placeholder", [], unfinished or {}
    measures = {n: m for t in model.values() for n, m in t["measures"].items()}
    columns = {t: set(c["columns"]) for t, c in model.items()}
    all_columns = set().union(*columns.values()) if columns else set()
    status = {n: m.annotations.get("MD2TAB_Status", "") for n, m in measures.items()}
    resolved = set()
    for name in sorted(set(unfinished) - set(measures)):
        out.append(finding("error", gap, f"[{name}]", f"the report lists it as {unfinished[name]}, but the model has no "
                                                      "measure of that name: deleting or renaming it does not close the "
                                                      "gap; put it back and resolve it or hand it off"))
    for name, m in sorted(measures.items()):
        st, label = status[name], f"{m.table}[{name}]"
        if st == "placeholder":
            why = m.annotations.get("MD2TAB_HandOff", "")     # says why it stays open; it does not close it
            out.append(finding("open", gap, label, "still a placeholder" + (f", handed off: {why}" if why else "") +
                               "; MDX: " + m.annotations.get("MD_MDX", "?")))
            continue
        if st == "blocked":
            # the converter keeps the DAX of a measure that reads a placeholder and marks it blocked (BlockedBy)
            by = [x.strip() for x in m.annotations.get("MD2TAB_BlockedBy", "").split(", ") if x.strip()]
            left = [b for b in by if status.get(b) in ("placeholder", "blocked")]
            if left:
                out.append(finding("open", gap, label, "blocked by " + ", ".join(f"[{b}]" for b in left)))
            else:
                out.append(finding("open", gap, label, "blocked by " + (", ".join(f"[{b}]" for b in by) or "?") +
                                   ", which is resolved now: compare it, then set MD2TAB_Status = agent, "
                                   "MD2TAB_OriginalCell and MD2TAB_Verified (keep its DAX)"))
            continue
        if st != "agent":
            if "MD_MDX" in m.annotations and is_blank(m.expr) \
                    and "MD2TAB_BlankReason" not in m.annotations:
                out.append(finding("error", gap, label, f"BLANK() body with status '{st or 'none'}': a placeholder "
                                                       "must stay `placeholder` or be resolved as `agent`"))
            elif "MD2TAB_OriginalCell" in m.annotations or "MD2TAB_Verified" in m.annotations:
                out.append(finding("error", gap, label, f"status '{st or 'none'}' on a measure that was resolved by "
                                                       "hand: set MD2TAB_Status = agent, so that its records are "
                                                       "checked"))
            elif name in unfinished:
                out.append(finding("error", gap, label, f"status '{st or 'none'}', but the report lists it as "
                                                       f"{unfinished[name]}: set MD2TAB_Status = agent and add "
                                                       "MD2TAB_OriginalCell and MD2TAB_Verified"))
            continue
        stored = "MD_MeasureGroup" in m.annotations and (calculated is None or name not in calculated)
        if not stored:
            resolved.add(name)
        expr = (m.expr or "").strip()
        if "MD_MDX" not in m.annotations and "MD2TAB_BlockedBy" not in m.annotations \
                and not stored:                                 # a stored measure never had MDX (scope gap)
            out.append(finding("error", gap, label, "annotation MD_MDX was removed: keep the original MDX"))
        if "MD2TAB_HandOff" in m.annotations:
            out.append(finding("error", gap, label, "MD2TAB_HandOff on a measure with status agent: either it is "
                                                   "handed off (status placeholder) or resolved"))
        if is_blank(expr) and "MD2TAB_BlankReason" not in m.annotations:
            out.append(finding("error", gap, label, "status agent but the body is still BLANK(); give a DAX body "
                                                   "or annotation MD2TAB_BlankReason"))
        ver = m.annotations.get("MD2TAB_Verified", "")
        problem = verification_problem(ver)
        if problem:
            out.append(finding("error", gap, label, problem))
        elif is_blank(expr) and ver.startswith("not-run") and \
                not m.annotations.get("MD2TAB_OriginalCell", "").startswith("not-measured"):    # that one stays open
            out.append(finding("error", gap, label, "BLANK() is a result only when the original cell was measured as "
                                                   "empty: MD2TAB_Verified must say how, not not-run"))
        _, literals = strip_dax(expr)
        for t, ref in dax_refs(expr):
            if t is not None:
                if t not in model:
                    out.append(finding("error", gap, label, f"unknown table '{t}'"))
                elif ref not in model[t]["columns"] and ref not in model[t]["measures"]:
                    out.append(finding("error", gap, label, f"unknown column or measure '{t}'[{ref}]"))
                elif ref in measures and status.get(ref) in ("placeholder", "blocked"):
                    out.append(finding("error", gap, label, f"reads [{ref}], which is {status[ref]} "
                                                           "(empty or wrong until it is resolved)"))
                continue
            if ref in measures:
                if status.get(ref) in ("placeholder", "blocked"):
                    out.append(finding("error", gap, label, f"reads [{ref}], which is {status[ref]} "
                                                           "(empty or wrong until it is resolved)"))
            elif ref not in all_columns and ref not in literals and not re.fullmatch(r"Value\d*", ref):
                out.append(finding("error", gap, label, f"unknown measure or column [{ref}]"))
        if name in {r for _, r in dax_refs(expr) if r == name}:
            out.append(finding("error", gap, label, "reads itself"))
        # a stored measure is no placeholder; one that was blocked by a placeholder is a dependent like any other
        released = "MD2TAB_BlockedBy" in m.annotations or name in unfinished
        original = None if stored and not released else original_cell_finding(m)
        if original:
            out.append(finding(original[0], gap, label, original[1]))
        if not any(f["object"] == label and f["level"] in ("error", "open") for f in out):
            out.append(finding("closed", gap, label, f"resolved, verified: {ver}"))
    for g in calc_items_reading(model, resolved):
        out.append(finding("info", gap, g[0], "calculation item does not mention " + ", ".join(f"[{r}]" for r in g[1])
                           + ", resolved by the agent: the converter skipped it while it was empty; check the item"))
    return out


def calc_items_reading(model, resolved):
    """Calculation groups of a utility dimension get one ISSELECTEDMEASURE branch per converted calculated measure;
    the converter leaves out placeholders and blocked measures, so a measure resolved later has no branch there."""
    hits = []
    for t, c in model.items():
        text = c.get("_text", "")
        if not resolved or "calculationGroup" not in text or \
                not re.search(r"annotation MD2TAB_Purpose = utility dimension", text):
            continue
        named = {unquote(x).replace("]]", "]") for x in re.findall(r"ISSELECTEDMEASURE\(\s*\[((?:[^\]]|\]\])+)\]",
                                                                    text)}
        missing = sorted(r for r in resolved if r not in named)
        if missing:
            hits.append((f"calculation group {t}", missing))
    return hits


RESOLUTION = re.compile(r"^(hierarchy-only|unique-caption|accepted)\s*(?::\s*(.*))?$")


def is_true(props, key):
    v = props.get(key)
    return v is True or (isinstance(v, str) and v.strip().lower() == "true")


def partition_text(model, table):
    return "".join(p.source for p in model[table]["partitions"].values())


def produced(model, table, source):
    """Does a partition of the table produce this source column (`AS [x]` in SQL, `"x"` in M)?"""
    return bool(re.search(r"\bAS\s+\[" + re.escape(source.replace("]", "]]")) + r"\]|\"" + re.escape(source) + r"\"",
                          partition_text(model, table)))


def composite_key_columns(model):
    """(table, visible column, key column, number of key columns) for every attribute with a composite MD key and a
    name column. Without a name column the converter makes the visible column a concatenation of the keys
    (unique already, no report item), so it is left out."""
    found = []
    for t, c in model.items():
        for name, col in c["columns"].items():
            n = col.annotations.get("MD_CompositeKey")
            m = re.fullmatch(r"(.+) Key(?: \(\d+\))?", name)    # "<attribute> Key", "(2)" when the name was taken
            if not (n and m and m.group(1) in c["columns"]):
                continue
            vis = m.group(1)
            if re.search(r"CONCAT\([^\n]*' - '[^\n]*\)\s+AS\s+\[" + re.escape(vis) + r"\]", partition_text(model, t)):
                continue
            found.append((t, vis, name, n))
    return found


def check_composite_keys(model):
    gap, out = "composite-key", []
    for t, vis, key, n in composite_key_columns(model):
        col, label = model[t]["columns"][vis], f"{t}[{vis}]"
        res = col.annotations.get("MD2TAB_Resolution")
        twins = sorted(c for c in model[t]["columns"] if re.fullmatch(re.escape(vis) + r" \(\d+\)", c))
        if not res:
            out.append(finding("open", gap, label, f"MD key has {n} columns, the visible column groups by name "
                                                   "only; no MD2TAB_Resolution" +
                               (f" (also {', '.join(twins)} in the table: check which one belongs to '{key}')"
                                if twins else "")))
            continue
        m = RESOLUTION.match(res)
        if not m:
            out.append(finding("error", gap, label, f"unknown MD2TAB_Resolution '{res}'"))
            continue
        kind, arg = m.group(1), (m.group(2) or "").strip()
        before = len(out)
        if kind == "hierarchy-only":
            if not is_true(col.props, "isHidden"):
                out.append(finding("error", gap, label, "hierarchy-only but the column is visible"))
            if not any(vis in h.levels for h in model[t]["hierarchies"].values()):
                out.append(finding("error", gap, label, "hierarchy-only but no hierarchy of the table uses it"))
        elif kind == "unique-caption":
            uc = model[t]["columns"].get(unquote(arg)) if arg else None
            if uc is None:
                out.append(finding("error", gap, label, f"unique-caption column '{arg}' not in table '{t}'"))
            else:
                if is_true(uc.props, "isHidden"):
                    out.append(finding("error", gap, label, f"unique-caption column '{uc.name}' is hidden"))
                sort = uc.props.get("sortByColumn")
                sc = model[t]["columns"].get(sort) if sort else None
                if sc is None:
                    out.append(finding("error", gap, label, f"'{uc.name}' needs sortByColumn on an existing column "
                                                           "(the key order of MD)"))
                for c in (uc, sc):
                    if c is not None and c.expr is None:
                        src = c.props.get("sourceColumn", c.name)
                        if not produced(model, t, src):
                            out.append(finding("error", gap, label, f"no partition of '{t}' produces source column "
                                                                   f"'{src}' (column '{c.name}')"))
                if unquote(uc.annotations.get("MD2TAB_UniqueOf", "")) != key:
                    out.append(finding("error", gap, label, f"'{uc.name}' needs annotation MD2TAB_UniqueOf = {key}"))
        elif kind == "accepted" and len(arg) < 10:
            out.append(finding("error", gap, label, "accepted needs a reason (why merging members by name is right)"))
        if len(out) == before:
            out.append(finding("closed", gap, label, res))
    return out


def dax_uniqueness_query(model):
    """One DAX query that proves every unique-caption column is 1:1 with its MD key on a deployed model:
    keys = captions = key-caption pairs."""
    rows = []
    for t, vis, key, _ in composite_key_columns(model):
        res = model[t]["columns"][vis].annotations.get("MD2TAB_Resolution", "")
        m = RESOLUTION.match(res)
        if not m or m.group(1) != "unique-caption" or not m.group(2):
            continue
        uc = unquote(m.group(2))
        q = "'" + t.replace("'", "''") + "'"
        k, c = f"{q}[{key.replace(']', ']]')}]", f"{q}[{uc.replace(']', ']]')}]"
        label = f"{t}[{vis}]".replace('"', '""')
        rows.append(f'ROW("column", "{label}", "keys", DISTINCTCOUNT({k}), "captions", DISTINCTCOUNT({c}), '
                    f'"pairs", COUNTROWS(SUMMARIZE({q}, {k}, {c})))')
    if not rows:
        return None
    return "EVALUATE\nUNION(\n    " + ",\n    ".join(rows) + "\n)" if len(rows) > 1 else "EVALUATE\n" + rows[0]


# ---- scope: decisions about the SCOPE / ASSIGNMENT / FREEZE statements the converter refused

SCOPE_FEATURES = ("SCOPE", "ASSIGNMENT", "FREEZE")
SCOPE_DECISIONS = ("reproduced", "no-effect", "etl", "accepted-difference", "question")
ALL_MEASURES_ROW = "SCOPE over all measures"
NOT_A_PERSON = {"agent", "ai", "assistant", "llm", "claude", "gpt", "bot", "copilot", "user", "tbd", "tbc", "todo",
                "unknown", "none", "me", "na"}
FILLER = {"the", "a", "an", "of", "by", "to", "be", "and", "is", "was"}
PLAIN_AGGREGATION = re.compile(r"(SUM|AVERAGE|MIN|MAX|COUNT|COUNTA|DISTINCTCOUNT|COUNTROWS)\s*\([^()]*\)", re.I)
CELL_PROPERTY = re.compile(r"(FORMAT_STRING|LANGUAGE|BACK_COLOR|FORE_COLOR|FONT_\w+|NON_EMPTY_BEHAVIOR)\s*\(", re.I)
MEASURE_NAME = re.compile(r"(?:\[Measures\]|\bMeasures)\s*\.\s*\[((?:[^\]]|\]\])+)\]", re.I)


def norm_text(text):
    return " ".join((text or "").split())


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def statement_number(obj):
    m = re.search(r"(?:statement|SCOPE) #(\d+)", obj or "")
    return int(m.group(1)) if m else None


WRITES_CELLS = re.compile(r"IF\b|CREATE\s+(?:\w+\s+)*?CELL\s+CALCULATION\b", re.I)


def scope_items(report):
    """The report items this gap is about: statements of the MDX script refused as class C (status `manual`), and the
    row `SCOPE over all measures` (no statement text). [{"label", "number" (#N or None), "text", "context"}]; `context`
    is the list of enclosing SCOPE texts (outer first), read from the statement numbers of all script rows: the
    statements between two rows are END SCOPEs, one level each."""
    rows = []
    for i in report.get("items", []):
        if i.get("area") == "mdx" and statement_number(i.get("object")) is not None and norm_text(i.get("original")):
            rows.append((statement_number(i["object"]), i))
    stack, prev, ctx = [], None, {}
    for n, i in sorted(rows, key=lambda r: r[0]):
        for _ in range(0 if prev is None else n - prev - 1):
            if stack:
                stack.pop()
        ctx[n] = list(stack)
        if re.match(r"SCOPE\s*\(", norm_text(i["original"]), re.I):
            stack.append(norm_text(i["original"]))
        prev = n
    out = []
    for i in report.get("items", []):
        if i.get("area") != "mdx":
            continue
        if i.get("feature") in SCOPE_FEATURES and i.get("status") == "manual" and norm_text(i.get("original")):
            n = statement_number(i.get("object"))
            out.append({"label": i["object"], "number": n, "text": norm_text(i["original"]),
                        "context": ctx.get(n, []), "numbers": None})
        elif i.get("object") == ALL_MEASURES_ROW and i.get("feature") == "SCOPE" and i.get("status") == "review":
            out.append({"label": ALL_MEASURES_ROW, "number": None, "text": "", "context": [], "all": True})
    known = {n for n, _ in rows}
    by_number = {o["number"]: o for o in out if o["number"] is not None}
    for n, i in rows:                                   # the statements the converter applied: context, not decisions
        if n not in by_number and i.get("feature") in SCOPE_FEATURES and i.get("status") == "superseded":
            by_number[n] = {"label": i["object"], "number": n, "text": norm_text(i["original"]), "context": ctx[n],
                            "converted": True}
    for i in report.get("items", []):                   # which measures those statements changed, written per measure
        name = re.fullmatch(r"\[(.+)\]", str(i.get("object") or ""))
        done = re.search(r"\(statements (#\d+(?:, ?#\d+)*)\)", str(i.get("detail") or ""))
        if i.get("feature") == "SCOPE assignments" and i.get("status") != "manual" and name and done:
            for n in re.findall(r"\d+", done.group(1)):
                if by_number.get(int(n), {}).get("converted"):
                    by_number[int(n)].setdefault("applied_to", set()).add(name.group(1).lower())
        items = re.search(r"\bCalculation items only \(statements (#\d+(?:, ?#\d+)*)\)", str(i.get("detail") or ""))
        if i.get("feature") == "utility dimension" and i.get("status") == "pattern" and items:
            for n in re.findall(r"\d+", items.group(1)):   # they fill another member of the dimension: no measure
                if by_number.get(int(n), {}).get("converted"):
                    by_number[int(n)]["items_only"] = True
    unread = {n for n, i in rows if n not in by_number and        # may write cells, but nothing here reads what it does
              (i.get("feature") in SCOPE_FEATURES or WRITES_CELLS.match(norm_text(i["original"])) or
               i.get("feature") == "other" and top_level(norm_text(i["original"]), "=") is not None)}
    for o in out:
        o["numbers"], o["by_number"], o["unread"] = known, by_number, unread
    return out


def text_field(entry, key, minimum=3):
    v = entry.get(key)
    return isinstance(v, str) and len(v.strip()) >= minimum


def measure_name(ref):
    m = re.fullmatch(r"(.+?)\[(.+)\]", ref.strip())
    return (m.group(2) if m else ref.strip()).replace("]]", "]")


def find_measure(model, ref):
    """(Obj or None) for 'Name' or 'Table[Name]' (the first table that has it)."""
    m = re.fullmatch(r"(.+?)\[(.+)\]", ref.strip())
    table, name = (unquote(m.group(1)), m.group(2).replace("]]", "]")) if m else (None, ref.strip())
    for t, c in model.items():
        if (table is None or t == table) and name in c["measures"]:
            return c["measures"][name]
    return None


def split_top(text):
    """Split at the commas outside brackets, parentheses, braces and quotes."""
    parts, depth, cur, i = [], 0, [], 0
    while i < len(text):
        c = text[i]
        if c == "[":                                    # [name] with ]] as an escaped bracket
            j = i + 1
            while j < len(text) and not (text[j] == "]" and text[j + 1:j + 2] != "]"):
                j += 2 if text[j] == "]" else 1
            cur.append(text[i:j + 1])
            i = j + 1
            continue
        if c in "\"'":
            j = text.find(c, i + 1)
            j = len(text) - 1 if j < 0 else j
            cur.append(text[i:j + 1])
            i = j + 1
            continue
        if c in "({":
            depth += 1
        elif c in ")}":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def top_level(text, stop=None):
    """Indexes of the characters of `text` outside brackets [..], quotes and (), {} groups; with `stop`, the index of
    the first such character equal to `stop` (and not part of <=, >=, <>, !=), else None."""
    depth, i = 0, 0
    while i < len(text):
        c = text[i]
        if c == "[":
            j = i + 1
            while j < len(text) and not (text[j] == "]" and text[j + 1:j + 2] != "]"):
                j += 2 if text[j] == "]" else 1
            i = j + 1
            continue
        if c in "\"'":
            j = text.find(c, i + 1)
            i = (len(text) if j < 0 else j) + 1
            continue
        if c in "({":
            depth += 1
        elif c in ")}":
            depth -= 1
        elif depth == 0 and c == stop and text[i - 1:i] not in "<>!" and text[i + 1:i + 2] != "=":
            return i
        i += 1
    return None


def wrapped(arg):
    """`(...)` or `{...}` whose first bracket closes at the very end: a tuple or a set."""
    if len(arg) < 2 or arg[0] + arg[-1] not in ("()", "{}"):
        return False
    depth = 0
    for i, c in enumerate(arg):
        if c in "({":
            depth += 1
        elif c in ")}":
            depth -= 1
            if depth == 0 and i < len(arg) - 1:
                return False
    return True


def measures_of_args(text):
    """(names, unsure) of the argument list of a SCOPE / FREEZE / assignment target. An argument is a measure path, or
    a tuple or set of arguments; a measure inside a function call (Filter, IIF, Except, ...) is read, not assigned,
    and an unbounded set (`Measures.Members`, `MeasureGroupMeasures`) names none, so both make the answer `unsure`."""
    names, unsure = set(), False
    for arg in split_top(text):
        if wrapped(arg):
            n, u = measures_of_args(arg[1:-1])
            names |= n
            unsure = unsure or u
            continue
        m = re.fullmatch(MEASURE_NAME.pattern, arg, re.I)
        if m:
            names.add(m.group(1).replace("]]", "]").lower())
        elif MEASURE_NAME.search(arg) or mdx._UNBOUNDED.search(arg) or mdx.measure_group_names(arg) or \
                re.search(r"MeasureGroupMeasures", arg, re.I):
            unsure = True
    return names, unsure


def target_text(text):
    """The argument text of a SCOPE(...) / FREEZE(...) statement, or the left side of an assignment."""
    m = re.match(r"(?:SCOPE|FREEZE)\s*\((.*)\)\s*;?\s*$", text, re.I | re.S)
    if m:
        return m.group(1)
    i = top_level(text, "=")
    return text if i is None else text[:i]


def assigned_measures(item):
    """Names (lower case) of the measures the statement assigns, or None when the text does not say. A SCOPE or FREEZE
    reads its own arguments, `THIS = ...` and cell properties those of the enclosing SCOPEs (nested SCOPEs
    intersect), any other assignment its left side. None (= `cannot tell`, ask for `assigns`) when no measure is named
    or any argument is unsure: `Measures.Members`, `Except(...)`, `MeasureGroupMeasures`, a measure inside a function."""
    text = item["text"]
    if re.match(r"SCOPE\s*\(|FREEZE\s*\(", text, re.I):
        texts = [text]
    elif re.match(r"THIS\s*=|" + CELL_PROPERTY.pattern, text, re.I):
        texts = item["context"]
    else:
        texts = [text]
    sets = []
    for t in texts:
        names, unsure = measures_of_args(target_text(t))
        if unsure:
            return None
        if names:
            sets.append(names)
    if not sets:
        return None
    out = set.intersection(*sets)
    return out or None


GROUP_NAME = r"(?:\"[^\"]*\"|'[^']*')"
MEASURE_SET = re.compile(r"MeasureGroupMeasures\s*\(\s*" + GROUP_NAME + r"(?:\s*,\s*" + GROUP_NAME + r")*\s*\)|" +
                         MEASURE_NAME.pattern + "|" + mdx._UNBOUNDED.pattern + r"(?!\s*\.)", re.I)


def measures_only(arg):
    """True when the SCOPE argument is measures and nothing else: `[Measures].[A]`, `Measures.Members`,
    `MeasureGroupMeasures("group")`, or a set or tuple of them. Which measures those sets hold is another question
    (measures_of_args answers `unsure`, `assigns` of the decision lists them)."""
    rest, n = MEASURE_SET.subn("", arg)
    return n > 0 and not re.sub(r"[\s(){},]", "", rest)


def whole_measures(item):
    """True when the SCOPE (or every enclosing SCOPE) names measures only: the assignment replaces the whole measure,
    which the converter writes without a read of the base (SC04)."""
    if re.match(r"SCOPE\s*\(", item["text"], re.I):
        texts = [item["text"]]
    elif value_assignment(item) and not re.match(r"THIS\s*=", item["text"], re.I):
        texts = item["context"] + [item["text"]]        # its left side narrows the SCOPE, or stands alone
    else:
        texts = item["context"]
    if not texts:
        return False
    for t in texts:
        args = split_top(target_text(t))
        if not args or not all(measures_only(a) for a in args):
            return False
    return True


def chain_names(model, m):
    """The measures a step reaches by name: its own references, followed through `<name> Step n` to the base."""
    seen, todo = set(), [m]
    by_name = {n.lower(): n for n in model[m.table]["measures"]}            # DAX names ignore case
    while todo:
        x = todo.pop()
        for _, ref in dax_refs(x.expr or ""):
            r = by_name.get(ref.lower())
            if r is None or r in seen:
                continue
            seen.add(r)
            if re.fullmatch(re.escape(m.name) + r" Step \d+", r):
                todo.append(model[m.table]["measures"][r])
    return seen


def value_assignment(item):
    return not (re.match(r"SCOPE\s*\(|FREEZE\s*\(", item["text"], re.I) or CELL_PROPERTY.match(item["text"]))


STRING_OR_NAME = re.compile(r"\[(?:[^\]]|\]\])*\]|\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'")     # a [name] may hold quotes


def right_side(text):
    """The right side of an assignment without its string literals, or None (a SCOPE line has none)."""
    i = None if re.match(r"SCOPE\s*\(|FREEZE\s*\(", text, re.I) else top_level(text, "=")
    return None if i is None else STRING_OR_NAME.sub(
        lambda m: m.group(0) if m.group(0)[0] == "[" else "0", text[i + 1:])


def surely_reads_old(item, name):
    """True when the right side names THIS, the current measure or the measure `name` itself (reads_own_value is the
    opposite question: False only when it surely does not read it). THIS is an error cell in MD, not the old value; such a
    statement cannot be `reproduced`, but it must not count as a clean replacement for the statements after it either."""
    text = right_side(item["text"])
    if text is None:
        return False
    if any(m.group(1).replace("]]", "]").lower() == name.lower() for m in MEASURE_NAME.finditer(text)):
        return True
    return bool(re.search(r"\bTHIS\b|(?:\[\]|\bMeasures)\s*\.\s*CurrentMember\b",
                          re.sub(r"\[(?!Measures\])(?:[^\]]|\]\])*\]", "", text, flags=re.I)
                          .replace("[Measures]", "[]"), re.I))


def replaces_whole(item, name):
    """True when the assignment replaces the whole measure `name` and is in the model (applied by the converter, or
    decided `reproduced`)."""
    entry = item.get("entry") or {}
    return value_assignment(item) and whole_measures(item) and \
        name.lower() in (decided_measures(item, entry) or ()) and \
        bool(item.get("converted") or entry.get("decision") == "reproduced")


def replaced_before(item, name):
    """The last earlier assignment that replaces the whole measure `name` (replaces_whole) without a sure read of its
    old value, or None: its step need not read the base, so a later step cannot be asked to reach the base."""
    for n, o in sorted((item.get("by_number") or {}).items(), reverse=True):
        if item["number"] is not None and n < item["number"] and replaces_whole(o, name) and \
                not surely_reads_old(o, name):
            return o
    return None


def reads_measure(model, start, name):
    """True when the measure `start` is `name`, is not in the model, or reads `name` (or its base or a step of it)."""
    by_name = {n.lower(): x for c in model.values() for n, x in c["measures"].items()}
    own = re.compile(re.escape(name) + r"(?: Base| Step \d+)?", re.I)
    seen, todo = set(), [start.lower()]
    while todo:
        n = todo.pop()
        if own.fullmatch(n) or n not in by_name:
            return True
        if n not in seen:
            seen.add(n)
            if is_blank(by_name[n].expr):               # a placeholder: its MDX is not translated yet
                return True
            # a name the model has no measure for is a column here, not an unknown measure
            todo += [r.lower() for _, r in dax_refs(by_name[n].expr or "") if r.lower() in by_name or own.fullmatch(r)]
    return False


def reads_own_value(model, item, name):
    """False only when the right side of the assignment surely does not read the value `name` had before it: numbers,
    strings, NULL, IIF, CASE, Abs, Round and other measures (alone or in a tuple). THIS, the measure itself, a measure
    that reads it, a member without a measure (it means the current measure) or a function not listed here may read
    it, so: True."""
    text = right_side(item["text"])
    if text is None:
        return True
    others = []

    def measure(m):
        others.append(m.group(1).replace("]]", "]"))
        return "@"
    text = MEASURE_NAME.sub(measure, text)
    if any(reads_measure(model, o, name) for o in others):
        return True
    text = re.sub(r"\[(?:[^\]]|\]\])*\]", "[]", text)
    part = r"\s*(?:@|(?:\[\]|[^\W\d]\w*)(?:\s*\.\s*&?\s*(?:\[\]|\w+))+)\s*"           # a measure or a member path
    text = re.sub(r"(?<!\w)(?<!\w\s)\((" + part + r"(?:," + part + r")+)\)",
                  lambda m: "@" if "@" in m.group(1) else m.group(0), text)
    return bool(re.sub(r"\b(?:NULL|IIF|AND|OR|NOT|CASE|WHEN|THEN|ELSE|END|ABS|ROUND)\b|"
                       r"(?<![\w.])(?:\d+\.?\d*|\.\d+)(?:E[+\-]?\d+)?(?![\w.])|[@\s+\-*/^(),;<>=]", "", text, flags=re.I))


def cut_of(model, item, name):
    """The last assignment of the script (before `item`, `item` itself or after it) that replaces the whole measure
    `name` without reading its old value, or None. Nothing in the finished measure can depend on the base then."""
    for _, o in sorted(((item.get("by_number") or {}) or {0: item}).items(), reverse=True):
        if replaces_whole(o, name) and not reads_own_value(model, o, name):
            return o
    return None


def constant_value(text):
    """"0" or "BLANK" for a text that is nothing but a zero, NULL or BLANK() (brackets allowed), else None."""
    bare = re.sub(r"[\s();]", "", text or "").upper()
    return "BLANK" if bare in ("NULL", "BLANK") else "0" if re.fullmatch(r"[+\-]*(?:0+(?:\.0*)?|\.0+)", bare) else None


def assigned_constant(item):
    """constant_value of the right side of an assignment (None for a SCOPE or FREEZE line and any other value)."""
    i = top_level(item["text"], "=") if value_assignment(item) else None
    return None if i is None else constant_value(item["text"][i + 1:])


def is_assigned_constant(m, item, name, cut):
    """True when the whole body of the measure is the 0 or NULL that `cut` (cut_of) assigns to the whole measure, `item`
    is `cut` or comes before it, and no assignment after `cut` that is in the model (or in the loaded data) may change
    `name` again. A FREEZE before `cut` does not hold anything back: MD shows the constant in every measured cell after a
    whole-measure replacement (tools/freeze_probe.py, 2026-12-22; measured shapes and limits in
    docs/freeze-outside-scope.md)."""
    value = assigned_constant(cut) if cut else None
    if value is None or constant_value(strip_dax(m.expr or "")[0]) != value:
        return False
    if item["number"] is None or cut["number"] is None or item["number"] > cut["number"]:
        return item is cut
    if any(n > cut["number"] for n in item.get("unread") or ()):
        return False
    for n, o in (item.get("by_number") or {}).items():
        entry = o.get("entry") or {}
        written = n > cut["number"] and value_assignment(o) and \
            (o.get("converted") or entry.get("decision") in ("reproduced", "etl"))
        if written:
            measures = decided_measures(o, entry)
            if measures is None or name.lower() in measures:
                return False
    return True


def replacing_step_problem(model, m, steps, replaced):
    """What is wrong with the step the chain ends in: it must carry the replacement, so it is not the plain
    aggregation or a copy of the base, and BLANK() or 0 only when the replacing statement assigns NULL or 0."""
    def bare(dax):
        dax = "".join((dax or "").split())
        wrapped_in = re.fullmatch(r"CALCULATE\(([^,]*)\)", dax, re.I)
        return wrapped_in.group(1) if wrapped_in else dax

    base = model[m.table]["measures"].get(f"{m.name} Base")

    def copy_of_base(dax):
        dax, old = ("".join((d or "").split()) for d in (dax, base.expr))
        return dax.upper() in (old.upper(), f"CALCULATE({old})".upper())

    for n in steps:
        x = model[m.table]["measures"][n]
        if any(re.fullmatch(re.escape(m.name) + r" (?:Base|Step \d+)", r, re.I) for _, r in dax_refs(x.expr or "")):
            continue
        expr = strip_dax((x.expr or "").strip())[0].strip()
        what = "the unchanged formula" if base is not None and copy_of_base(x.expr) else \
            "the plain aggregation" if PLAIN_AGGREGATION.fullmatch(bare(expr)) else \
            {"BLANK": "BLANK()", "0": "0"}[constant_value(expr)] if constant_value(expr) not in \
            (None, assigned_constant(replaced)) else None
        if what:
            return f"ends in [{n}], which is {what}: the replacement by {replaced['label']} is not applied"
    return None


def base_problem(model, m, whole=False, replaced=None, cut=None):
    """What is wrong with the layout of the converter: `<name> Base` (the unchanged formula), `<name> Step n` between,
    and the visible measure as the last step (it reads the previous step or the base, qualified or not). A SCOPE that
    names measures only (`whole`) replaces the measure: no read of the base is required there. After such a statement
    (`replaced`, its item) the chain may end in a step instead of the base, and when any statement (`cut`, its item)
    replaces the whole measure without its old value, a read of the base goes around it."""
    base_name = f"{m.name} Base"
    reach = chain_names(model, m)
    steps = [r for r in reach if re.fullmatch(re.escape(m.name) + r" Step \d+", r)]
    if cut and base_name in reach:
        return f"reads [{base_name}], but {cut['label']} replaces the whole measure without reading its old " \
               f"value: use the replacement (or the [{m.name} Step n] that holds it) there instead"
    if not whole and replaced and base_name not in reach:
        if not steps:
            return f"reads no [{m.name} Step n] measure: {replaced['label']} replaces the whole measure before this " \
                   "statement, so put that replacement into a step and read it here"
        problem = replacing_step_problem(model, m, steps, replaced)
        if problem:
            return problem
    elif not whole:
        if base_name not in model[m.table]["measures"]:
            return f"needs the hidden measure [{base_name}] in table {m.table} (the unchanged formula or aggregation)"
        if base_name not in reach:
            return f"does not read [{base_name}] (directly or through its [{m.name} Step n] measures): the statement " \
                   "is applied to nothing"
    text, _ = strip_dax(m.expr or "")
    own = [base_name] + steps
    rest = re.sub("|".join(r"(?:'(?:[^']|'')+'|\w+)?\[" + re.escape(n.replace("]", "]]")) + r"\]" for n in own)
                  + r"|CALCULATE|BLANK|[\s()+,0]", "", text, flags=re.I)
    if not rest:
        return f"only returns [{base_name}] or a step of it (or BLANK()): nothing of the statement is applied"
    return None


def check_reproduced(model, entry, item, label):
    """Errors of a `reproduced` decision: the measures it names must carry the work, as an agent resolution."""
    if value_assignment(item) and mdx_map.assigns_this(item["text"]):
        return [finding("error", "scope", label, f"cannot be `reproduced`: {mdx_map.THIS_IN_EXPRESSION}. Another value "
                        "is the owner's choice: `question`, or `accepted-difference` when it is accepted in writing")]
    refs = entry.get("measures")
    if not (isinstance(refs, list) and refs and all(isinstance(r, str) and r.strip() for r in refs)):
        return [finding("error", "scope", label, "reproduced needs `measures`: the measures changed in the TMDL")]
    out = []
    want = named = assigned_measures(item)
    if isinstance(entry.get("assigns"), list) and entry["assigns"]:
        given = {measure_name(a).lower() for a in entry["assigns"] if isinstance(a, str)}
        if named and not named <= given and not text_field(entry, "assigns_reason", 10):
            out.append(finding("error", "scope", label, "`assigns` leaves out " + ", ".join(
                f"[{n}]" for n in sorted(named - given)) + ", which the statement names: list it too, or give "
                "`assigns_reason` (why the text is wrong)"))
        want = given
    if want is None:
        out.append(finding("error", "scope", label, "cannot tell which measures the statement assigns (no measure "
                           "named in it or its SCOPE, or an unbounded set, Except(), a function around a measure): "
                           "list them in `assigns`, and in `measures`"))
    else:
        have = {measure_name(r).lower() for r in refs}
        for w in sorted(want - have):
            out.append(finding("error", "scope", label, f"the statement assigns [{w}], which `measures` does not list")
                       )
    if not text_field(entry, "checked", 10):
        out.append(finding("error", "scope", label, "reproduced needs `checked`: which other statements write or read "
                           "these cells (mdx-mapping writes / reads) and why none interferes"))
    for ref in refs:
        m = find_measure(model, ref)
        if m is None:
            out.append(finding("error", "scope", label, f"measure {ref} not found in the model"))
            continue
        who = f"{m.table}[{m.name}]"
        if m.annotations.get("MD2TAB_Status") != "agent":
            out.append(finding("error", "scope", label, f"{who} needs annotation MD2TAB_Status = agent (is "
                                                       f"'{m.annotations.get('MD2TAB_Status', 'none')}')"))
        problem = verification_problem(m.annotations.get("MD2TAB_Verified", ""))
        if problem:
            out.append(finding("error", "scope", label, f"{who}: {problem}"))
        expr = (m.expr or "").strip()
        bare = re.sub(r"[\s()]", "", strip_dax(expr)[0])
        cut = cut_of(model, item, m.name)
        if is_assigned_constant(m, item, m.name, cut):
            pass                                        # `THIS = 0` or `THIS = NULL` for the whole measure: that is it
        elif re.fullmatch(r"BLANK\s*\(\s*\)", expr, re.I) or bare.upper() == "BLANK":
            out.append(finding("error", "scope", label, f"{who} is BLANK(), not a reproduction of the statement"))
        elif constant_value(bare):
            out.append(finding("error", "scope", label, f"{who} is only 0, not a reproduction of the statement"))
        elif PLAIN_AGGREGATION.fullmatch(expr):
            out.append(finding("error", "scope", label, f"{who} is still the plain aggregation, the statement is not "
                                                       "applied to it"))
        else:
            whole = whole_measures(item) and not surely_reads_old(item, m.name)
            if cut and item["number"] is not None and cut["number"] > item["number"]:
                whole = True                            # overwritten later: its step is not read any more
            bp = base_problem(model, m, whole, replaced_before(item, m.name), cut)
            if bp:
                out.append(finding("error", "scope", label, f"{who} {bp}"))
        if item["number"] is not None:
            named = {int(n) for n in re.findall(r"#(\d+)", m.annotations.get("MD2TAB_ScopeStatements", ""))}
            if item["number"] not in named:
                out.append(finding("error", "scope", label, f"{who} needs annotation MD2TAB_ScopeStatements naming "
                                                           f"#{item['number']} (the statements it applies)"))
    return out


def decided_measures(item, entry):
    """The measures a statement assigns (None = cannot tell). The text decides; `assigns` of the decision counts when
    the text does not say, or when `assigns_reason` says why the text is wrong (as in check_reproduced)."""
    text, given = assigned_measures(item), (entry or {}).get("assigns")
    names = {measure_name(a).lower() for a in given if isinstance(a, str) and a.strip()} if isinstance(given, list) else ()
    if item.get("items_only") and not item.get("applied_to"):
        return set()
    if text is None and item.get("converted"):          # it has no decision; the report says where it was applied
        return item.get("applied_to")
    if names and (text is None or text_field(entry, "assigns_reason", 10)):
        return names
    return text


USE_QUERY = "; if no cell changes for another reason, give `query` and `result` instead"


def no_effect_problem(entry, item):
    """A cell property or a SCOPE line may be justified in words; a value assignment or FREEZE needs the query and its
    result, or the later statement (refused or applied by the converter) that overwrites it."""
    if CELL_PROPERTY.match(item["text"]) or re.match(r"SCOPE\s*\(", item["text"], re.I):
        if not text_field(entry, "evidence", 10):
            return "no-effect needs `evidence`: the reason in the script, or the query"
        return None
    if text_field(entry, "query", 10) and text_field(entry, "result", 3):
        return None
    ob = entry.get("overwritten_by")
    if ob is not None:
        n = ob if isinstance(ob, int) and not isinstance(ob, bool) else (
            int(ob.strip()[1:]) if isinstance(ob, str) and re.fullmatch(r"#\d+", ob.strip()) else None)
        if n is None:
            return "`overwritten_by` must be a statement number (e.g. #12)" + USE_QUERY
        other = (item.get("by_number") or {}).get(n)
        if other is None or (item["number"] is not None and n <= item["number"]):
            return f"`overwritten_by` #{n} is not a later SCOPE assignment of the script (refused or converted)" + USE_QUERY
        if not value_assignment(other):
            return f"`overwritten_by` #{n} is not a value assignment" + USE_QUERY
        mine, theirs = decided_measures(item, entry), decided_measures(other, other.get("entry"))
        if mine is not None and not text_field(entry, "assigns_reason", 10):    # a wider own list must be covered too
            mine = mine | {measure_name(a).lower() for a in entry.get("assigns") or [] if isinstance(a, str)}
        if theirs is None and other.get("converted"):       # it has no decision, so nowhere to write `assigns`
            return f"`overwritten_by`: cannot tell which measures the converted statement #{n} assigns: give `query` " \
                   "and `result` instead"
        if mine is None or theirs is None:
            return "`overwritten_by`: cannot tell which measures the two statements assign: list them in `assigns` of " \
                   "their decisions, or give `query` and `result` instead"
        if mine - theirs:
            return f"`overwritten_by` #{n} assigns other measures than this statement (not " + ", ".join(
                f"[{x}]" for x in sorted(mine - theirs)) + ")" + USE_QUERY
        return None
    return ("no-effect on a value assignment needs `query` and `result` (the query that shows no cell changes), or "
            "`overwritten_by` (a later statement that overwrites all its cells and does not read their old value: "
            "neither the measure itself nor [Measures].CurrentMember)")


def person_like(who):
    """A name or a role: not only words of NOT_A_PERSON (`the AI agent`, `user`), no `n/a`, no `to be confirmed`.
    Words are split Unicode-aware, so `Claude Dupont, CFO` or `Na Li` pass."""
    low = who.lower()
    words = [w for w in re.findall(r"\w+", low) if w not in FILLER]
    if not words or "n/a" in low or "to be confirmed" in low or set(words) & {"tbd", "tbc", "todo"}:
        return False
    return not all(w in NOT_A_PERSON for w in words)


def check_decision(model, entry, item):
    label, d = item["label"], entry.get("decision")
    if d not in SCOPE_DECISIONS:
        return [finding("error", "scope", label, f"unknown decision '{d}' (" + " | ".join(SCOPE_DECISIONS) + ")")]
    if d == "reproduced":
        errs = check_reproduced(model, entry, item, label)
        if errs:
            return errs
        ver = {find_measure(model, r).annotations["MD2TAB_Verified"] for r in entry["measures"]}
        return [finding("closed", "scope", label, "reproduced in " + ", ".join(entry["measures"]) +
                        "; verified: " + " / ".join(sorted(ver)))]
    if d == "no-effect":
        problem = no_effect_problem(entry, item)
        if problem:
            return [finding("error", "scope", label, problem)]
        why = entry.get("evidence") or entry.get("result") or f"overwritten by {entry.get('overwritten_by')}"
        return [finding("closed", "scope", label, "no effect: " + str(why).strip())]
    if d == "etl":
        if not (text_field(entry, "load") and text_field(entry, "where")):
            return [finding("error", "scope", label, "etl needs `load` (what must be loaded) and `where` (into "
                                                    "which table or layer)")]
        ver = entry.get("verified")
        if ver is None:
            return [finding("open", "scope", label, f"handed off to ETL, not loaded yet: {entry['load'].strip()} -> "
                                                    f"{entry['where'].strip()}")]
        problem = verification_problem(ver) if isinstance(ver, str) else "`verified` must be text"
        if problem:
            return [finding("error", "scope", label, "etl `verified`: " + problem)]
        if ver.startswith("not-run"):
            return [finding("open", "scope", label, f"handed off to ETL, loaded but not verified ({ver}): "
                                                    f"{entry['load'].strip()} -> {entry['where'].strip()}")]
        return [finding("closed", "scope", label, f"etl: {entry['load'].strip()} -> {entry['where'].strip()}; "
                                                  f"verified: {ver}")]
    if d == "accepted-difference":
        if not text_field(entry, "reason", 10):
            return [finding("error", "scope", label, "accepted-difference needs a `reason` (what differs and why "
                                                    "that is right)")]
        who = entry.get("accepted_by")
        if not (isinstance(who, str) and re.search(r"[^\W\d_]{2}", who)) or not person_like(who):
            return [finding("error", "scope", label, "accepted-difference needs `accepted_by`: the person or role "
                                                    "who accepted it (the agent must not fill it in)")]
        if not text_field(entry, "source", 5):
            return [finding("error", "scope", label, "accepted-difference needs `source`: where the acceptance is "
                                                    "written (a document, a mail, a ticket)")]
        return [finding("closed", "scope", label, f"accepted by {who.strip()} ({entry['source'].strip()}): "
                                                  f"{entry['reason'].strip()}")]
    opts = entry.get("options")                                       # question
    if not text_field(entry, "question", 10) or not (isinstance(opts, list) and len(opts) >= 2 and
                                                     all(isinstance(o, str) and o.strip() for o in opts)):
        return [finding("error", "scope", label, "question needs `question` and at least two `options`")]
    return [finding("open", "scope", label, "handed off to the model owner: " + entry["question"].strip() +
                    " [" + " | ".join(o.strip() for o in opts) + "]")]


def check_all_measures_row(model, entry, item):
    refs = entry.get("measures")
    if not (isinstance(refs, list) and refs and all(isinstance(r, str) and r.strip() for r in refs)):
        return [finding("open", "scope", item["label"], "lists no measures yet: name the measures this SCOPE may "
                                                       "change in `measures`")]
    missing = [r for r in refs if find_measure(model, r) is None]
    if missing:
        return [finding("error", "scope", item["label"], "measure not found in the model: " + ", ".join(missing))]
    return [finding("closed", "scope", item["label"], "may change " + ", ".join(refs) + " (listed by hand)")]


def check_scope(model, report_path, decisions_path):
    gap, out = "scope", []
    try:
        items = scope_items(load_report(report_path))
    except (ValueError, OSError) as ex:
        return [finding("error", gap, os.path.basename(report_path), f"cannot be read: {ex}")]
    if not items:
        return out
    if not os.path.isfile(decisions_path):
        return [finding("open", gap, i["label"], f"no decision: {os.path.basename(decisions_path)} is missing")
                for i in items]
    try:
        data = load_json(decisions_path)
        entries = data.get("decisions") if isinstance(data, dict) else data
        if not (isinstance(entries, list) and all(isinstance(e, dict) for e in entries)):
            raise ValueError('expected {"decisions": [ {...}, ... ]}')
    except (ValueError, OSError) as ex:
        return [finding("error", gap, os.path.basename(decisions_path), f"cannot be read: {ex}")]
    by_text = {}
    for i in items:
        by_text.setdefault(i["text"], []).append(i)
    for e in entries:           # a decision may point at a later statement, so every item knows its entry beforehand
        group = by_text.get(norm_text(e["original"]), []) if isinstance(e.get("original"), str) else []
        hit = group if e.get("statement") is None and len(group) == 1 else \
            [i for i in group if i["number"] is not None and i["number"] == e.get("statement")]
        if hit:
            hit[0].setdefault("entry", e)
    matched = {}                                                        # id(item) -> entry
    for n, e in enumerate(entries, 1):
        if e.get("object") == ALL_MEASURES_ROW and "original" not in e:
            item = next((i for i in items if i.get("all")), None)
            if item is None:
                out.append(finding("error", gap, f"entry {n}", f"stale: the report has no row '{ALL_MEASURES_ROW}'"))
            elif id(item) in matched:
                out.append(finding("error", gap, item["label"], "two decisions for the same row"))
            else:
                matched[id(item)] = e
                out += check_all_measures_row(model, e, item)
            continue
        text = norm_text(e.get("original")) if isinstance(e.get("original"), str) else ""
        tag = f"entry {n} ({text[:40]}{'...' if len(text) > 40 else ''})" if text else f"entry {n}"
        group = by_text.get(text, []) if text else []
        if not group:
            out.append(finding("error", gap, tag, "stale: `original` matches no refused statement of the report"))
            continue
        num = e.get("statement")
        if num is not None:
            if isinstance(num, bool) or not isinstance(num, int):
                out.append(finding("error", gap, tag, "`statement` must be a whole number (the N of statement #N)"))
                continue
            hit = [i for i in group if i["number"] == num]
            if not hit:
                out.append(finding("error", gap, tag, f"stale: no refused statement #{num} with this text"))
                continue
            item = hit[0]
        elif len(group) > 1:
            out.append(finding("error", gap, tag, "the text occurs in " + ", ".join(f"#{i['number']}" for i in group)
                               + ": add `statement` to say which one this decision is for"))
            continue
        else:
            item = group[0]
        if id(item) in matched:
            out.append(finding("error", gap, item["label"], "two decisions for the same statement"))
            continue
        matched[id(item)] = e
        if item["context"]:         # the statement means what its SCOPE makes it mean: a reordered script moves it
            want = " > ".join(item["context"])
            got = norm_text(e.get("scope")) if isinstance(e.get("scope"), str) else ""
            if not got:
                out.append(finding("error", gap, item["label"], f"needs `scope`: the enclosing SCOPE text, \"{want}\""))
                continue
            if got != want:
                out.append(finding("error", gap, item["label"], "the script moved: this statement now sits in "
                                   f"\"{want}\", the decision was made for \"{got}\""))
                continue
        out += check_decision(model, e, item)
    for i in items:
        if id(i) not in matched:
            out.append(finding("open", gap, i["label"], "no decision for this row yet" if i.get("all")
                               else "no decision for this statement yet"))
    out += recheck_hints(model, [e for e in matched.values() if e.get("decision") == "reproduced"])
    return out


def recheck_hints(model, reproduced):
    """Measures that stay `review` because they read a measure a decision changed: compare them again."""
    changed = set()
    for e in reproduced:
        for ref in e.get("measures") or []:
            m = find_measure(model, ref) if isinstance(ref, str) else None
            if m is not None:
                changed.add(m.name)
    out = []
    for t, c in sorted(model.items()):
        for name, m in sorted(c["measures"].items()):
            try:
                because = set(json.loads(m.annotations.get("MD2TAB_ReviewBecause", "[]")))
            except ValueError:
                continue
            if m.annotations.get("MD2TAB_Status") == "review" and because & changed:
                out.append(finding("info", "scope", f"{t}[{name}]", "reads " + ", ".join(
                    f"[{b}]" for b in sorted(because & changed)) + ", reproduced by a scope decision: compare it again"))
    return out


# ---- drillthrough: MD drillthrough actions as detail rows expressions

DRILL, DRILL_VERIFIED = "MD2TAB_DrillthroughOf", "MD2TAB_DrillthroughVerified"
DRILL_OMITTED, DRILL_CONDITION = "MD2TAB_DrillthroughOmitted", "MD2TAB_DrillthroughCondition"
DRILL_HANDOFF = "MD2TAB_DrillthroughHandOff"


def reasons(text, names):
    """{name: reason} of an annotation `<name>: <reason> | <name>: <reason>`; names compare case-insensitively. A name
    may hold `|` or `:` itself, so the known names are looked for, the longest first."""
    found, rest = {}, " | " + (text or "").strip()
    low = {n.lower(): n for n in names}
    rx = re.compile(r"\s\|\s(" + "|".join(re.escape(n) for n in sorted(low, key=len, reverse=True)) + r")\s*:", re.I) \
        if low else None
    hits = list(rx.finditer(rest)) if rx else []
    for h, after in zip(hits, [*hits[1:], None]):
        found[low[h.group(1).lower()]] = rest[h.end():after.start() if after else None].strip()
    return found


def dax_calls(dax):
    """[(function in lower case, [argument texts])] of every call of a DAX expression, comments left out."""
    text = re.sub(r"(\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'|\[(?:[^\]]|\]\])*\])|/\*.*?\*/|(?://|--)[^\n]*",
                  lambda m: m.group(1) or " ", dax, flags=re.S)
    out, stack = [], []
    for m in re.finditer(r"\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'|\[(?:[^\]]|\]\])*\]|([\w.]*)\s*\(|[(),{}]", text):
        x = m.group(0)
        if x.endswith("(") and m.group(1) is not None or x == "{":
            stack.append(((m.group(1) or "").lower(), [], m.end()))
        elif x in ",)}" and stack:
            name, args, start = stack.pop()
            arg = text[start:m.start()].strip()
            if arg or args or x == ",":
                args.append(arg)
            if x == ",":
                stack.append((name, args, m.end()))
            elif name:
                out.append((name, args))
    return out


def named_columns(calls):
    """{column name in lower case: [its expressions]} of the SELECTCOLUMNS / ADDCOLUMNS calls."""
    out = {}
    for fn, args in calls:
        if fn in ("selectcolumns", "addcolumns"):
            for name, dax in zip(args[1:], args[2:]):
                if re.fullmatch(r'"(?:[^"]|"")*"', name):
                    out.setdefault(name[1:-1].replace('""', '"').lower(), []).append(dax)
    return out


def same_call(fn, args):
    """A filter modifier for comparison: the order of the arguments and the quotes of a table name do not matter."""
    return fn, frozenset(re.sub(r"'((?:[^']|'')+)'", lambda m: m.group(1), re.sub(r"\s+", " ", a)).replace(" [", "[").lower()
                         for a in args)


ROW_LIMITS = {"topn", "topnskip", "topnperlevel", "sample"}


def lines(dax):
    return [x.strip() for x in (dax or "").splitlines() if x.strip()]


def changed_since(model, f):
    """What differs from the measures and relationships the converter wrote the detail rows against."""
    was = f.get("snapshot") or {}
    measures = {n: m for t in model.values() for n, m in t["measures"].items()}
    out = [f"measure [{n}]" for n, dax in (was.get("measures") or {}).items()
           if n not in measures or lines(measures[n].expr) != dax]
    table = f.get("table") or ""
    quoted = {table, "'" + table.replace("'", "''") + "'"}
    now = sorted(r for r in getattr(model, "relationships", ())
                 if any((r[k] or "").startswith(t + ".") for k in (0, 1) for t in quoted))
    if now != was.get("relationships"):
        out.append(f"the relationships of '{table}'")
    return out


def check_drillthrough_item(model, f, action, label):
    """Findings of one drillthrough action: `f` is the `drillthrough` entry of its report item."""
    gap, out = "drillthrough", []

    def error(text, obj=label):
        out.append(finding("error", gap, obj, text))

    holders = [o for t in model.values() for o in (t["table"], *t["measures"].values())
               if o.annotations.get(DRILL, "").lower() == action.lower()]
    handed = [r[action] for t in model.values()
              for r in [reasons(t["table"].annotations.get(DRILL_HANDOFF), [action])] if action in r]
    if not holders:
        why = handed[0] if handed else ""
        if handed and len(why) < 10:
            return [finding("error", gap, label, f"{DRILL_HANDOFF} needs a reason: '{action}: <reason>'")]
        return [finding("open", gap, label, f"handed off: {why}" if why else
                        f"no measure or table has annotation {DRILL} = {action}")]
    if handed:
        error(f"both {DRILL} and {DRILL_HANDOFF}: either it is resolved or handed off")
    measures = {n: m for t in model.values() for n, m in t["measures"].items()}
    tables = {o.table for o in holders if o.kind == "table"}
    own = {o.name for o in holders if o.kind == "measure"}
    if not f.get("measures"):
        error("the report does not know the measures of this action (" + (f.get("problem") or "none") +
              f"): hand it off with {DRILL_HANDOFF}")
    uncovered = []
    for n in f.get("measures") or []:
        m = measures.get(n)
        if m is None:
            error(f"measure [{n}] of the action is not in the model")
        elif n not in own and not (m.table in tables and m.detail_rows is None):
            uncovered.append(n)
    if uncovered:
        error("not on every measure of the action: " + ", ".join(f"[{n}]" for n in uncovered))
    names_of = {t.lower(): {x.lower() for x in (*c["columns"], *c["measures"])} for t, c in model.items()}
    low_measures = {n.lower() for n in measures}
    for o in holders:
        where = o.table if o.kind == "table" else f"{o.table}[{o.name}]"
        if o.kind == "measure" and o.name not in (f.get("measures") or []):
            error(f"{where} is not a measure of the action (MD drills through the stored measures of "
                  f"'{f.get('measure_group')}')")
        if not (o.detail_rows or "").strip():
            error(f"{where} has {DRILL} but no detail rows expression")
            continue
        text, literals = strip_dax(o.detail_rows)
        refs = dax_refs(o.detail_rows)
        for t, r in refs:
            if t is not None and t.lower() not in names_of:
                error(f"{where}: unknown table '{t}'")
            elif t is not None and r.lower() not in names_of[t.lower()]:
                error(f"{where}: unknown column or measure '{t}'[{r}]")
            elif t is None and r.lower() not in low_measures and r not in literals:
                error(f"{where}: unknown measure [{r}]")
        calls = dax_calls(o.detail_rows)
        for fn in sorted({fn for fn, _ in calls} & ROW_LIMITS):
            error(f"{where}: {fn.upper()} leaves rows out and nothing tells the user; the client limits the rows")
        filters = [args[1] for fn, args in calls if fn == "filter" and len(args) == 2]
        if f.get("rows"):
            def asks(dax):      # what a condition looks at: its columns and its ISFILTERED() tests
                return {(t.lower(), r.lower()) for t, r in dax_refs(dax) if t is not None} | {
                    same_call(fn, args) for fn, args in dax_calls(dax) if fn == "isfiltered"}
            def spelled(dax):
                text = re.sub(r"(\"(?:[^\"]|\"\")*\")|\s+|[^\"\s]+", lambda m: m.group(1) or m.group(0).strip().lower(), dax)
                while text.startswith("(") and dax_calls("f" + text)[-1:] and len(dax_calls("f" + text)[-1][1]) == 1 and \
                        "f(" + dax_calls("f" + text)[-1][1][0] + ")" == "f" + text:
                    text = text[1:-1]       # brackets around all of it
                return text
            if any(spelled(f["rows"]) == spelled(x) for x in filters):
                pass
            elif any(asks(f["rows"]) <= asks(x) for x in filters):     # another way to write it, or another condition
                compared = o.annotations.get(DRILL_VERIFIED, "").startswith(("compare", "manual-query"))
                out.append(finding("info" if compared else "error", gap, label, f"{where}: the condition on the rows is not the one "
                                   f"of the report ({f['rows']})" + ("; the recorded comparison has to cover it" if compared else
                                                                      ": only a comparison with the cube can show that it is right")))
            else:
                error(f"{where}: the measures leave rows out, the detail rows have to as well: FILTER(<table>, {f['rows']})")
        elif filters:
            out.append(finding("info", gap, label, f"{where} filters the rows itself (FILTER): MD shows every row of the cell"))
        if f.get("table") and not re.search(r"'" + re.escape(f["table"].replace("'", "''")) + r"'(?!\s*\[)", text, re.I) and \
                not re.search(r"(?<![\w'])" + re.escape(f["table"]) + r"\b(?!\s*[\['])", text, re.I):
            error(f"{where}: the expression does not return rows of '{f['table']}'")
        names = [c["name"] for c in f.get("columns") or []]
        omitted, written = reasons(o.annotations.get(DRILL_OMITTED), names), named_columns(calls)
        for c in f.get("columns") or []:
            if c["name"] in omitted:
                if len(omitted[c["name"]]) < 10:
                    error(f"{where}: {DRILL_OMITTED} needs a reason for '{c['name']}'")
                continue
            dax = written.get(c["name"].lower())
            have = {(t.lower(), r.lower()) for x in dax or [] for t, r in dax_refs(x) if t is not None}
            missing = [f"'{t}'[{r}]" for t, r in c.get("reads") or [] if (t.lower(), r.lower()) not in have]
            if dax is None:
                error(f"{where}: column '{c['name']}' of the action is missing; add it or give the reason in "
                      f"{DRILL_OMITTED}" + (f" ({c['problem']})" if c.get("problem") else ""))
            elif missing:
                error(f"{where}: column '{c['name']}' should read " + ", ".join(missing) + f" (report: {c['dax']})")
        used = {same_call(fn, args) for fn, args in calls}
        for x in f.get("context") or []:
            if not used & {same_call(fn, args) for fn, args in dax_calls(x)[-1:]}:
                error(f"{where}: the measures of '{f['measure_group']}' use {x}, the rows need it too")
        if f.get("condition") and len(o.annotations.get(DRILL_CONDITION, "")) < 10:
            error(f"{where}: the action has a condition ({f['condition']}): say in {DRILL_CONDITION} what became of it")
        ver = o.annotations.get(DRILL_VERIFIED, "")
        if ver == "converter":
            if f.get("written") and lines(o.detail_rows) == lines(f.get("expression")):
                changed = changed_since(model, f)
                if changed:
                    out.append(finding("open", gap, label, f"{where}: {', '.join(changed)} changed since the converter "
                                       "wrote the detail rows: compare again and record compare: <cells>"))
                    continue
                out.append(finding("info", gap, label, f"{where}: written by the converter, the pattern compared on a "
                                   "sample cube; compare on your data when both engines are available"))
            else:
                error(f"{where}: {DRILL_VERIFIED} = converter is only for the unchanged expression the converter wrote: "
                      "compare it (compare | manual-query | not-run: <reason>)")
            continue
        problem = verification_problem(ver, DRILL_VERIFIED)
        if not problem and len(ver.partition(":")[2].strip()) < 3:
            problem = f"{DRILL_VERIFIED} = {ver} needs ': <cells>' (the total alone does not show a wrong role)"
        if problem:
            error(f"{where}: {problem}")
        elif ver.startswith("not-run"):
            out.append(finding("open", gap, label, f"{where}: detail rows written but not compared with DRILLTHROUGH ({ver})"))
    others = sorted(n for n, m in measures.items() if m.table in tables and m.detail_rows is None
                    and n not in (f.get("measures") or []))
    if others:
        out.append(finding("info", gap, label, "the default detail rows of the table also answer for " + ", ".join(
            f"[{n}]" for n in others) + ", which the MD action does not cover"))
    if f.get("maximum_rows"):
        out.append(finding("info", gap, label, f"MD returns at most {f['maximum_rows']} rows; a detail rows expression has "
                                               "no such limit, the client sets it"))
    if not any(x["level"] in ("error", "open") for x in out):
        out.append(finding("closed", gap, label, "detail rows of " + ", ".join(sorted(
            o.table if o.kind == "table" else f"[{o.name}]" for o in holders))))
    return out


def check_drillthrough(model, report_path):
    gap, out = "drillthrough", []
    try:
        items = [i for i in load_report(report_path)["items"] if i.get("feature") == "Drillthrough"]
    except (ValueError, OSError) as ex:
        return [finding("error", gap, os.path.basename(report_path), f"cannot be read: {ex}")]
    known = {str(i.get("object")).lower() for i in items}
    for i in items:
        action, f = str(i.get("object")), i.get("drillthrough")
        if not isinstance(f, dict):
            out.append(finding("open", gap, action, "the report has no details of this action (older converter): convert "
                                                    "again into a new folder and take its conversion-report.json"))
            continue
        if f.get("limits"):
            out.append(finding("info", gap, action, f["limits"]))
        out += check_drillthrough_item(model, f, action, action)
    for t, c in sorted(model.items()):
        for o in (c["table"], *c["measures"].values()):
            a = o.annotations.get(DRILL)
            if a is not None and a.lower() not in known:
                out.append(finding("error", gap, t if o.kind == "table" else f"{t}[{o.name}]",
                                   f"{DRILL} = {a}: the report has no drillthrough action of that name"))
    return out


CHECKS = {"placeholder": check_placeholders, "composite-key": check_composite_keys}
REPORT_GAPS = {"scope": check_scope, "drillthrough": lambda model, report, decisions: check_drillthrough(model, report)}
ALL_GAPS = sorted(CHECKS) + list(REPORT_GAPS)


def scope_paths(tmdl_dir, report=None, decisions=None):
    base = os.path.dirname(os.path.abspath(tmdl_dir))
    return report or os.path.join(base, "conversion-report.json"), decisions or os.path.join(base, "scope-decisions.json")


def load_report(path):
    """conversion-report.json; ValueError or OSError when it is not what the converter writes."""
    report = load_json(path)
    if not (isinstance(report, dict) and isinstance(report.get("items"), list)
            and all(isinstance(i, dict) for i in report["items"])):
        raise ValueError('expected {"items": [ {...}, ... ]}')
    return report


def report_measures(report):
    """(names of the calculated measures of the report, {measure: `placeholder` or `blocked`}). A measure is `[name]`
    in the report and the name may hold brackets itself. A `blocked` named set or calculation item is no measure."""
    calculated, unfinished = set(), {}
    for i in report["items"]:
        obj = i.get("object")
        if not (isinstance(obj, str) and obj.startswith("[") and obj.endswith("]")):
            continue
        name, feature, status = obj[1:-1], i.get("feature"), i.get("status")
        if feature == "calculated measure":
            calculated.add(name)
        if (feature, status) == ("calculated measure", "placeholder") or \
                (i.get("area"), feature, status) == ("measure", "dependency", "blocked"):
            unfinished[name] = status
    return calculated, unfinished


def check_placeholders_of(model, report_path):
    """check_placeholders with the names of the report; without a readable report the TMDL is still checked, but the
    result is an error: a deleted placeholder or one renamed to status `converted` shows only in the report."""
    try:
        return check_placeholders(model, *report_measures(load_report(report_path)))
    except FileNotFoundError:
        problem = "not found: it stands beside the TMDL folder, or pass --report"
    except (ValueError, OSError) as ex:
        problem = f"cannot be read: {ex}"
    return [finding("error", "placeholder", os.path.basename(report_path),
                    f"{problem}; only the report knows which measures were unfinished")] + check_placeholders(model)


def run(tmdl_dir, gaps, report=None, decisions=None, scope_optional=False):
    """Findings of the named gaps. `placeholder`, `scope` and `drillthrough` need conversion-report.json (beside the TMDL
    folder, or `report`). When it is missing for the last two, `scope_optional` (the `all` run) turns that into an info line,
    otherwise it is an error."""
    model = read_model(tmdl_dir)
    out = []
    rp, dp = scope_paths(tmdl_dir, report, decisions)
    for g in gaps:
        if g in REPORT_GAPS:
            if os.path.isfile(rp):
                out += REPORT_GAPS[g](model, rp, dp)
            elif scope_optional and report is None:
                out.append(finding("info", g, rp, f"{g} gap not checked: no conversion-report.json beside the TMDL folder"))
            else:
                out.append(finding("error", g, rp, f"conversion-report.json not found (the {g} gap needs the report)"))
        elif g == "placeholder":
            out += check_placeholders_of(model, rp)
        else:
            out += CHECKS[g](model)
    return model, out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tmdl")
    ap.add_argument("--gap", choices=ALL_GAPS + ["all"], default="all")
    ap.add_argument("--report",
                    help="placeholder, scope and drillthrough gap: conversion-report.json (default: beside the TMDL folder)")
    ap.add_argument("--decisions", help="scope gap: scope-decisions.json (default: beside the TMDL folder)")
    ap.add_argument("--strict", action="store_true", help="exit 1 also when a gap is still open")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dax", action="store_true", help="print the DAX uniqueness query for unique-caption columns")
    a = ap.parse_args(argv)
    model, found = run(a.tmdl, ALL_GAPS if a.gap == "all" else [a.gap], a.report, a.decisions,
                       scope_optional=a.gap == "all")
    if a.json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
    else:
        mark = "-- " if a.dax else ""       # DAX comments, so the whole output can be run as a query
        for level in ("error", "open", "info", "closed"):
            for f in found:
                if f["level"] == level:
                    print(f"{mark}{level.upper():6} {f['gap']:13} {f['object']}: {f['text']}")
        counts = {lv: sum(f["level"] == lv for f in found) for lv in ("error", "open", "closed", "info")}
        print(mark + "summary: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if a.dax:
        print(dax_uniqueness_query(model) or "-- no unique-caption column")
    bad = any(f["level"] == "error" for f in found) or (a.strict and any(f["level"] == "open" for f in found))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
