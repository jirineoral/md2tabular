"""SCOPE value assignments of an MDX script -> DAX (measure steps and utility-dimension calculation items).

MD semantics reproduced here were measured on the synthetic demo cube (samples/scope-demo, tools/synthetic):
- SCOPE(<subcube>); THIS = <expr>: the subcube is given by the attributes it names. An attribute named with level
  members or a member set is part of the subcube's granularity: cells above it (that attribute not current) aggregate
  the assigned cells with the measure's aggregate function; cells below it (a more detailed related attribute is
  current) keep their previous value. Attributes the subcube does not name are not restricted and not aggregated:
  the expression is evaluated per cell. Non-aggregatable attributes (no All member) only restrict.
- Inside <expr> other measures and other cells see the final state of the script; THIS, or the cell itself, is the
  value before this assignment. Overlapping assignments: the later one wins.
- FREEZE(<subcube>) keeps those cells at their value from before the statement for the rest of the script.

DAX: a physical measure with assignments keeps its name; its stored aggregation moves to the hidden measure
'<name> Base' and every assignment becomes a hidden step measure '<name> Step <n>' that returns the previous step
outside its subcube, so script order is kept by the chain. A dimension whose members carry no data except the default
member and are filled by SCOPE (a time/utility dimension) becomes a calculation group with one item per member.
What cannot be reproduced exactly is refused with the reason (class C); the steps of a measure are only applied
when every assignment on that measure converts.
"""
import re

import mdx
import mdx_map
from mdx_map import LEVEL_B, LEVEL_C, Node, Unsupported, Translator, _ci, dc, lit, mref, parse, result

AGGX = {"sum": "SUMX", "count": "SUMX", "max": "MAXX", "min": "MINX"}


# ---------------------------------------------------------------- utility dimensions (static detection)


def utility_dimensions(ir, cube):
    """{cube dimension name: {"attribute", "default"}} for dimensions whose key attribute is not aggregatable, has a
    default member, and whose other members are filled by SCOPE assignments of the script (shell / utility
    dimension: the fact rows carry only the default member)."""
    if not cube:
        return {}
    script = " ".join(s["text"] for s in mdx.parse_script(cube.get("mdx_script") or "") if s["kind"] == "scope")
    out = {}
    for cd in cube["dimensions"]:
        dim = ir["dimensions"].get(cd["dimension_id"])
        if dim is None:
            continue
        key = next((a for a in dim["attributes"] if a["usage"] == "Key"), None)
        if key is None or key.get("is_aggregatable", True) or not key.get("default_member"):
            continue
        dm = re.search(r"&\[([^\]]+)\]\s*$", key["default_member"])
        if not dm:
            continue
        rx = re.compile(r"\[" + re.escape(cd["name"]) + r"\]\.\[" + re.escape(key["name"]) + r"\]\.&\[([^\]]+)\]",
                        re.I)
        scoped = {k for k in rx.findall(script)} - {dm.group(1)}
        if scoped:
            out[cd["name"]] = {"attribute": key["name"], "default": dm.group(1), "scoped": sorted(scoped)}
    return out


def confirmed_utility(candidates, members):
    """Candidates whose members check_sql.py read from the data, where only the default member has fact rows."""
    out = {}
    for name, u in candidates.items():
        m = members.get(name) or {}
        if m.get("names") and m.get("with_data") is not None and                 {str(x) for x in m["with_data"]} <= {str(u["default"])}:
            out[name] = dict(u, members={str(k): v for k, v in m["names"].items()})
    return out


# ---------------------------------------------------------------- subcubes


class Part:
    """Restriction of one attribute: members (set of values), level (all members), all (All member), subtree."""

    def __init__(self, dim, a, kind, values=None, by="key"):
        self.dim, self.a, self.kind, self.values, self.by = dim, a, kind, values, by
        self.path = []                    # names of the dimension and attribute as the script writes them

    @property
    def id(self):
        return (self.a["table"], self.a["column"])


class Subcube:
    def __init__(self, measures=None, parts=None):
        self.measures = measures          # None = every measure
        self.parts = parts or {}

    def intersect(self, other):
        ms = self.measures
        if other.measures is not None:
            ms = other.measures if ms is None else [m for m in ms if m in other.measures]
        parts = dict(self.parts)
        for k, p in other.parts.items():
            # attribute overwrite (measured on MD): naming an attribute resets the outer restrictions on the
            # attributes below it in the same dimension (a nested SCOPE on a year drops an outer month grain)
            for k2, q2 in list(parts.items()):
                if k2 != k and q2.a["table"] == p.a["table"] and q2.a["column"] in (p.a.get("below") or []):
                    del parts[k2]
            q = parts.get(k)
            if q is None or q.kind == "level":
                parts[k] = p
            elif p.kind == "level":
                continue
            elif q.kind == p.kind == "members" and q.by == p.by:
                parts[k] = Part(q.dim, q.a, "members", q.values & p.values, q.by)
            else:
                raise Unsupported("nested SCOPE restricts the same attribute in two incompatible ways")
        return Subcube(ms, parts)


def is_all_member(r):
    return r.kind == "all" or (r.kind == "member" and r.by != "key" and str(r.value).lower() in ("all", "(all)"))


def subcube(tr, spec, inner):
    """Parse the argument list of SCOPE(...) / FREEZE(...)."""
    sc = Subcube()

    def add_measures(ms):
        sc.measures = ms if sc.measures is None else sc.measures + [m for m in ms if m not in sc.measures]

    def add(node):
        if node.t in ("set", "tuple"):
            for it in node.a[0]:
                add(it)
            return
        if node.t == "paren":
            return add(node.a[0])
        if node.t == "call" and node.a[0] == "MEASUREGROUPMEASURES":
            args = node.a[1]
            if len(args) != 1 or args[0].t != "str":
                raise Unsupported("MeasureGroupMeasures() without a literal name")
            ms = [m for m in spec["measures"].values() if (m.get("group") or "").lower() == args[0].a[0].lower()]
            if not ms:
                raise Unsupported(f"measure group {args[0].a[0]} not in the model")
            return add_measures(ms)
        if node.t == "call" and node.a[0] == "EXCEPT" and len(node.a[1]) == 2:
            base, minus = node.a[1]
            if base.t == "prop" and base.a[1] in ("MEMBERS", "ALLMEMBERS") and base.a[0].t == "path" and \
                    [p[1].lower() for p in base.a[0].a[0]] == ["measures"]:
                sub = Subcube()
                inner_tr = Translator(spec)
                for it in (minus.a[0] if minus.t == "set" else [minus]):
                    s2 = subcube_from_node(inner_tr, spec, it)
                    sub.measures = (sub.measures or []) + (s2.measures or [])
                drop = {id(m) for m in sub.measures or []}
                physical = [m for m in spec["measures"].values() if m.get("group")]
                return add_measures([m for m in physical if id(m) not in drop])
            raise Unsupported("Except() in a SCOPE other than over measures")
        if node.t == "call" and node.a[0] == "DESCENDANTS" and len(node.a[1]) == 1 and node.a[1][0].t == "path":
            r = tr.resolve(node.a[1][0].a[0])
            if r.kind != "member" or r.pc:
                raise Unsupported("Descendants() of something other than a member of a regular hierarchy")
            p = Part(r.dim, r.attr, "subtree", {r.value}, "key" if r.by == "key" else "name")
            sc.parts[p.id] = p
            return
        if node.t == "prop" and node.a[1] in ("MEMBERS", "ALLMEMBERS", "CHILDREN") and node.a[0].t == "path":
            r = tr.resolve(node.a[0].a[0])
            if r.kind == "level":
                a = _ci(r.dim["attributes"], r.level["attribute"])
                p = Part(r.dim, a, "level")
                sc.parts[p.id] = p
                return
            if r.kind == "hier" and r.hier.get("attribute_hierarchy"):
                if any(x.get("utility") for x in r.dim["attributes"].values()):
                    raise Unsupported(f"{node.a[1].title()} of a utility dimension in a SCOPE")
                return  # [Dim].[Attribute].Members includes the All member: no restriction
            raise Unsupported(f"{node.a[1].title()} of a {r.kind} in a SCOPE")
        if node.t == "path":
            parts = node.a[0]
            if len(parts) in (3, 4) and parts[-1][0] == "ident" and parts[-1][1].lower() in ("all", "(all)") and                     (len(parts) == 3 or parts[2][1].lower() == "(all)"):
                h = tr.resolve(parts[:2])
                if h.kind != "hier":
                    raise Unsupported("All member of an unknown hierarchy")
                for lv in h.hier["levels"]:
                    a = _ci(h.dim["attributes"], lv["attribute"])
                    p = Part(h.dim, a, "all")
                    sc.parts[p.id] = p
                return
            r = tr.resolve(parts)
            if r.kind == "measure":
                return add_measures([r.m])
            if r.kind == "member":
                if r.pc:
                    raise Unsupported("parent-child member in a SCOPE value assignment")
                by = "key" if r.by == "key" else "name"
                p = Part(r.dim, r.attr, "members", {r.value}, by)
                p.path = [x[1].lower() for x in parts[:-1] if x[0] == "ident"]
                q = sc.parts.get(p.id)
                if q is not None and q.kind == "members" and q.by != by:
                    raise Unsupported("set of one attribute mixes member names and keys")
                if q is not None and q.kind == "members":
                    q.values = q.values | p.values
                else:
                    sc.parts[p.id] = p
                return
            if r.kind == "level":
                a = _ci(r.dim["attributes"], r.level["attribute"])
                p = Part(r.dim, a, "level")
                sc.parts[p.id] = p
                return
            raise Unsupported(f"{r.kind} in a SCOPE")
        if node.t == "range":
            raise Unsupported("member range (A : B) in a SCOPE")
        raise Unsupported(f"SCOPE part {node.t}")

    for part in mdx.split_top_level(inner):
        add(parse(part.strip()))
    return sc


def subcube_from_node(tr, spec, node):
    return subcube(tr, spec, mdx_map_text(node))


def mdx_map_text(node):
    """Re-render a parsed path/tuple for subcube() (only paths are needed for EXCEPT over measures)."""
    if node.t == "path":
        return ".".join(f"[{v}]" if k == "ident" else f"&[{v}]" for k, v in node.a[0])
    raise Unsupported("EXCEPT over measures with a non-measure item")


def scope_args(text, word):
    m = re.match(word + r"\s*\((.*)\)\s*$", text.strip(), re.I | re.S)
    if not m:
        raise Unsupported(f"unrecognized {word}")
    return m.group(1)


# ---------------------------------------------------------------- DAX conditions


class Cond:
    """DAX pieces for one subcube in one model."""

    def __init__(self, tr, spec, sc):
        self.tr, self.spec, self.sc = tr, spec, sc

    def lc(self, a):
        """Level condition of attribute a written out (not a VAR of the translated expression)."""
        return self.tr.inline(self.tr.level_cond(a))

    @staticmethod
    def values(p):
        a = p.a
        if p.by == "key":
            return ", ".join(lit(v, a.get("key_numeric")) for v in sorted(p.values, key=str))
        return ", ".join(mdx_map.name_lit(a, v) for v in sorted(p.values, key=str))

    def col(self, p):
        a = p.a
        return dc(a["table"], a["key_column"] if p.by == "key" else a["column"])

    def default_value(self, p):
        d = p.a.get("default_key")
        return lit(d, p.a.get("key_numeric")) if d is not None else None

    def aggregatable(self, p):
        return p.a.get("is_aggregatable", True)

    def grain(self):
        """Parts that define the granularity: level/member restrictions on aggregatable attributes that are not
        above another restricted attribute of the same dimension."""
        ps = [p for p in self.sc.parts.values() if p.kind in ("level", "members") and self.aggregatable(p)]
        out = []
        for p in ps:
            if any(q is not p and q.a["column"] in (p.a.get("below") or []) and q.a["table"] == p.a["table"]
                   for q in ps):
                continue  # p is above another restricted attribute: it only filters
            out.append(p)
        return out

    def below_grain(self):
        """The cell lies below the granularity -> it keeps its previous value. MD knows the level of every cell; in
        DAX the cell is below a grain attribute when the filter context covers only part of the rows of the grain
        members it touches (one day of a month, a period-to-date that ends inside a month, a date range)."""
        conds = []
        for p in self.grain():
            if not p.a.get("below"):
                continue  # the key attribute: nothing below it
            key = next((a for a in p.dim["attributes"].values() if a["table"] == p.a["table"] and
                        a.get("usage") == "Key"), None)
            if key is None or key is p.a:
                continue
            k, g = dc(key["table"], key["key_column"]), dc(p.a["table"], p.a["key_column"])
            conds.append(f"COUNTROWS(VALUES({k})) < COUNTROWS(CALCULATETABLE(VALUES({k}), "
                         f"REMOVEFILTERS({mdx_map.dq(p.a['table'])}), TREATAS(VALUES({g}), {g})))")
        return list(dict.fromkeys(conds))

    def cell_conditions(self):
        """Conditions on the cell itself (not on the iterated grain): non-aggregatable members, All members."""
        out = []
        for p in self.sc.parts.values():
            if p.kind == "all":
                out.append(f"NOT {self.lc(p.a)}")
            elif p.kind == "members" and not self.aggregatable(p):
                # the default member only when the attribute is not filtered; several selected members (no All
                # member in MD) are not one cell of the subcube
                d = self.default_value(p) if p.by == "key" else None
                col = self.col(p)
                sel = f"IF(ISFILTERED({col}), SELECTEDVALUE({col}), {d})" if d is not None else \
                    f"SELECTEDVALUE({col})"
                out.append(f"{sel} IN {{{self.values(p)}}}")
            elif p.kind in ("level", "subtree") and not self.aggregatable(p):
                raise Unsupported("level of a non-aggregatable attribute in a SCOPE")
        return out

    def row_conditions(self):
        """Conditions on one grain row, evaluated after context transition (the row's members are current)."""
        out = []
        for p in self.sc.parts.values():
            if p.kind == "members" and self.aggregatable(p):
                out.append(f"SELECTEDVALUE({self.col(p)}) IN {{{self.values(p)}}}")
            elif p.kind == "subtree":
                raise Unsupported("Descendants() set in a value assignment other than THIS = NULL")
        return out

    def grain_table(self):
        """Members at the granularity: key and caption column of each grain attribute (the caption column is the
        one the level conditions test, so it must be filtered after context transition)."""
        tabs = {}
        for p in self.grain():
            tabs.setdefault(p.a["table"], []).extend(dict.fromkeys([p.a["key_column"], p.a["column"]]))
        if not tabs:
            return None
        parts = [f"SUMMARIZE({mdx_map.dq(t)}, " + ", ".join(dc(t, c) for c in cols) + ")" for t, cols in tabs.items()]
        return parts[0] if len(parts) == 1 else "CROSSJOIN(" + ", ".join(parts) + ")"

    def cell_in(self):
        """The cell lies in the subcube (for FREEZE): cell conditions + current members of restricted attributes."""
        out = [c for p, c in zip([q for q in self.sc.parts.values() if q.kind == "all" or
                                  q.kind == "members" and not self.aggregatable(q)], self.cell_conditions())
               if not p.a.get("utility")]  # a measure always sees the default member of a utility dimension
        grain = {p.id for p in self.grain()}
        for p in self.sc.parts.values():
            if p.a.get("utility"):
                continue
            if p.kind == "members" and self.aggregatable(p):
                sel = f"SELECTEDVALUE({self.col(p)}) IN {{{self.values(p)}}}"
                out.append(f"{self.lc(p.a)} && {sel}" if p.id in grain else sel)
            elif p.kind == "level" and self.aggregatable(p):
                out.append(self.lc(p.a))
            elif p.kind == "subtree":
                raise Unsupported("Descendants() in FREEZE")
        return out


def indent(text, n=4):
    return text.replace("\n", "\n" + " " * n)


def step_dax(cond, value, prev, aggx="SUMX"):
    """IF(cell outside / below the subcube, prev, value at grain aggregated)."""
    grain = cond.grain_table()
    outside = cond.below_grain()
    cell = cond.cell_conditions()
    rows = cond.row_conditions()
    if grain is None:
        if not cell + rows:
            return value
        return f"IF({' && '.join(cell + rows)},\n    {indent(value)},\n    {prev})"
    at_grain = (f"IF({' && '.join(rows)},\n        {indent(value, 8)},\n        {prev})" if rows else value)
    body = f"{aggx}({grain},\n    CALCULATE(\n        {indent(at_grain, 8)}))"
    skip = outside + [f"NOT ({c})" for c in cell]
    if not skip:
        return body
    return f"IF({' || '.join(skip)},\n    {prev},\n    {indent(body)})"


# ---------------------------------------------------------------- planning


def flatten_block(spec, blk):
    """[(statement, subcube or None, error, last recognized subcube)] for one top-level SCOPE block, nested scopes
    intersected."""
    out = []

    def rec(b, parent, err, known):
        cur = None
        if not err:
            try:
                sc = subcube(Translator(spec), spec, scope_args(b["scope"]["text"], "SCOPE"))
                cur = parent.intersect(sc) if parent is not None else sc
                known = cur
            except Unsupported as e:
                err = f"{e.reason} (in {' '.join(b['scope']['text'].split())[:120]})"
        for ch in b["children"]:
            if ch.get("kind") == "scope_block":
                rec(ch, cur, err, known)
            else:
                out.append((ch, cur, err, known))

    rec(blk, None, None, None)
    return out


def plan(spec, blocks, loose=()):
    """Plan the SCOPE blocks with value assignments (top-level blocks of mdx_map.scope_blocks, script order). `loose`:
    value assignments outside SCOPE; none converts, but each changes cells like a refused SCOPE statement.
    Returns {"results": {top block index: result}, "steps": {measure model name: {"base", "steps", "measure"}},
    "groups": [utility calculation groups], "loose": {statement index: what it refuses}}."""
    utility = spec.get("utility") or {}
    by_block = {b["index"]: flatten_block(spec, b) for b in blocks if b.get("kind") == "scope_block"}
    out = {"results": {}, "steps": {}, "groups": [], "loose": {}}
    tainted = set()
    measure_steps = {}           # md measure name -> [step]
    freezes = {}                 # md measure name -> [(cell condition, step index before freeze)]
    group_items = {}             # utility dim -> {member key: [steps]}
    block_info = {}              # top -> {"kind", "reason", "targets"}
    order = []
    group_failed = {}            # utility dim -> reason (a refused statement on one of its members)
    limits = []                  # refused statements that stay on cells of a non-default member (no taint)

    def refuse(info, reason, sc, unread=False, numbers=True, target=""):
        """Record a refused statement and taint everything it may assign: one non-default utility member fails the
        calculation group only (its cells roll up nowhere); anything else also taints the measures of its subcube
        (every measure when unknown; the measures `target`, the left side of the assignment, names as a plain tuple)
        and fails the utility dimensions it restricts, those `target` names, or, with `unread` (a SCOPE not understood),
        those its block mentions: a false hit only leaves the dimension unconverted. `numbers=False`: a cell property,
        which changes no value of the measures."""
        info["reasons"].append(reason)
        udim = None
        if sc is not None:
            try:
                udim = utility_part(sc, utility)
            except Unsupported:
                udim = caption_part(sc, utility)
        dims = {utility_of(p, utility) for p in sc.parts.values()} - {None} if sc is not None else set()
        named = mdx_map.mentioned_utility(spec, info["text"] if unread else target)
        alone = udim and not named
        for dname in dims | named:
            group_failed.setdefault(dname, reason)
            if numbers:
                add_cells(info["dims"], dname, {mdx_map.key_text(udim[1])} if alone else None)
        if not numbers or alone and not on_default(spec, sc, utility):
            return
        known = {k.lower(): m for k, m in spec["measures"].items()}
        # only a plain path or tuple says what is assigned: a measure in If ... Then or Except() is not the target
        plain = not re.sub(r"\[[^\]]*\]", "", target).strip(" \t\r\n().,&")
        ms = plain and [known[n] for n in mdx_map.measure_names_in(target, known)] or \
            (sc.measures if sc is not None and sc.measures is not None else spec["measures"].values())
        names = {m["name"] for m in ms if m.get("name")}
        tainted.update(names)
        # an assignment that names no measure reaches the stored ones only (Measures.Members has no calculated member)
        every = not (plain and mdx_map.measure_names_in(target, known)) and (sc is None or sc.measures is None)
        info["writes"] |= {m["name"] for m in ms if m.get("name") and (m.get("group") or not every)}
        if dims | named:
            info["measures"] |= names

    def keep_look(info, text):
        """A cell property that cannot convert changes no number: the value assignments next to it still convert, only
        the look of the cells is lost. A block with nothing else stays refused (see below)."""
        note = f"Cell property not converted, the numbers are not affected: {' '.join(text.split())[:120]}"
        if note not in info["notes"]:
            info["notes"].append(note)
        info["lost"] = True

    for top, items in by_block.items():
        info = block_info.setdefault(top, {"reasons": [], "targets": set(), "patterns": set(), "notes": [],
                                           "dims": {}, "measures": set(), "writes": set(),
                                           "text": scope_text(next(b for b in blocks if b.get("index") == top)).lower()})
        order.append(top)
        for st, sc, err, known in items:
            text = st["text"].strip()
            any_property = mdx_map.CELL_PROPERTY.match(mdx_map.assignment_body(text))
            if err:
                refuse(info, err, known, unread=True, numbers=not any_property)
                continue
            if sc is None:
                refuse(info, "SCOPE subcube not recognized", known, unread=True, numbers=not any_property)
                continue
            if re.match(r"(FORMAT_STRING|LANGUAGE|BACK_COLOR|FORE_COLOR|FONT_\w+)\s*\(\s*THIS\s*\)", text, re.I):
                try:
                    udim = utility_part(sc, utility)
                except Unsupported as e:
                    udim = caption_part(sc, utility)
                    if not udim:
                        refuse(info, e.reason, sc, numbers=False)
                        continue
                if udim and re.match(r"FORMAT_STRING", text, re.I):
                    fm = re.match(r"FORMAT_STRING\s*\(\s*THIS\s*\)\s*=\s*(\"[^\"]*\"|'[^']*')\s*$", text, re.I)
                    if not fm:
                        refuse(info, "FORMAT_STRING with an expression", sc, numbers=False)
                        continue
                    group_items.setdefault(udim[0], {}).setdefault(udim[1], []).append(
                        {"format": fm.group(1)[1:-1], "index": st["index"], "top": top})
                    if sc.measures is not None:
                        note = "The format of a calculation item applies to every measure; in MD only to the measures " \
                               "of this SCOPE."
                        if note not in info["notes"]:
                            info["notes"].append(note)
                    info["targets"].add(f"calculation item format ({udim[0]})")
                    continue
                if udim:
                    refuse(info, "cell property assignment on a utility member", sc, numbers=False)
                    continue
                keep_look(info, text)
                continue
            if st["kind"] == "freeze" or re.match(r"FREEZE\b", text, re.I):
                try:
                    tr = Translator(spec)
                    fz = subcube(tr, spec, scope_args(text, "FREEZE"))
                    ms = fz.measures if fz.measures is not None else sc.measures
                    if ms is None:
                        raise Unsupported("FREEZE on every measure")
                    for dname, u in utility.items():
                        p = next((q for q in fz.parts.values() if q.a.get("utility") == dname), None)
                        if p is None or p.kind != "members" or {str(v) for v in p.values} != {str(u["default"])}:
                            raise Unsupported(f"FREEZE on cells of every member of [{dname}]: MD also pins the "
                                              "values of the frozen cells in its other members (time calculations) "
                                              "by script pass order; restrict the FREEZE to the default member "
                                              f"&[{u['default']}] or rewrite by hand")
                    for m in ms:
                        if not m.get("group"):
                            raise Unsupported("FREEZE on a calculated measure")
                        freezes.setdefault(m_key(m), []).append((fz, len(measure_steps.get(m_key(m), [])), st["index"]))
                    info["patterns"].add("FREEZE -> frozen cells keep the earlier step")
                except Unsupported as e:
                    refuse(info, e.reason, sc)
                continue
            m = re.match(r"THIS\s*=\s*(.+)$", text, re.I | re.S)
            if not m:
                # a condition decides where a value lands, not where a cell property only changes the look
                target = mdx_map.assignment_left(text) if any_property else mdx_map.assignment_target(text)
                if any_property and not mdx_map.mentioned_utility(spec, target) and \
                        not any(utility_of(p, utility) for p in sc.parts.values()):
                    keep_look(info, text)
                    continue
                refuse(info, "assignment other than THIS = inside SCOPE", sc, numbers=not any_property, target=target)
                continue
            expr = m.group(1)
            try:
                udim = utility_part(sc, utility)
            except Unsupported as e:
                refuse(info, e.reason, sc)
                continue
            if udim and on_default(spec, sc, utility):
                refuse(info, f"value assignment on the default member of [{udim[0]}]: every measure shows those cells, "
                             "a calculation item only when it is selected", sc)
                continue
            if udim:
                group_items.setdefault(udim[0], {}).setdefault(udim[1], []).append(
                    {"sc": sc, "expr": expr, "index": st["index"], "top": top})
                info["targets"].add(f"calculation item ({udim[0]})")
                continue
            if sc.measures is None:
                reason = "value assignment on every measure (outside a utility dimension)"
                # alone in its block: a block with converted steps next to a refused statement would report as C
                # and no set: .Members, [All] or Descendants() next to a member leave no trace in the subcube
                head = next(b for b in blocks if b.get("index") == top)["scope"]["text"]
                off = off_default_member(spec, sc) if len(items) == 1 and "{" not in head else None
                if off:
                    info["reasons"].append(reason)
                    limits.append(off)
                else:
                    refuse(info, reason, sc)
                continue
            for mm in sc.measures:
                if not mm.get("group") and not mm.get("name"):
                    refuse(info, "assignment on a calculated measure that is not in the model", sc)
                    continue
                measure_steps.setdefault(m_key(mm), []).append(
                    {"m": mm, "sc": sc, "expr": expr, "index": st["index"], "top": top,
                     "freezes": list(freezes.get(m_key(mm), []))})
                info["targets"].add(mm["name"])
    for st in loose:
        target = mdx_map.assignment_target(st["text"])
        info = {"reasons": [], "dims": {}, "measures": set(), "writes": set(), "text": st["text"].lower()}
        try:
            sc = subcube(Translator(spec), spec, target)
        except Unsupported:
            sc = None
        # a readable target says everything through its subcube, like a SCOPE around THIS =
        refuse(info, "value assignment outside SCOPE", sc, unread=sc is None, target="" if sc is not None else target)
        out["loose"][st["index"]] = refused_fields(info)
    # measure chains
    bad_measures = {}
    calc_reads = spec.get("_calc_reads") or {}
    # a format overwrites no value, so only the value assignments of the items count
    first_utility = {d: min(v) for d, v in ((d, [s["index"] for items in mem.values() for s in items if "format" not in s])
                                            for d, mem in group_items.items()) if v}
    for key, steps in measure_steps.items():
        m = steps[0]["m"]
        base = f"{m['name']} Base"
        prev = base
        built = []
        try:
            for i, s in enumerate(steps):
                for dname, first in first_utility.items():
                    if s["index"] > first:  # a step never names a utility member: that one is refused or an item
                        raise Unsupported(f"assignment after the [{dname}] assignments: in MD it also overwrites the "
                                          "time calculations of the measure (pass order); move it before them")
                name = m["name"] if i == len(steps) - 1 else f"{m['name']} Step {i + 1}"
                dax, pats, notes, reads, self_reads = step_measure(spec, s, prev, m)
                check_reads(self_reads, s, steps[i + 1:])
                via = sorted(r for r in reads if m["name"] in closure(calc_reads, r))
                if via:
                    raise Unsupported(f"reads {', '.join(f'[{v}]' for v in via)}, a calculated measure that "
                                      f"depends on [{m['name']}] itself (fine in MD, circular in DAX)")
                built.append({"name": name, "dax": dax, "index": s["index"], "top": s["top"], "patterns": pats,
                              "notes": notes, "reads": reads})
                prev = name
        except Unsupported as e:
            bad_measures[m["name"]] = (s["top"], e.reason)
            continue
        out["steps"][m["name"]] = {"base": base, "steps": built, "measure": m,
                                   "limits": sorted({x["text"] for x in limits})}
    # cycles between chains, also through calculated measures (DAX measures cannot reference each other circularly)
    deps = {n: set().union(*[closure(calc_reads, r) | {r} for st in c["steps"] for r in st["reads"]] or [set()])
            for n, c in out["steps"].items()}
    for n in list(out["steps"]):
        if reaches(deps, n, n):
            c = out["steps"].pop(n)
            bad_measures[n] = (c["steps"][0]["top"], "assignments reference each other in a cycle (circular in DAX)")
    for n, c in out["steps"].items():
        hit = reads_limit(spec, c, limits, calc_reads)
        if hit and n not in bad_measures:
            bad_measures[n] = (c["steps"][0]["top"], f"reads the cells of {hit}, which a refused assignment changes")
    for n in tainted:
        if n in out["steps"] and n not in bad_measures:
            bad_measures[n] = (out["steps"][n]["steps"][0]["top"],
                               "a SCOPE that may assign it is not convertible (see its reason)")
    spread = True
    while spread:
        spread = False
        for n, c in out["steps"].items():
            reads = set().union(*[closure(calc_reads, r) | {r} for st in c["steps"] for r in st["reads"]] or [set()])
            hit = sorted((reads & set(bad_measures)) - {n})
            if hit and n not in bad_measures:
                bad_measures[n] = (c["steps"][0]["top"], f"reads [{hit[0]}], which is not converted")
                spread = True
    for n, (top, reason) in bad_measures.items():
        out["steps"].pop(n, None)
        block_info[top]["reasons"].append(f"[{n}]: {reason}")
        # every other block that assigns this measure is not applied either
        for k, steps in measure_steps.items():
            if steps[0]["m"]["name"] == n:
                for s in steps:
                    if s["top"] != top:
                        block_info[s["top"]]["reasons"].append(
                            f"[{n}] is not converted (another assignment on it is not convertible)")
    for st in (s for c in out["steps"].values() for s in c["steps"]):
        bi = block_info[st["top"]]
        bi["patterns"].update(st["patterns"])
        bi["notes"] += [x for x in st["notes"] if x not in bi["notes"]]
    # utility dimensions -> calculation groups (not at all when one statement on its members is refused)
    for dname, members in group_items.items():
        try:
            if dname in group_failed:
                raise Unsupported(f"[{dname}] is not converted: a statement on one of its members is not "
                                  f"convertible ({group_failed[dname]})")
            g = utility_group(spec, dname, utility[dname], members)
            out["groups"].append(g)
            for it in g["items"]:
                for top in it["tops"]:
                    bi = block_info[top]
                    bi["patterns"].update(it["patterns"])
                    bi["notes"] += [x for x in it["notes"] if x not in bi["notes"]]
        except Unsupported as e:
            for items in members.values():
                for s in items:
                    block_info[s["top"]]["reasons"].append(e.reason)
                    # no group: every member it would have filled stays empty in the model
                    add_cells(block_info[s["top"]]["dims"], dname,
                              {mdx_map.key_text(k) for k, steps in members.items()
                               if any("format" not in x for x in steps)} - {mdx_map.key_text(utility[dname]["default"])})
    for top in order:
        info = block_info[top]
        if info.get("lost") and not info["targets"] and not info["patterns"]:
            info["reasons"].append("cell property assignment with nothing else to convert in the SCOPE")
        stmt_text = next(b for b in blocks if b.get("index") == top)
        original = scope_text(stmt_text)
        obj = f"SCOPE #{top}"
        if info["reasons"]:
            out["results"][top] = result("SCOPE", obj, LEVEL_C, "manual", "measure", original=original,
                                         reason="; ".join(dict.fromkeys(info["reasons"])),
                                         notes=SCOPE_C_NOTES) | refused_fields(info)
        else:
            parts = [f"-- measure [{s['name']}] (statement #{s['index']})\n{s['dax']}"
                     for c in out["steps"].values() for s in c["steps"] if s["top"] == top]
            parts += [f"-- calculation item {g['table']}[{it['name']}]\n{it['dax']}"
                      for g in out["groups"] for it in g["items"] if top in it["tops"]]
            out["results"][top] = result("SCOPE", obj, LEVEL_B, "pattern",
                                         "measure steps / calculation items (" + ", ".join(sorted(info["targets"]))
                                         + ")", original=original, patterns=sorted(info["patterns"]),
                                         notes=info["notes"], dax="\n\n".join(parts) or None)
    return out


def refused_fields(info):
    """What a refused statement leaves for the dependency rule of mdx_map.script_dependencies."""
    return {"refused_dims": {d: k if k is None else sorted(k) for d, k in info["dims"].items()},
            "refused_measures": sorted(info["measures"]), "refused_writes": sorted(info["writes"])}


SCOPE_C_NOTES = ["MD evaluates assignments in script order; the converter only rewrites them when every assignment "
                 "on the measure has a proven DAX equivalent. Otherwise materialize the values in ETL or rewrite "
                 "the measure by hand and validate it per level (validate_scope.py)."]


def script_default(spec, attr):
    """(known, default): `known` is False when an ALTER CUBE default member cannot be read (a dynamic expression, a
    quoted string, an unknown member), since it may be the default of any attribute. `default` is (by, lower-cased
    value) of the last default the script sets on the attribute, None when it sets none."""
    tr = Translator(spec)
    default = None
    for text in spec.get("_script_defaults") or []:
        try:
            node = parse(text)
            r = tr.resolve(node.a[0]) if node.t == "path" else None
        except Unsupported:
            r = None
        if r is None or r.kind != "member":
            return False, None
        if r.attr["table"] == attr["table"] and r.attr["column"] in (attr.get("below") or []):
            return False, None    # a default below the attribute: it may lie in the member the SCOPE names
        if (r.attr["table"], r.attr["column"]) == (attr["table"], attr["column"]):
            default = ("key" if r.by == "key" else "name"), str(r.value).lower()
    return True, default


def add_cells(cells, dname, keys):
    """Note refused cells of a dimension: `keys` are members, None any cell of it."""
    cells[dname] = None if keys is None or cells.get(dname, ()) is None else set(cells.get(dname, ())) | keys


def default_keys(spec, dname, u):
    """(key_text() of the default members of a utility dimension, certain): the member with the fact rows and those the
    script sets. Defaults of other dimensions do not count. `certain` is False when a default of this dimension cannot
    be read: a dynamic expression whose ALTER CUBE names the dimension, a member of another attribute, an unknown
    caption."""
    tr = Translator(spec)
    keys, certain = {mdx_map.key_text(u["default"])}, True
    members = (u.get("members") or {}).items()
    for text in spec.get("_script_defaults") or []:
        try:
            node = parse(text)
            r = tr.resolve(node.a[0]) if node.t == "path" else None
        except Unsupported:
            r = None
        if r is None or r.kind != "member":
            if r is None and any(text in a and dname in mdx_map.mentioned_utility(spec, a)
                                 for a in spec.get("_script_alters") or []):
                certain = False
            continue
        if str(r.attr.get("table")).lower() != str(u.get("table")).lower():
            continue
        found = []
        if r.attr.get("utility") or r.attr.get("usage") == "CalcItem":
            found = [r.value] if r.by == "key" else [k for k, c in members if str(c).lower() == str(r.value).lower()]
        keys |= {mdx_map.key_text(k) for k in found}
        certain = certain and bool(found)
    return keys, certain


def on_default(spec, sc, utility):
    """The one utility member of subcube sc may be a default member. Its cells are what every measure shows, so an
    assignment there changes the measures, not only the item."""
    p = next(q for q in sc.parts.values() if utility_of(q, utility))
    dname = utility_of(p, utility)
    keys, certain = default_keys(spec, dname, utility[dname])
    by_caption = caption_part(sc, utility)
    values = [by_caption[1]] if by_caption else p.values
    return not certain or bool({mdx_map.key_text(v) for v in values} & keys)


def member_limit(p):
    """A refused statement that stays on the cells of part p: `text` for the report, `tokens` to find what reads them."""
    tokens = {p.a["table"].lower(), p.a["column"].lower()} | set(p.path)
    if p.by != "key":
        tokens |= {str(v).lower() for v in p.values}
    return {"text": f"'{p.a['table']}'[{p.a['column']}] = " + ", ".join(sorted(str(v) for v in p.values)),
            "tokens": sorted(tokens)}


def canon(p, value):
    """Member value as compared with a default: names without case, numeric keys without leading zeros."""
    v = str(value).lower()
    return str(int(v)) if p.by == "key" and p.a.get("key_numeric") and v.isdigit() else v


def off_default_member(spec, sc):
    """member_limit() when the subcube lies only on cells of a calculated member the script creates on a dimension, or
    of a non-default member of a non-aggregatable attribute with nothing above it, else None. Neither rolls up into
    other members, so an assignment there cannot write to other cells: a refused one is reported on its own block and
    does not stop the assignments of the measures elsewhere (reads_limit covers reading those cells). Anything not
    proven stays None: an unreadable default, a default in another form than the SCOPE names, other members of the
    same dimension in the subcube (a set is a union, not an intersection). A default member set in a role is not
    considered: for that role the member is the default."""
    parts = list(sc.parts.values())
    for p in parts:
        if p.kind != "members" or not p.values:
            continue
        if any(q is not p and q.dim is p.dim and q.kind == "members" for q in parts):
            return None
        values = {canon(p, v) for v in p.values}
        if p.a.get("usage") == "CalcItem":
            known, default = script_default(spec, p.a)
            if not known or (default is not None and default[1] in values):
                return None
            if all((p.a["table"].lower(), v) in (spec.get("_script_members") or ()) for v in values):
                return member_limit(p)
            continue
        if p.a.get("is_aggregatable", True) or set(p.a.get("overwrite") or []) - set(p.a.get("below") or []):
            continue
        known, default = script_default(spec, p.a)
        if not known:
            return None
        if default is None and p.by == "key" and p.a.get("default_key") is not None:
            default = ("key", str(p.a["default_key"]).lower())
        if default is not None and default[0] == p.by and canon(p, default[1]) not in values:
            return member_limit(p)
    return None


def reads_limit(spec, chain, limits, calc_reads):
    """Text of the first limit whose cells the chain may read. A refused assignment changes those cells and the
    expression sees the final state of the script, so a read of them is wrong on the measure's own cells. Decided on
    the text of the steps and of the calculated measures they read: a false hit only keeps the measure unconverted."""
    mdx_text = spec.get("_calc_mdx") or {}
    names = {chain["measure"]["name"]}
    for st in chain["steps"]:
        names |= st["reads"]
    for n in list(names):
        names |= closure(calc_reads, n)
    text = " ".join([st["dax"] for st in chain["steps"]] + [mdx_text.get(n, "") for n in names]).lower()
    text += " ".join(v.lower() for k, v in (spec.get("_set_mdx") or {}).items() if k in text)
    return next((x["text"] for x in limits if any(t in text for t in x["tokens"])), None)


def scope_text(blk):
    return blk["scope"]["text"] + ";\n" + ";\n".join(
        (c["scope"]["text"] if c.get("kind") == "scope_block" else c["text"]) for c in mdx_map.flatten(blk)) + \
        ";\nEND SCOPE"


def m_key(m):
    return m["name"]


def has_arithmetic(node):
    if node.t == "bin" and node.a[0] in ("+", "-", "*", "/", "^"):
        return True
    if node.t == "un" and node.a[0] == "-":
        return True
    for x in node.a:
        if isinstance(x, Node) and has_arithmetic(x):
            return True
        if isinstance(x, list) and any(isinstance(y, Node) and has_arithmetic(y) for y in x):
            return True
    return False


def closure(graph, start):
    """Everything start reaches in graph (a dict of sets), not including start unless it is on a cycle."""
    seen, todo = set(), list(graph.get(start, ()))
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += list(graph.get(x, ()))
    return seen


def reaches(deps, start, target, seen=None):
    seen = seen or set()
    for d in deps.get(start, ()):
        if d == target:
            return True
        if d not in seen and d in deps:
            seen.add(d)
            if reaches(deps, d, target, seen):
                return True
    return False


def utility_of(p, utility):
    """Utility dimension of part p, also for another attribute of the dimension and when a member of the dimension is
    named by its caption (it resolves as a calculation item; a member the script creates there has another caption and
    is not one), else None."""
    attrs = (p.dim or {}).get("attributes") or {} if p.a.get("usage") != "CalcItem" else {}
    for dname, u in utility.items():
        if p.a.get("utility") == dname or any(a.get("utility") == dname for a in attrs.values()):
            return dname
        if p.a.get("usage") == "CalcItem" and str(p.a.get("table")).lower() == str(u.get("table")).lower():
            captions = {str(c).lower() for c in (u.get("members") or {}).values()}
            if not captions or {str(v).lower() for v in p.values or ()} & captions:
                return dname
    return None


def utility_part(sc, utility):
    """(dimension, member key) when the subcube names one member of one utility dimension, None when it restricts
    none; any other restriction of a utility dimension cannot become a calculation item."""
    named = [(utility_of(p, utility), p) for p in sc.parts.values()]
    named = [(d, p) for d, p in named if d]
    if len({d for d, _ in named}) > 1:
        raise Unsupported("SCOPE on more than one utility dimension")
    for dname, p in named:
        if len(named) > 1 or not p.a.get("utility") or p.kind != "members" or p.by != "key" or len(p.values) != 1:
            raise Unsupported(f"SCOPE on [{dname}] other than one member by key")
        return dname, next(iter(p.values))
    return None


def caption_part(sc, utility):
    """(dimension, member key) when the subcube restricts a utility dimension only by the caption of one of its members,
    the same cells as utility_part() by key, else None: a caption several members share says no one member."""
    named = [(d, p) for d, p in ((utility_of(p, utility), p) for p in sc.parts.values()) if d]
    if len(named) != 1 or named[0][1].kind != "members" or len(named[0][1].values or ()) != 1:
        return None
    dname, p = named[0]
    if p.a.get("usage") != "CalcItem" and (not p.a.get("utility") or p.by == "key"):
        return None
    caption = str(next(iter(p.values))).lower()
    keys = [k for k, c in (utility[dname].get("members") or {}).items() if str(c).lower() == caption]
    return (dname, keys[0]) if len(keys) == 1 else None


# ---------------------------------------------------------------- one measure step


def step_measure(spec, s, prev, m):
    """DAX of one assignment step on a physical measure."""
    sc, expr = s["sc"], s["expr"]
    tr = Translator(spec, "custom_member")
    cond = Cond(tr, spec, sc)
    text = re.sub(r"\bTHIS\b", "[Measures].CurrentMember", expr, flags=re.I)
    reads, self_reads = set(), []
    if re.fullmatch(r"\s*NULL\s*", text, re.I):
        subtree = [p for p in sc.parts.values() if p.kind == "subtree"]
        if subtree:
            return null_subtree(tr, cond, subtree, prev, m), ["THIS = NULL on Descendants() -> KEEPFILTERS(NOT ...)"], \
                [], reads, []
        value = "BLANK()"
        g = cond.grain()
        if len(g) == 1 and g[0].kind == "members" and not g[0].a.get("below") and not s["freezes"] and \
                (m.get("aggregate") or "").lower() in ("sum", "count") and m.get("group") and \
                len([p for p in sc.parts.values() if p.kind in ("members", "level", "subtree")
                     and cond.aggregatable(p)]) == 1:
            # null-out of members of a key-level attribute of an additive measure = drop those members
            body = f"CALCULATE({mref(prev)}, KEEPFILTERS(NOT {cond.col(g[0])} IN {{{cond.values(g[0])}}}))"
            cells = cond.cell_conditions()
            dax = f"IF({' && '.join(cells)},\n    {body},\n    {mref(prev)})" if cells else body
            tr.use("THIS = NULL on members -> KEEPFILTERS(NOT ...)", LEVEL_B,
                   "Null-out of members at the most detailed level of their dimension for a Sum/Count measure: the "
                   "members are removed from the filter, so their parents and totals exclude them, as in MD.")
            return dax, tr.patterns, tr.notes, reads, []
    else:
        self_reads = same_measure_reads(tr, parse(text), m)
        value = tr.translate(text)
        reads = {r for r in measure_refs(spec, value) if r != m["name"]}
        value = replace_measure(value, m["name"], mref(prev)).replace(mdx_map.CURRENT_MEASURE, mref(prev))
    if not m.get("group"):
        # calculated measure: MD evaluates it per cell; the assignment applies only to cells at the subcube's
        # granularity (measured: no aggregation above it, cells below keep the formula)
        if s["freezes"]:
            raise Unsupported("FREEZE on a calculated measure")
        test = cond.cell_in() + [f"NOT ({c})" for c in cond.below_grain()]
        dax = f"IF({' && '.join(test)},\n    {indent(value)},\n    {mref(prev)})" if test else value
        tr.use("SCOPE assignment on a calculated measure -> override at the subcube's granularity", LEVEL_B,
               "Calculated measures are not aggregated in MD: the assignment replaces the formula only in cells at "
               "the subcube's granularity (level current, filter not below it); other cells keep the formula.")
        return dax, tr.patterns, tr.notes, reads, self_reads
    aggx = AGGX.get((m.get("aggregate") or "sum").lower())
    if aggx is None and cond.grain():
        raise Unsupported(f"measure aggregate {m.get('aggregate')} cannot be re-aggregated above the SCOPE grain")
    dax = step_dax(cond, value, mref(prev), aggx or "SUMX")
    for fz, before, _ in s["freezes"]:
        fcond = Cond(tr, spec, fz)
        fc = fcond.cell_in() + [f"NOT ({c})" for c in fcond.below_grain()]  # MD freezes the subcube's cells only
        frozen = prev_name(m, before)
        dax = f"IF({' && '.join(fc)},\n    {mref(frozen)},\n    {indent(dax)})"
    tr.use("SCOPE assignment -> measure step", LEVEL_B,
           "Assignment = a step of the measure: outside the subcube the previous step, at the subcube's granularity "
           "the expression, above it the cells at that granularity aggregated with the measure's aggregate function, "
           "below it the previous step (MD keeps lower cells). DAX has no member levels: a cell counts as below the "
           "granularity when its filter covers only part of the rows of a granularity member (some days of a "
           "month). Limits: a filter on an unrelated attribute of the same table (weekday, color) also covers part "
           "of a member and keeps the previous step, where MD evaluates the expression; several selected members of "
           "a non-aggregatable attribute (no All member in MD) are not a cell of the subcube; several selected "
           "members of a hierarchy count as its All member (like an MDX subselect, not like a WHERE set).")
    return dax, tr.patterns, tr.notes, reads, self_reads


def prev_name(m, n_steps_before):
    return f"{m['name']} Base" if n_steps_before == 0 else f"{m['name']} Step {n_steps_before}"


def null_subtree(tr, cond, parts, prev, m):
    if (m.get("aggregate") or "").lower() not in ("sum", "count"):
        raise Unsupported("THIS = NULL on Descendants() for a non-additive measure")
    flts = [f"KEEPFILTERS(NOT {cond.col(p)} IN {{{cond.values(p)}}})" for p in parts]
    rest = Cond(tr, cond.spec, Subcube(cond.sc.measures, {k: p for k, p in cond.sc.parts.items()
                                                           if p.kind != "subtree"}))
    if rest.grain() or rest.row_conditions():
        raise Unsupported("Descendants() combined with other member restrictions")
    tests = rest.cell_conditions()
    body = f"CALCULATE({mref(prev)}, {', '.join(flts)})"
    return f"IF({' && '.join(tests)}, {body}, {mref(prev)})" if tests else body


def measure_refs(spec, dax):
    names = {m["name"] for m in spec["measures"].values() if m.get("name")}
    return {n for n in names if re.search(r"(?<!')" + re.escape(mref(n)), dax)}


def replace_measure(dax, name, new):
    """Replace measure references [name] (not column references 'Table'[name])."""
    return re.sub(r"(?<!')" + re.escape(mref(name)), lambda _: new, dax)


NAV_PROPS = {"PARENT", "PREVMEMBER", "NEXTMEMBER", "LAG", "LEAD", "FIRSTCHILD", "LASTCHILD", "FIRSTSIBLING",
             "LASTSIBLING"}
NAV_CALLS = {"PARALLELPERIOD", "ANCESTOR", "COUSIN", "OPENINGPERIOD", "CLOSINGPERIOD", "YTD", "QTD", "MTD",
             "PERIODSTODATE", "DESCENDANTS"}
ANY = "*"


def same_measure_reads(tr, node, m):
    """Cells at which the expression reads the target measure itself: a list of reads, each a list of
    (attr id, value, by) coordinates (value ANY = some member of that attribute), or the string "nav" for a read
    through member navigation (Parent, ParallelPeriod, PrevMember, ...) whose coordinates are not known."""
    out = []

    def is_nav(n):
        if n.t == "prop" and n.a[1] in NAV_PROPS:
            return True
        if n.t == "call" and n.a[0] in NAV_CALLS:
            return True
        return any(is_nav(x) for x in n.a if isinstance(x, Node)) or any(
            is_nav(y) for x in n.a if isinstance(x, list) for y in x if isinstance(y, Node))

    def coords(items):
        mem, meas, nav = [], [], False
        for it in items:
            if it.t == "path":
                r = tr.resolve(it.a[0])
                if r.kind == "measure":
                    meas.append(r.m)
                elif r.kind == "member":
                    mem.append(((r.attr["table"], r.attr["column"]), str(r.value), "key" if r.by == "key" else "name"))
            elif it.t == "prop" and it.a[1] == "CURRENTMEMBER" and it.a[0].t == "path" and \
                    [p[1].lower() for p in it.a[0].a[0]] == ["measures"]:
                continue  # [Measures].CurrentMember = the cell's own measure
            elif is_nav(it):
                nav = True
        return mem, meas, nav

    def own_measure(meas):
        return not meas or any(x is m for x in meas)

    def rec(n):
        if n is None:
            return
        if n.t == "tuple" or n.t == "path" or n.t == "prop" and n.a[1] in NAV_PROPS | {"CURRENTMEMBER"}:
            items = n.a[0] if n.t == "tuple" else [n]
            mem, meas, nav = coords(items)
            if own_measure(meas) and (mem or nav):
                out.append("nav" if nav else mem)
            return
        if n.t == "call" and n.a[0] in ("SUM", "AGGREGATE") and n.a[1]:
            args = n.a[1]
            if len(args) == 1 or (args[1].t == "path" and own_measure(coords([args[1]])[1])):
                try:
                    a, _, _ = tr.member_set(args[0])
                    out.append([((a["table"], a["column"]), ANY, "key")])
                except Unsupported:
                    out.append("nav")
            return
        if n.t == "call" and n.a[0] in NAV_CALLS:
            out.append("nav")
            return
        for x in n.a:
            if isinstance(x, Node):
                rec(x)
            elif isinstance(x, (list, tuple)):
                for y in x:
                    if isinstance(y, Node):
                        rec(y)
                    elif isinstance(y, tuple):
                        for z in y:
                            if isinstance(z, Node):
                                rec(z)

    rec(node)
    return out


def may_contain(sc, cell):
    """Can the read cell (attr id -> (by, values)) lie inside subcube sc? Conservative: unknown = yes."""
    for aid, q in sc.parts.items():
        got = cell.get(aid)
        if got is None:
            continue
        by, vals = got
        if q.kind == "all":
            return False
        if q.kind == "members" and q.by == by and ANY not in vals and not ({str(x) for x in q.values} & vals):
            return False
    return True


def check_reads(reads, s, later):
    """Reads of the same measure at other coordinates use the previous step. Exact only when (1) the read cells lie
    outside this assignment's own subcube (MD would evaluate them recursively in the same pass) and (2) no later
    assignment on that measure can change them. A read cell takes the tuple's members and, for every other attribute,
    the coordinate of the current cell (which lies in this assignment's subcube)."""
    own = {}
    for p in s["sc"].parts.values():
        if p.kind == "members":
            own[p.id] = (p.by, {str(v) for v in p.values})
    for tup in reads:
        if tup == "nav":
            raise Unsupported("reads the assigned measure through member navigation (Parent, ParallelPeriod, ...): "
                              "MD evaluates those cells in the same pass, recursively")
        cell = dict(own)
        for aid, v, by in tup:
            cell[aid] = (by, {v})
        if all(own.get(aid) == (by, {v}) for aid, v, by in tup):
            continue  # only the cell's own coordinates = THIS (previous pass by definition)
        if may_contain(s["sc"], cell):
            raise Unsupported("reads cells of the assigned measure inside its own subcube (recursive in MD)")
        for t in later:
            if may_contain(t["sc"], cell):
                raise Unsupported(f"reads cells of the same measure that a later assignment (statement "
                                  f"#{t['index']}) may change (script order dependency)")


# ---------------------------------------------------------------- utility dimension -> calculation group


def utility_group(spec, dname, u, members):
    """One calculation item per member: the default member = SELECTEDMEASURE(), the others start empty (no data)
    and get their assignments as steps."""
    names = u.get("members") or {}
    keys = sorted(set(names) | set(members) | {u["default"]}, key=lambda k: (not str(k).lstrip("-").isdigit(),
                                                                            int(k) if str(k).lstrip("-").isdigit()
                                                                            else 0, str(k)))
    if not names:
        raise Unsupported(f"member names of [{dname}] are not known (run check_sql.py, then convert again)")
    ms = [m for m in spec["measures"].values() if m.get("group")]
    agg_switch = {}
    for m in ms:
        agg_switch.setdefault(AGGX.get((m.get("aggregate") or "sum").lower(), "?"), []).append(m["name"])
    items = []
    for k in keys:
        nm = names.get(str(k))
        if nm is None:
            raise Unsupported(f"member &[{k}] of [{dname}] not found in the dimension data")
        steps = members.get(str(k), [])
        # measures of groups unrelated to the dimension show the same value on every member (IgnoreUnrelated)
        unrelated = [m["name"] for m in ms if dname not in (m.get("dimensions") or [dname])]
        if str(k) == str(u["default"]):
            value = "SELECTEDMEASURE()"
        elif unrelated:
            value = f"IF(ISSELECTEDMEASURE({', '.join(mref(n) for n in unrelated)}), SELECTEDMEASURE())"
        else:
            value = "BLANK()"
        fmt = None
        pats, notes, tops = set(), [], set()
        calc_value, expand, arithmetic, ptd = value, False, False, False
        grain_test = grain_expr = None
        for s in steps:
            tops.add(s["top"])
            if "format" in s:
                fmt = s["format"]
                continue
            tr = Translator(dict(spec, _ptd_iterate=True), "calc_item")
            cond = Cond(tr, spec, Subcube(None, {i: p for i, p in s["sc"].parts.items()
                                                 if p.a.get("utility") != dname}))
            text = re.sub(r"\bTHIS\b", "[Measures].CurrentMember", s["expr"], flags=re.I)
            text = re.sub(r"(\[" + re.escape(dname) + r"\]\.\[" + re.escape(u["attribute"]) + r"\])\.&\[([^\]]+)\]",
                          lambda mm: f"{mm.group(1)}.[{names[mm.group(2)]}]" if mm.group(2) in names
                          else mm.group(0), text, flags=re.I)
            expr = tr.translate(text)
            arithmetic = arithmetic or has_arithmetic(parse(text))
            ptd = ptd or bool(re.search(r"PeriodsToDate|\b[YQM]TD\s*\(", text, re.I))
            if cond.grain():
                # calculated measures (measured on MD): at the grain the cell is assigned like any other (expression
                # per cell), above it the formula runs on the transformed stored measures (expanded in the apply
                # step), below it the formula on their previous values (the same expansion)
                expand = True
                grain_test = " && ".join(cond.cell_in() + [f"NOT ({c})" for c in cond.below_grain()])
                grain_expr = Translator(spec, "calc_item").translate(text)
            else:
                # calculated measures: the expression per cell (measured on MD), period-to-date as one filter
                calc_value = step_dax(cond, Translator(spec, "calc_item").translate(text), calc_value)
            if cond.grain():
                bad = [x for x in agg_switch if x == "?"]
                if bad:
                    raise Unsupported("utility item with a SCOPE grain over measures whose aggregate cannot be "
                                      "re-aggregated (" + ", ".join(sorted(agg_switch["?"])) + ")")
                branches = [f"ISSELECTEDMEASURE({', '.join(mref(n) for n in names_)}), "
                             f"{indent(step_dax(cond, expr, value, fn))}"
                             for fn, names_ in agg_switch.items() if fn != "SUMX"]
                default = step_dax(cond, expr, value, "SUMX" if "SUMX" in agg_switch or len(agg_switch) != 1
                                   else next(iter(agg_switch)))
                value = ("SWITCH(TRUE(),\n    " + ",\n    ".join(branches) + ",\n    " + indent(default) + ")"
                         if branches else default)
            else:
                value = step_dax(cond, expr, value)
            pats |= set(tr.patterns)
            notes += [x for x in tr.notes if x not in notes]
        calc = [m["name"] for m in spec["measures"].values() if not m.get("group") and m.get("name")]
        if steps and calc and not expand and str(k) != str(u["default"]):
            timed = sorted(spec.get("_time_calc") or []) if ptd else []
            texts = sorted(spec.get("_text_measures") or []) if arithmetic else []
            per_cell = [n for n in calc if n not in timed and n not in texts]
            branches = []
            if timed:
                branches.append(f"ISSELECTEDMEASURE({', '.join(mref(n) for n in timed)}), BLANK()")
                notes.append("Calculated measures that navigate time themselves (" + ", ".join(f"[{n}]" for n in timed)
                             + ") return BLANK() in this item: MD evaluates them per member of the period; not "
                             "reproduced (task).")
            if texts:
                branches.append(f"ISSELECTEDMEASURE({', '.join(mref(n) for n in texts)}), BLANK()")
                notes.append("Text measures return BLANK() here: the arithmetic is an error cell in MD and would "
                             "fail the whole DAX query.")
            if per_cell:
                branches.append(f"ISSELECTEDMEASURE({', '.join(mref(n) for n in per_cell)}),\n        "
                                + calc_value.replace("\n", "\n        "))
            value = "SWITCH(TRUE(),\n    " + ",\n    ".join(branches) + ",\n    " + indent(value) + ")"
        pats.add("utility dimension member -> calculation item")
        items.append({"name": nm, "key": k, "dax": value, "format": fmt, "patterns": sorted(pats), "notes": notes,
                      "tops": tops, "assigned": any("format" not in s for s in steps), "expand": expand, "grain_test": grain_test, "grain_expr": grain_expr})
    notes = [f"[{dname}] has data only on its default member; its other members are filled by SCOPE assignments. "
             "It becomes a calculation group with the same table and column name (reports keep slicing by it); "
             "the dimension table and its relationship are removed. The SCOPEs assign stored measures "
             "only (calculated members are not part of Measures.Members); MD evaluates a calculated measure with its "
             "formula on the transformed stored measures. The apply step therefore gives every converted calculated "
             "measure its own branch in each item: its formula with every stored measure wrapped in "
             "CALCULATE(<measure>, <this item>)."]
    if any("PeriodsToDate" in p for it in items for p in it["patterns"]):
        notes.append("Period-to-date items use DATESYTD/QTD/MTD. For a measure that a SCOPE assigns at a month or "
                     "year granularity, a period-to-date ending on the last day of a month (or in the last month of "
                     "the year) covers that whole period, so DAX returns the assigned value where MD aggregates the "
                     "lower cells; check those cells (validate_scope.py shows them).")
    return {"dimension": dname, "table": u["table"], "column": u["column"], "items": items, "notes": notes}
