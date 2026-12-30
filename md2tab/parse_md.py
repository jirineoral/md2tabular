"""Parse an SSAS Multidimensional project folder (ASSL XML: .ds, .dsv, .dim, .cube, .role, .partitions)
into a vendor-neutral intermediate representation (IR, plain dict / JSON).

The IR keeps MD semantics (dimensions, attributes, measure groups, dimension usage, MDX script);
decisions about the Tabular shape are made later in gen_tmdl.py.
"""
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

NS_ENGINE = "http://schemas.microsoft.com/analysisservices/2003/engine"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
NS_XS = "http://www.w3.org/2001/XMLSchema"
NS_MSPROP = "urn:schemas-microsoft-com:xml-msprop"
NS_MSDATA = "urn:schemas-microsoft-com:xml-msdata"


def local(tag):
    return tag.split("}")[-1]


def child(el, name):
    """First direct child with local name `name` (any namespace)."""
    if el is None:
        return None
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def children(el, name):
    if el is None:
        return []
    return [c for c in el if local(c.tag) == name]


def text(el, name, default=None):
    c = child(el, name)
    if c is None or c.text is None:
        return default
    return c.text.strip()


def xsi_type(el):
    return el.get(f"{{{NS_XSI}}}type")


def count_translations(el):
    tr = child(el, "Translations")
    return len(children(tr, "Translation")) if tr is not None else 0


def parse_xml(path):
    return ET.parse(path).getroot()


# ---------------------------------------------------------------- bindings

def parse_binding(src):
    """Return a binding dict for a <Source> element of a DataItem."""
    if src is None:
        return None
    t = xsi_type(src) or ""
    if t.endswith("ColumnBinding"):
        return {"kind": "column", "table": text(src, "TableID"), "column": text(src, "ColumnID")}
    if t.endswith("RowBinding"):
        return {"kind": "row", "table": text(src, "TableID")}
    if t.endswith("ExpressionBinding"):
        return {"kind": "expression", "expression": text(src, "Expression")}
    if t.endswith("AttributeBinding"):
        return {"kind": "attribute", "attribute": text(src, "AttributeID")}
    return {"kind": t or "unknown"}


def parse_data_item(di):
    if di is None:
        return None
    return {
        "datatype": text(di, "DataType"),
        "datasize": text(di, "DataSize"),
        "null_processing": text(di, "NullProcessing"),
        "binding": parse_binding(child(di, "Source")),
    }


def parse_data_items(parent, list_name, item_name):
    lst = child(parent, list_name)
    return [parse_data_item(x) for x in children(lst, item_name)]


# ---------------------------------------------------------------- data sources

def parse_ds(path):
    r = parse_xml(path)
    cs = text(r, "ConnectionString", "")
    parts = dict(
        (k.strip().lower(), v.strip())
        for k, v in (p.split("=", 1) for p in cs.split(";") if "=" in p)
    )
    return {
        "id": text(r, "ID"),
        "name": text(r, "Name"),
        "connection_string": cs,
        "server": parts.get("data source") or parts.get("server"),
        "database": parts.get("initial catalog") or parts.get("database"),
        "provider": parts.get("provider"),
        "impersonation": text(child(r, "ImpersonationInfo"), "ImpersonationMode"),
    }


# ---------------------------------------------------------------- DSV

XS_TYPE_MAP = {
    "xs:int": "int64", "xs:long": "int64", "xs:short": "int64", "xs:unsignedByte": "int64",
    "xs:byte": "int64", "xs:unsignedShort": "int64", "xs:unsignedInt": "int64",
    "xs:decimal": "decimal", "xs:double": "double", "xs:float": "double",
    "xs:dateTime": "dateTime", "xs:boolean": "boolean", "xs:string": "string",
    "xs:base64Binary": "binary", "xs:duration": "string", "xs:anyType": "string",
    "xs:unsignedLong": "int64", "xs:guid": "string",
}


def parse_dsv(path):
    r = parse_xml(path)
    schema = None
    for el in r.iter(f"{{{NS_XS}}}schema"):
        schema = el
        break
    tables = {}
    relationships = []
    if schema is not None:
        dataset = schema.find(f"{{{NS_XS}}}element")
        choice = dataset.find(f"{{{NS_XS}}}complexType/{{{NS_XS}}}choice")
        for tel in choice.findall(f"{{{NS_XS}}}element"):
            tid = tel.get("name")
            q = tel.get(f"{{{NS_MSPROP}}}QueryDefinition")
            t = {
                "id": tid,
                "friendly_name": tel.get(f"{{{NS_MSPROP}}}FriendlyName") or tid,
                "schema": tel.get(f"{{{NS_MSPROP}}}DbSchemaName"),
                "db_table": tel.get(f"{{{NS_MSPROP}}}DbTableName"),
                "table_type": tel.get(f"{{{NS_MSPROP}}}TableType"),
                "query": q,
                "is_named_query": q is not None,
                "data_source": tel.get(f"{{{NS_MSPROP}}}DataSourceID"),
                "columns": {},
            }
            seq = tel.find(f"{{{NS_XS}}}complexType/{{{NS_XS}}}sequence")
            for cel in (seq.findall(f"{{{NS_XS}}}element") if seq is not None else []):
                cid = cel.get("name")
                xt = cel.get("type")
                if xt is None:
                    rest = cel.find(f".//{{{NS_XS}}}restriction")
                    xt = rest.get("base") if rest is not None else "xs:string"
                t["columns"][cid] = {
                    "id": cid,
                    "db_column": cel.get(f"{{{NS_MSPROP}}}DbColumnName") or cid,
                    "friendly_name": cel.get(f"{{{NS_MSPROP}}}FriendlyName") or cid,
                    "xs_type": xt,
                    "datatype": XS_TYPE_MAP.get(xt, "string"),
                    "computed": cel.get(f"{{{NS_MSPROP}}}ComputedColumnExpression"),
                    "nullable": cel.get("minOccurs") == "0",
                }
            tables[tid] = t
        # relationships live in xs:annotation/xs:appinfo/msdata:Relationship
        for rel in schema.iter(f"{{{NS_MSDATA}}}Relationship"):
            relationships.append({
                "name": rel.get("name"),
                "parent": rel.get(f"{{{NS_MSDATA}}}parent"),
                "child": rel.get(f"{{{NS_MSDATA}}}child"),
                "parent_keys": rel.get(f"{{{NS_MSDATA}}}parentkey").split(" "),
                "child_keys": rel.get(f"{{{NS_MSDATA}}}childkey").split(" "),
                "logical": rel.get(f"{{{NS_MSPROP}}}IsLogical") == "True",
            })
        # xs:keyref based relationships (physical FKs) are also possible
        for kr in schema.iter(f"{{{NS_XS}}}keyref"):
            refer = kr.get("refer")
            sel = kr.find(f"{{{NS_XS}}}selector")
            flds = [f.get("xpath") for f in kr.findall(f"{{{NS_XS}}}field")]
            uq = None
            for u in schema.iter(f"{{{NS_XS}}}unique"):
                if u.get("name") == refer:
                    uq = u
            if uq is None or sel is None:
                continue
            ptable = uq.find(f"{{{NS_XS}}}selector").get("xpath").replace(".//", "")
            pkeys = [f.get("xpath") for f in uq.findall(f"{{{NS_XS}}}field")]
            ctable = sel.get("xpath").replace(".//", "")
            relationships.append({
                "name": kr.get("name"), "parent": ptable, "child": ctable,
                "parent_keys": pkeys, "child_keys": flds, "logical": False,
            })
    # dedupe relationships
    seen, rels = set(), []
    for x in relationships:
        k = (x["parent"], x["child"], tuple(x["parent_keys"]), tuple(x["child_keys"]))
        if k not in seen:
            seen.add(k)
            rels.append(x)
    return {
        "id": text(r, "ID"),
        "name": text(r, "Name"),
        "data_source": text(r, "DataSourceID"),
        "tables": tables,
        "relationships": rels,
    }


# ---------------------------------------------------------------- dimensions

def parse_permission_list(parent, list_name, item_name):
    out = []
    for p in children(child(parent, list_name), item_name):
        perm = {
            "id": text(p, "ID"), "name": text(p, "Name"), "role": text(p, "RoleID"),
            "read": text(p, "Read"), "write": text(p, "Write"), "process": text(p, "Process"),
            "read_definition": text(p, "ReadDefinition"),
            "allowed_row_set": text(p, "AllowedRowsExpression"),
            "attribute_permissions": [], "dimension_permissions": [], "cell_permissions": [],
        }
        if child(p, "Administer") is not None:   # only present on database permissions; kept out otherwise so
            perm["administer"] = text(p, "Administer")   # that the IR (and its fingerprint) of other projects stays
        for ap in children(child(p, "AttributePermissions"), "AttributePermission"):
            perm["attribute_permissions"].append({
                "attribute": text(ap, "AttributeID"),
                "allowed_set": text(ap, "AllowedSet"),
                "denied_set": text(ap, "DeniedSet"),
                "default_member": text(ap, "DefaultMember"),
                "visual_totals": text(ap, "VisualTotals"),
            })
        for dp in children(child(p, "DimensionPermissions"), "DimensionPermission"):
            dperm = {"cube_dimension": text(dp, "CubeDimensionID"), "read": text(dp, "Read"),
                     "attribute_permissions": []}
            for ap in children(child(dp, "AttributePermissions"), "AttributePermission"):
                dperm["attribute_permissions"].append({
                    "attribute": text(ap, "AttributeID"),
                    "allowed_set": text(ap, "AllowedSet"),
                    "denied_set": text(ap, "DeniedSet"),
                    "default_member": text(ap, "DefaultMember"),
                    "visual_totals": text(ap, "VisualTotals"),
                })
            perm["dimension_permissions"].append(dperm)
        for cp in children(child(p, "CellPermissions"), "CellPermission"):
            perm["cell_permissions"].append({"access": text(cp, "Access"), "expression": text(cp, "Expression")})
        out.append(perm)
    return out


def proactive_enabled(el):
    """True when the object carries a ProactiveCaching element that is switched on (Enabled=true)."""
    pc = child(el, "ProactiveCaching")
    return pc is not None and (text(pc, "Enabled", "false") or "").lower() == "true"


def parse_dim(path):
    r = parse_xml(path)
    dim = {
        "id": text(r, "ID"),
        "name": text(r, "Name"),
        "all_member_name": text(r, "AttributeAllMemberName"),
        "type": text(r, "Type", "Regular"),
        "file": os.path.basename(path),
        "description": text(r, "Description"),
        "unknown_member": text(r, "UnknownMember"),
        "unknown_member_name": text(r, "UnknownMemberName"),
        "dsv": text(child(r, "Source"), "DataSourceViewID"),
        "storage_mode": text(r, "StorageMode"),
        "writeback": text(r, "WriteEnabled"),
        "proactive_caching": proactive_enabled(r),
        "translations": count_translations(r),
        "attributes": [],
        "hierarchies": [],
        "permissions": parse_permission_list(r, "DimensionPermissions", "DimensionPermission"),
    }
    for a in children(child(r, "Attributes"), "Attribute"):
        att = {
            "id": text(a, "ID"),
            "name": text(a, "Name"),
            "usage": text(a, "Usage", "Regular"),
            "type": text(a, "Type", "Regular"),
            "description": text(a, "Description"),
            "key_columns": parse_data_items(a, "KeyColumns", "KeyColumn"),
            "name_column": parse_data_item(child(a, "NameColumn")),
            "value_column": parse_data_item(child(a, "ValueColumn")),
            "unary_operator_column": parse_data_item(child(a, "UnaryOperatorColumn")),
            "custom_rollup_column": parse_data_item(child(a, "CustomRollupColumn")),
            "custom_rollup_properties_column": parse_data_item(child(a, "CustomRollupPropertiesColumn")),
            "skipped_levels_column": parse_data_item(child(a, "SkippedLevelsColumn")),
            "order_by": text(a, "OrderBy", "Key"),
            "order_by_attribute": text(a, "OrderByAttributeID"),
            "visible": text(a, "AttributeHierarchyVisible", "true") == "true",
            "enabled": text(a, "AttributeHierarchyEnabled", "true") == "true",
            "optimized": text(a, "AttributeHierarchyOptimizedState", "FullyOptimized"),
            "display_folder": text(a, "AttributeHierarchyDisplayFolder"),
            "is_aggregatable": text(a, "IsAggregatable", "true") == "true",
            "default_member": text(a, "DefaultMember"),
            "all_member_name": text(a, "AttributeAllMemberName"),
            "discretization_method": text(a, "DiscretizationMethod"),
            "discretization_bucket_count": text(a, "DiscretizationBucketCount"),
            "members_with_data": text(a, "MembersWithData"),
            "naming_template": text(a, "NamingTemplate"),
            "root_member_if": text(a, "RootMemberIf"),
            "translations": count_translations(a),
            "relationships": [],
        }
        for ar in children(child(a, "AttributeRelationships"), "AttributeRelationship"):
            att["relationships"].append({
                "attribute": text(ar, "AttributeID"),
                "type": text(ar, "RelationshipType", "Flexible"),
                "cardinality": text(ar, "Cardinality", "Many"),
                "name": text(ar, "Name"),
                "visible": text(ar, "Visible", "true") == "true",
            })
        dim["attributes"].append(att)
    for h in children(child(r, "Hierarchies"), "Hierarchy"):
        hier = {
            "id": text(h, "ID"),
            "name": text(h, "Name"),
            "display_folder": text(h, "DisplayFolder"),
            "all_member_name": text(h, "AllMemberName"),
            "visible": text(h, "Visible", "true") == "true",
            "description": text(h, "Description"),
            "levels": [],
        }
        for lv in children(child(h, "Levels"), "Level"):
            hier["levels"].append({
                "id": text(lv, "ID"),
                "name": text(lv, "Name"),
                "source_attribute": text(lv, "SourceAttributeID"),
                "hide_member_if": text(lv, "HideMemberIf"),
            })
        dim["hierarchies"].append(hier)
    return dim


# ---------------------------------------------------------------- cubes

def parse_cube(path):
    r = parse_xml(path)
    cube = {
        "id": text(r, "ID"),
        "name": text(r, "Name"),
        "file": os.path.basename(path),
        "default_measure": text(r, "DefaultMeasure"),
        "translations": count_translations(r),
        "proactive_caching": proactive_enabled(r),
        "dimensions": [],
        "measure_groups": [],
        "mdx_script": "",
        "calculation_properties": [],
        "kpis": [],
        "perspectives": [],
        "actions": [],
        "permissions": parse_permission_list(r, "CubePermissions", "CubePermission"),
    }
    for d in children(child(r, "Dimensions"), "Dimension"):
        cd = {
            "id": text(d, "ID"),
            "name": text(d, "Name"),
            "dimension_id": text(d, "DimensionID"),
            "visible": text(d, "Visible", "true") == "true",
            "translations": count_translations(d),
            "attributes": {},
            "hierarchies": {},
        }
        for a in children(child(d, "Attributes"), "Attribute"):
            cd["attributes"][text(a, "AttributeID")] = {
                "visible": text(a, "AttributeHierarchyVisible"),
                "enabled": text(a, "AttributeHierarchyEnabled"),
                "optimized": text(a, "AttributeHierarchyOptimizedState"),
            }
        for h in children(child(d, "Hierarchies"), "Hierarchy"):
            cd["hierarchies"][text(h, "HierarchyID")] = {"visible": text(h, "Visible"),
                                                         "enabled": text(h, "Enabled")}
        cube["dimensions"].append(cd)

    for mg in children(child(r, "MeasureGroups"), "MeasureGroup"):
        g = {
            "id": text(mg, "ID"),
            "name": text(mg, "Name"),
            "type": text(mg, "Type", "Regular"),
            "storage_mode": text(mg, "StorageMode"),
            "ignore_unrelated_dimensions": text(mg, "IgnoreUnrelatedDimensions", "true") == "true",
            "is_linked": xsi_type(child(mg, "Source") or ET.Element("x")) is not None and
                         "Linked" in (xsi_type(child(mg, "Source")) or ""),
            "translations": count_translations(mg),
            "proactive_caching": proactive_enabled(mg),
            "measures": [],
            "dimensions": [],
            "partitions": [],
            "aggregation_designs": len(children(child(mg, "AggregationDesigns"), "AggregationDesign")),
        }
        for m in children(child(mg, "Measures"), "Measure"):
            srcitem = child(m, "Source")
            g["measures"].append({
                "id": text(m, "ID"),
                "name": text(m, "Name"),
                "aggregate_function": text(m, "AggregateFunction", "Sum"),
                "datatype": text(m, "DataType"),
                "source": parse_data_item(srcitem),
                "visible": text(m, "Visible", "true") == "true",
                "format_string": text(m, "FormatString"),
                "display_folder": text(m, "DisplayFolder"),
                "measure_expression": text(m, "MeasureExpression"),
                "description": text(m, "Description"),
                "translations": count_translations(m),
            })
        for d in children(child(mg, "Dimensions"), "Dimension"):
            t = (xsi_type(d) or "RegularMeasureGroupDimension").replace("MeasureGroupDimension", "")
            md = {
                "cube_dimension": text(d, "CubeDimensionID"),
                "type": t or "Regular",
                "cardinality": text(d, "Cardinality", "Many"),
                "attributes": [],
            }
            if t == "ManyToMany":
                md["bridge_measure_group"] = text(d, "MeasureGroupID")
                md["direct_slice"] = text(d, "DirectSlice")
            if t == "Reference":
                md["intermediate_cube_dimension"] = text(d, "IntermediateCubeDimensionID")
                md["intermediate_granularity_attribute"] = text(d, "IntermediateGranularityAttributeID")
                md["materialization"] = text(d, "Materialization")
            if t == "DataMining":
                md["case_cube_dimension"] = text(d, "CaseCubeDimensionID")
            for a in children(child(d, "Attributes"), "Attribute"):
                md["attributes"].append({
                    "attribute": text(a, "AttributeID"),
                    "type": text(a, "Type", "Regular"),
                    "key_columns": parse_data_items(a, "KeyColumns", "KeyColumn"),
                })
            g["dimensions"].append(md)
        cube["measure_groups"].append(g)

    for mdx in children(child(r, "MdxScripts"), "MdxScript"):
        cmds = [text(c, "Text", "") for c in children(child(mdx, "Commands"), "Command")]
        cube["mdx_script"] = "\n".join(cmds)
        for cp in children(child(mdx, "CalculationProperties"), "CalculationProperty"):
            cube["calculation_properties"].append({
                "reference": text(cp, "CalculationReference"),
                "type": text(cp, "CalculationType"),
                "display_folder": text(cp, "DisplayFolder"),
                "format_string": text(cp, "FormatString"),
                "visible": text(cp, "Visible"),
                "associated_measure_group": text(cp, "AssociatedMeasureGroupID"),
                "description": text(cp, "Description"),
                "translations": count_translations(cp),
            })

    for k in children(child(r, "Kpis"), "Kpi"):
        cube["kpis"].append({
            "id": text(k, "ID"), "name": text(k, "Name"),
            "display_folder": text(k, "DisplayFolder"),
            "associated_measure_group": text(k, "AssociatedMeasureGroupID"),
            "value": text(k, "Value"), "goal": text(k, "Goal"), "status": text(k, "Status"),
            "trend": text(k, "Trend"), "status_graphic": text(k, "StatusGraphic"),
            "trend_graphic": text(k, "TrendGraphic"), "weight": text(k, "Weight"),
            "current_time_member": text(k, "CurrentTimeMember"), "parent_kpi": text(k, "ParentKpiID"),
            "description": text(k, "Description"),
        })

    for p in children(child(r, "Perspectives"), "Perspective"):
        persp = {"id": text(p, "ID"), "name": text(p, "Name"), "dimensions": [], "measure_groups": [],
                 "calculations": [], "kpis": [], "actions": [], "default_measure": text(p, "DefaultMeasure")}
        for d in children(child(p, "Dimensions"), "Dimension"):
            persp["dimensions"].append({
                "cube_dimension": text(d, "CubeDimensionID"),
                "attributes": [text(a, "AttributeID") for a in children(child(d, "Attributes"), "Attribute")],
                "hierarchies": [text(h, "HierarchyID") for h in children(child(d, "Hierarchies"), "Hierarchy")],
            })
        for g in children(child(p, "MeasureGroups"), "MeasureGroup"):
            persp["measure_groups"].append({
                "measure_group": text(g, "MeasureGroupID"),
                "measures": [text(m, "MeasureID") for m in children(child(g, "Measures"), "Measure")],
            })
        persp["calculations"] = [text(c, "Name") for c in children(child(p, "Calculations"), "Calculation")]
        persp["kpis"] = [text(k, "KpiID") for k in children(child(p, "Kpis"), "Kpi")]
        persp["actions"] = [text(a, "ActionID") for a in children(child(p, "Actions"), "Action")]
        cube["perspectives"].append(persp)

    for a in children(child(r, "Actions"), "Action"):
        cube["actions"].append({
            "id": text(a, "ID"), "name": text(a, "Name"), "kind": xsi_type(a),
            "type": text(a, "Type"), "target_type": text(a, "TargetType"), "target": text(a, "Target"),
            "expression": text(a, "Expression"), "condition": text(a, "Condition"),
            "default": text(a, "Default"),
            "drillthrough_columns": len(list(children(child(a, "Columns"), "Column"))),
        })
    cube["drillthrough"] = parse_drillthrough(r)     # parse_project moves it beside the cubes
    return cube


def parse_drillthrough(root):
    """{action ID: {"maximum_rows", "columns"}} of the drillthrough actions of a cube."""
    out = {}
    for a in children(child(root, "Actions"), "Action"):
        if xsi_type(a) != "DrillThroughAction":
            continue
        cols = []
        for c in children(child(a, "Columns"), "Column"):
            kind = xsi_type(c) or ""
            if kind.endswith("MeasureBinding"):
                cols.append({"kind": "measure", "measure": text(c, "MeasureID")})
            elif kind.endswith("CubeAttributeBinding"):
                cols.append({"kind": "attribute", "cube_dimension": text(c, "CubeDimensionID"),
                             "attribute": text(c, "AttributeID")})
            else:
                cols.append({"kind": "unknown", "text": kind})
        out[text(a, "ID")] = {"maximum_rows": text(a, "MaximumRows"), "columns": cols}
    return out


def parse_partitions(path, cube):
    """Attach partition info (.partitions file) to the cube's measure groups."""
    r = parse_xml(path)
    by_id = {g["id"]: g for g in cube["measure_groups"]}
    for mg in children(child(r, "MeasureGroups"), "MeasureGroup"):
        g = by_id.get(text(mg, "ID"))
        if g is None:
            continue
        for p in children(child(mg, "Partitions"), "Partition"):
            src = child(p, "Source")
            st = xsi_type(src) or ""
            g["partitions"].append({
                "id": text(p, "ID"), "name": text(p, "Name"),
                "source_kind": st,
                "table": text(src, "TableID"),
                "query": text(src, "QueryDefinition"),
                "storage_mode": text(p, "StorageMode"),
                "slice": text(p, "Slice"),
                "type": text(p, "Type", "Data"),
                "db_table": text(src, "DbTableName"),
                "proactive_caching": proactive_enabled(p),
            })
        g["aggregation_designs"] += len(children(child(mg, "AggregationDesigns"), "AggregationDesign"))


def parse_role(path):
    r = parse_xml(path)
    return {
        "id": text(r, "ID"), "name": text(r, "Name"), "description": text(r, "Description"),
        "members": [text(m, "Name") for m in children(child(r, "Members"), "Member")],
    }


def parse_database_file(path):
    r = parse_xml(path)
    return {"id": text(r, "ID"), "name": text(r, "Name"), "language": text(r, "Language"),
            "collation": text(r, "Collation"),
            "permissions": parse_permission_list(r, "DatabasePermissions", "DatabasePermission")}


# ---------------------------------------------------------------- project

def project_items(dwproj):
    """Lower-cased file names listed in a .dwproj, or None when it lists none.

    Visual Studio leaves per-machine copies next to the real files (`Date-MYPC.dim`, `Model-MYPC.dsv`);
    only the project file says which ones belong to the model.
    """
    try:
        root = ET.parse(dwproj).getroot()
    except ET.ParseError as e:
        print(f"WARNING: {os.path.basename(dwproj)} is not readable ({e}); loading every file in the folder",
              file=sys.stderr)
        return None
    names = set()
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "FullPath" and el.text:
            names.add(os.path.basename(el.text.strip().replace("\\", "/")).lower())
    if not any(n.endswith((".cube", ".dim", ".dsv", ".dmm")) for n in names):
        return None
    return names


_SKIP_DIRS = {"backup", "backups", "bin", "obj", ".git", "node_modules"}
_MAX_DEPTH = 6   # folders below the given path that are searched for .dwproj files


def _project_folders_below(path):
    """Folders (up to _MAX_DEPTH levels down) that hold a .dwproj; backup and build folders are not searched."""
    found = []
    path = os.path.normpath(os.path.abspath(path))
    for root, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d.lower() not in _SKIP_DIRS)
        rel = os.path.relpath(root, path)
        if rel != "." and rel.count(os.sep) + 1 >= _MAX_DEPTH:
            dirs[:] = []
        if any(f.lower().endswith(".dwproj") for f in files):
            found.append(root)
    return sorted(found)


def resolve_project_folder(path):
    """Return the folder that holds the project files (.dwproj, .dsv, .cube, .dim, .dmm).

    Accepts the project folder itself, a path to a .dwproj file, or a repository / solution folder with
    exactly one project somewhere below it (up to six levels; backup and build folders are not searched).
    Raises ValueError with the candidates otherwise.
    """
    if os.path.isfile(path) and path.lower().endswith(".dwproj"):
        return os.path.dirname(os.path.abspath(path))
    if os.path.isfile(path) and path.lower().endswith(".sln"):
        path = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(path):
        raise ValueError(f"project folder not found: {path}")
    if any(glob.glob(os.path.join(glob.escape(path), f"*.{ext}")) for ext in ("dwproj", "dsv", "cube", "dim", "dmm")):
        return path
    below = _project_folders_below(path)
    if len(below) == 1:
        print(f"NOTE: no project files in {path}; using the project folder {below[0]}", file=sys.stderr)
        return below[0]
    if below:
        raise ValueError(f"{path} holds {len(below)} Multidimensional projects; pass one of them:\n  "
                         + "\n  ".join(below))
    raise ValueError(f"no Multidimensional project (.dwproj, .dsv, .cube, .dim, .dmm) in {path}")


def parse_mining_structure(path):
    """Name, models and algorithms of a data mining structure (.dmm). Never raises: an unreadable file is
    still listed by its file name, so the report can say what was skipped."""
    fallback = os.path.splitext(os.path.basename(path))[0]
    try:
        r = parse_xml(path)
    except (ET.ParseError, OSError, ValueError):
        return {"name": fallback, "models": [], "unreadable": True}
    models = [{"name": text(m, "Name") or "?", "algorithm": text(m, "Algorithm")}
              for m in children(child(r, "MiningModels"), "MiningModel")]
    return {"name": text(r, "Name") or fallback, "models": models}


def parse_project(folder):
    folder = resolve_project_folder(folder)

    def on_disk(ext):
        return sorted(glob.glob(os.path.join(folder, f"*.{ext}")))

    dwprojs = on_disk("dwproj")
    listed = project_items(dwprojs[0]) if len(dwprojs) == 1 else None
    if len(dwprojs) > 1:
        print(f"WARNING: {len(dwprojs)} .dwproj files in the folder; loading every file, machine copies included",
              file=sys.stderr)
    if listed is not None:
        present = {f.lower() for f in os.listdir(folder)}
        for name in sorted(n for n in listed if n.endswith((".cube", ".dim", ".dsv")) and n not in present):
            print(f"WARNING: {name} is listed in the project but not in the project folder; it is not loaded",
                  file=sys.stderr)

    def files(ext):
        found = on_disk(ext)
        if listed is None or ext == "dwproj":
            return found
        return [f for f in found if os.path.basename(f).lower() in listed]

    proj = {
        # names only: outputs (md.ir.json, TMDL annotation, reports) must not carry local paths,
        # which often name the client folder
        "project_folder": os.path.basename(os.path.normpath(os.path.abspath(folder))),
        "project_file": os.path.basename((files("dwproj") or [""])[0]) or None,
        "database": None,
        "data_sources": [parse_ds(f) for f in files("ds")],
        "dsvs": [parse_dsv(f) for f in files("dsv")],
        "dimensions": {},
        "cubes": [],
        "roles": [parse_role(f) for f in files("role")],
    }
    dbf = files("database")
    if dbf:
        proj["database"] = parse_database_file(dbf[0])
    for f in files("dim"):
        d = parse_dim(f)
        proj["dimensions"][d["id"]] = d
    for f in files("cube"):
        c = parse_cube(f)
        pf = f[:-5] + ".partitions"
        if os.path.exists(pf):
            parse_partitions(pf, c)
        proj["cubes"].append(c)
    # beside the cubes and only when there are any: it feeds report items, the fingerprint leaves it out
    drill = {c["id"]: c.pop("drillthrough") for c in proj["cubes"] if "drillthrough" in c}
    if any(drill.values()):
        proj["drillthrough"] = {k: v for k, v in drill.items() if v}
    # data mining structures have no Tabular counterpart; listed so the generator can report them.
    # The key exists only when the project has any, so fingerprints of other projects do not change.
    mining = [parse_mining_structure(f) for f in files("dmm")]
    if mining:
        proj["mining_structures"] = mining
    return proj


if __name__ == "__main__":
    ir = parse_project(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else None
    s = json.dumps(ir, indent=1, ensure_ascii=False)
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(s)
    else:
        print(s[:3000])
