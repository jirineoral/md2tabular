"""Run every generated partition query against SQL Server and verify sortByColumn uniqueness.

Usage: python check_sql.py <out_dir> --server "(localdb)\\MSSQLLocalDB" --database AdventureWorksDW2022
Writes <out_dir>/sql-checks.json and prints a summary.
"""
import argparse
import json
import os
import re
import sys

import pyodbc


def extract_queries(tmdl_dir):
    out = {}
    for fn in os.listdir(os.path.join(tmdl_dir, "tables")):
        s = open(os.path.join(tmdl_dir, "tables", fn), encoding="utf-8").read()
        tname = re.match(r"(?:///.*\n)*table (.+)", s).group(1).strip()
        if tname.startswith("'"):
            tname = tname[1:-1].replace("''", "'")
        for i, m in enumerate(re.finditer(r"query = ```\n(.*?)\n\t*```", s, re.S)):
            key = tname if i == 0 else f"{tname}#{i + 1}"
            out[key] = "\n".join(line.lstrip("\t") for line in m.group(1).splitlines())
    return out


def writeback_column(columns, source_column):
    """The column of a writeback table that holds the writes of a measure. SSAS names it `<source column>_<n>`."""
    hits = [c for c in columns if re.fullmatch(re.escape(source_column) + r"_\d+", c, re.I)]
    return hits[0] if len(hits) == 1 else None


def writeback_sums(cur, ir):
    """measure name -> {table, column, abs_sum, rows} for the stored measures of measure groups with writeback
    partitions: the sum of |value| over the writeback table (the most the writes can move any cell of a Sum
    measure) and the number of write rows. `error` instead when the table or the column cannot be read."""
    out = {}
    for cube in ir["cubes"]:
        for g in cube["measure_groups"]:
            for p in g["partitions"]:
                if p.get("type") != "Writeback" or not p.get("db_table"):
                    continue
                t = p["db_table"]
                try:
                    cols = [r[3] for r in cur.columns(table=t)]
                    cur.execute(f"SELECT COUNT_BIG(*) FROM [{t}]")
                    rows = cur.fetchone()[0]
                except Exception as ex:
                    for m in g["measures"]:
                        out[m["name"]] = {"table": t, "error": str(ex)[:300]}
                    continue
                for m in g["measures"]:
                    src = ((m.get("source") or {}).get("binding") or {}).get("column")
                    col = writeback_column(cols, src) if src else None
                    if col is None:
                        out[m["name"]] = {"table": t, "error": f"no writeback column for {src!r}"}
                        continue
                    try:
                        cur.execute(f"SELECT SUM(ABS(CAST([{col}] AS float))) FROM [{t}]")
                        out[m["name"]] = {"table": t, "column": col, "rows": rows,
                                          "abs_sum": float(cur.fetchone()[0] or 0)}
                    except Exception as ex:
                        out[m["name"]] = {"table": t, "error": str(ex)[:300]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--server", default=r"(localdb)\MSSQLLocalDB")
    ap.add_argument("--database", default="AdventureWorksDW2022")
    a = ap.parse_args()
    cn = pyodbc.connect(f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={a.server};DATABASE={a.database};"
                        "Trusted_Connection=yes;TrustServerCertificate=yes", autocommit=True)
    cur = cn.cursor()
    queries = extract_queries(os.path.join(a.out_dir, "tmdl"))
    results = {"tables": {}, "sort_checks": [], "key_checks": []}
    for t, sql in queries.items():
        try:
            cur.execute(f"SELECT COUNT_BIG(*) FROM (\n{sql}\n) AS q")
            results["tables"][t] = {"ok": True, "rows": cur.fetchone()[0]}
        except Exception as ex:
            results["tables"][t] = {"ok": False, "error": str(ex)[:500]}
    rep = json.load(open(os.path.join(a.out_dir, "conversion-report.json"), encoding="utf-8"))
    for t, col, sort in rep.get("sort_checks", []):
        if not results["tables"].get(t, {}).get("ok"):
            continue
        sql = queries[t]
        try:
            cur.execute(f"SELECT COUNT(*) FROM (SELECT [{col}] FROM (\n{sql}\n) q GROUP BY [{col}] "
                        f"HAVING COUNT(DISTINCT [{sort}]) > 1) x")
            bad = cur.fetchone()[0]
            results["sort_checks"].append({"table": t, "column": col, "sort_by": sort, "violations": bad})
        except Exception as ex:
            results["sort_checks"].append({"table": t, "column": col, "sort_by": sort, "error": str(ex)[:300]})
    results["attribute_relationships"] = []
    for chk in rep.get("attribute_relationship_checks", []):
        t = chk["table"]
        if not results["tables"].get(t, {}).get("ok"):
            continue
        try:
            cur.execute(f"SELECT COUNT(*) FROM (SELECT [{chk['from_col']}] FROM (\n{queries[t]}\n) q "
                        f"GROUP BY [{chk['from_col']}] HAVING COUNT(DISTINCT [{chk['to_col']}]) > 1) x")
            chk = dict(chk, violations=cur.fetchone()[0])
        except Exception as ex:
            chk = dict(chk, error=str(ex)[:300])
        results["attribute_relationships"].append(chk)
    # MDX navigates a user hierarchy level in hierarchy order (parent, then key); positional DAX patterns use
    # the level's key order. They agree only when sorting by key never interleaves members of different parents.
    results["hierarchy_order"] = []
    for chk in rep.get("hierarchy_order_checks", []):
        t = chk["table"]
        if not results["tables"].get(t, {}).get("ok"):
            continue
        p, c = f"[{chk['parent_sort']}]", f"[{chk['child_sort']}]"
        try:
            cur.execute(f"SELECT COUNT(*) FROM (SELECT ROW_NUMBER() OVER (ORDER BY {c}, {p}) a, "
                        f"ROW_NUMBER() OVER (ORDER BY {p}, {c}) b FROM (SELECT DISTINCT {p}, {c} "
                        f"FROM (\n{queries[t]}\n) q) d) x WHERE a <> b")
            chk = dict(chk, violations=cur.fetchone()[0])
        except Exception as ex:
            chk = dict(chk, error=str(ex)[:300])
        results["hierarchy_order"].append(chk)
    for x in results["hierarchy_order"]:
        if x.get("error"):
            print(f"  HIERARCHY ORDER CHECK FAILED {x['table']}.{x['hierarchy']} {x['child']}: {x['error'][:200]}")
        if x.get("violations"):
            print(f"  HIERARCHY ORDER {x['table']}.{x['hierarchy']}: {x['child']} under {x['parent']} - "
                  f"{x['violations']} members whose key order differs from the hierarchy order (info: the mapping "
                  "layer follows the hierarchy order like MDX; --time-shift dateadd would not)")
    # unary operators the account rollup does not convert (+ - ~ only): the sign columns raise ERROR() on them
    results["unary_operators"] = []
    for t, sql in queries.items():
        if not results["tables"].get(t, {}).get("ok"):
            continue
        for col in re.findall(r"AS \[([^\]]* Unary Operator)\]", sql):
            try:
                cur.execute(f"SELECT DISTINCT LTRIM(RTRIM([{col}])) FROM (\n{sql}\n) q")
                ops = sorted({(r[0] or "") for r in cur.fetchall()})
                bad = [o for o in ops if o not in ("", "+", "-", "~")]
                results["unary_operators"].append({"table": t, "column": col, "values": ops, "unsupported": bad})
                if bad:
                    print(f"  UNARY OPERATORS {t}[{col}]: {bad} not converted (account dimensions: the sign "
                          "columns stop the refresh with an error; other dimensions: rollup ignores them)")
            except Exception as ex:
                results["unary_operators"].append({"table": t, "column": col, "error": str(ex)[:300]})
    # custom rollup formulas (MDX per member, stored in the dimension table): translate them with mdx_map so the
    # next `cli.py convert` (same --out) can apply them to the account rollup
    results["custom_rollups"] = []
    customs = [(t, col) for t, sql in queries.items() if results["tables"].get(t, {}).get("ok")
               for col in re.findall(r"AS \[([^\]]* Custom Rollup)\]", sql)]
    import ir_fingerprint
    results["ir_fingerprint"] = ir_fingerprint.of_out_dir(a.out_dir)
    if customs:
        import gen_tmdl
        import mdx_map
        ir = json.load(open(os.path.join(a.out_dir, "md.ir.json"), encoding="utf-8"))
        mode = "merge"    # the mode `convert` used: copied dimensions have their own tables and parent-child columns
        try:
            with open(os.path.join(a.out_dir, "conversion-report.json"), encoding="utf-8") as f:
                mode = json.load(f).get("role_playing") or "merge"
        except (OSError, ValueError):
            pass
        spec = mdx_map.spec_from_generator(
            gen_tmdl.Generator(ir, options={"mdx_patterns": False, "role_playing": mode}).build())
        for t, col in customs:
            dim = next((d for d in spec["dimensions"].values() if t in d["tables"]), None)
            pc = next((x for x in (dim or {}).get("attributes", {}).values() if x.get("usage") == "Parent"), None)
            if pc is None:
                continue
            try:
                cur.execute(f"SELECT [{pc['key_column']}], [{col}] FROM (\n{queries[t]}\n) q "
                            f"WHERE [{col}] IS NOT NULL AND LTRIM(RTRIM([{col}])) <> ''")
                rows = cur.fetchall()
            except Exception as ex:
                results["custom_rollups"].append({"table": t, "column": col, "error": str(ex)[:300]})
                print(f"  CUSTOM ROLLUP {t}[{col}] query failed: {str(ex)[:200]}")
                continue
            for key, formula in rows:
                key = int(key) if hasattr(key, "is_integer") and float(key).is_integer() else key  # Decimal keys
                item = {"table": t, "column": col, "key": key if isinstance(key, (int, float)) else str(key),
                        "formula": formula}
                try:
                    tr = mdx_map.Translator(spec, "custom_member")
                    item["dax"] = tr.translate(formula)
                    item["positions"] = [[pt, pc_, x] for (pt, pc_), x in tr.positions.items()]
                except mdx_map.Unsupported as ex:
                    item["reason"] = ex.reason
                results["custom_rollups"].append(item)
                print(f"  CUSTOM ROLLUP {t} key {key}: " + ("translated" if "dax" in item else
                                                            f"not translated ({item['reason']})"))
    # utility-dimension candidates (members filled by SCOPE): member names + members that carry fact rows
    results["utility_members"] = {}
    for u in rep.get("utility_checks", []):
        # the generator passes the SQL: once confirmed, the dimension is a calculation group without a partition
        dim_sql = u.get("query") or queries.get(u["table"])
        if not dim_sql:
            continue
        try:
            cur.execute(f"SELECT DISTINCT [{u['key_column']}], [{u['name_column']}] FROM (\n{dim_sql}\n) q")
            names = {}
            for k, n in cur.fetchall():
                k = int(k) if hasattr(k, "is_integer") and float(k).is_integer() else k
                names[str(k)] = str(n)
            with_data = set()
            for ft, fk, fact_sql in u["facts"]:
                fact_sql = fact_sql or queries.get(ft)
                if not fact_sql:
                    with_data = None
                    break
                cur.execute(f"SELECT DISTINCT [{fk}] FROM (\n{fact_sql}\n) q")
                with_data |= {str(int(r[0]) if hasattr(r[0], "is_integer") and float(r[0]).is_integer() else r[0])
                              for r in cur.fetchall()}
            results["utility_members"][u["dimension"]] = {"names": names, "with_data":
                                                          sorted(with_data) if with_data is not None else None}
            print(f"  UTILITY DIMENSION {u['dimension']}: {len(names)} members, fact rows on "
                  f"{sorted(with_data) if with_data is not None else '?'}")
        except Exception as ex:
            results["utility_members"][u["dimension"]] = {"error": str(ex)[:300]}
    ir_path = os.path.join(a.out_dir, "md.ir.json")
    if os.path.exists(ir_path):
        results["writeback"] = writeback_sums(cur, json.load(open(ir_path, encoding="utf-8")))
        for k, v in results["writeback"].items():
            print(f"  WRITEBACK {k}: " + (v["error"] if "error" in v else f"{v['rows']} write rows, sum |value| {v['abs_sum']:g}"))
    bad_r = [x for x in results["attribute_relationships"] if x.get("violations")]
    json.dump(results, open(os.path.join(a.out_dir, "sql-checks.json"), "w", encoding="utf-8"), indent=1)
    print(f"attribute relationships violated by data: {len(bad_r)}/{len(results['attribute_relationships'])}")
    for x in bad_r:
        print(f"  ATTR REL {x['table']}: {x['from']} -> {x['to']} ({x['violations']} values with >1 {x['to']}; "
              "MD assigns one arbitrarily)")
    bad_t = {k: v for k, v in results["tables"].items() if not v["ok"]}
    bad_s = [x for x in results["sort_checks"] if x.get("violations") or x.get("error")]
    print(f"tables ok {len(queries) - len(bad_t)}/{len(queries)}; sort checks failing {len(bad_s)}/{len(results['sort_checks'])}")
    for k, v in bad_t.items():
        print("TABLE FAIL", k, v["error"][:300])
    for x in bad_s:
        print("SORT FAIL", x)
    return 1 if bad_t else 0


if __name__ == "__main__":
    sys.exit(main())
