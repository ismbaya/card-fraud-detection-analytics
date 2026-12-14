"""
Small generator for Power BI Project (PBIP) folders.

It writes a TMDL semantic model (tables load clean CSV files through Power Query,
DAX measures sit on the fact table) and a PBIR report with cards, charts, tables
and slicers. Open the .pbip file in Power BI Desktop, set the DataFolder parameter
to the repo's data/clean folder, refresh, then save as .pbix if you want one file.
"""
import json
import uuid
import hashlib
from pathlib import Path

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
M_TYPES = {"string": "type text", "int64": "Int64.Type", "double": "type number",
           "dateTime": "type date", "boolean": "type logical"}


def _guid(seed):
    return str(uuid.UUID(hashlib.md5(seed.encode()).hexdigest()))


def _id(seed):
    return hashlib.md5(seed.encode()).hexdigest()[:20]


def _q(name):
    return f"'{name}'" if not name.replace("_", "").isalnum() else name


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, (dict, list)):
        content = json.dumps(content, indent=2, ensure_ascii=False)
    path.write_text(content, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- semantic model
def _table_tmdl(t, measures):
    L = [f"table {_q(t['name'])}", f"\tlineageTag: {_guid('t' + t['name'])}"]
    if t.get("date_key"):
        L.append("\tdataCategory: Time")
    L.append("")
    for m in measures:
        L.append(f"\tmeasure {_q(m['name'])} = {m['dax']}")
        if m.get("format"):
            L.append(f"\t\tformatString: {m['format']}")
        if m.get("folder"):
            L.append(f"\t\tdisplayFolder: {m['folder']}")
        L.append(f"\t\tlineageTag: {_guid('m' + t['name'] + m['name'])}")
        L.append("")
    for col, typ in t["columns"]:
        L.append(f"\tcolumn {_q(col)}")
        L.append(f"\t\tdataType: {typ}")
        if col == t.get("date_key"):
            L.append("\t\tisKey")
        if typ == "dateTime":
            L.append("\t\tformatString: dd mmm yyyy")
        no_sum = ("age", "pct", "year", "score", "lat", "lon", "rate", "_id", "number", "month", "day", "hour")
        if typ in ("int64", "double") and not any(k in col for k in no_sum):
            L.append("\t\tsummarizeBy: sum")
        else:
            L.append("\t\tsummarizeBy: none")
        L.append(f"\t\tsourceColumn: {col}")
        if col in t.get("sort_by", {}):
            L.append(f"\t\tsortByColumn: {_q(t['sort_by'][col])}")
        if col in t.get("hidden", []):
            L.append("\t\tisHidden")
        L.append(f"\t\tlineageTag: {_guid('c' + t['name'] + col)}")
        L.append("")
    types = ", ".join('{"%s", %s}' % (c, M_TYPES[ty]) for c, ty in t["columns"])
    names = ", ".join('"%s"' % c for c, _ in t["columns"])
    L += [
        f"\tpartition {_q(t['name'])} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        f"\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & \"{t['csv']}\"), "
        "[Delimiter=\",\", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),",
        "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
        f"\t\t\t\t    Selected = Table.SelectColumns(Promoted, {{{names}}}),",
        f"\t\t\t\t    Typed = Table.TransformColumnTypes(Selected, {{{types}}}, \"en-GB\")",
        "\t\t\t\tin",
        "\t\t\t\t    Typed",
        "",
    ]
    return "\n".join(L)


def _semantic_model(root, name, tables, measures, relationships, data_folder):
    sm = root / f"{name}.SemanticModel"
    _write(sm / "definition.pbism", {
        "$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}})
    _write(sm / "definition" / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
    model = ["model Model", "\tculture: en-GB", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-GB", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", ""]
    model += [f"ref table {_q(t['name'])}" for t in tables]
    _write(sm / "definition" / "model.tmdl", "\n".join(model) + "\n")
    folder = data_folder.replace('"', '""')
    _write(sm / "definition" / "expressions.tmdl",
           f'expression DataFolder = "{folder}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
           f"\tlineageTag: {_guid('param' + name)}\n")
    for t in tables:
        ms = [m for m in measures if m.get("table", tables[0]["name"]) == t["name"]]
        _write(sm / "definition" / "tables" / f"{t['name']}.tmdl", _table_tmdl(t, ms))
    if relationships:
        R = []
        for ft, fc, tt, tc in relationships:
            R += [f"relationship {_guid('r' + ft + fc + tt + tc)}",
                  f"\tfromColumn: {ft}.{fc}", f"\ttoColumn: {tt}.{tc}", ""]
        _write(sm / "definition" / "relationships.tmdl", "\n".join(R))


# ---------------------------------------------------------------- report
def _field(ref, default_table):
    if ref[0] == "measure":
        tbl = ref[2] if len(ref) > 2 else default_table
        f = {"Measure": {"Expression": {"SourceRef": {"Entity": tbl}}, "Property": ref[1]}}
        return f, f"{tbl}.{ref[1]}", ref[1]
    _, tbl, col = ref
    f = {"Column": {"Expression": {"SourceRef": {"Entity": tbl}}, "Property": col}}
    return f, f"{tbl}.{col}", col


def _lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def _visual(v, default_table, z, seed):
    proj = {}
    for role, refs in v["fields"].items():
        items = []
        for r in refs:
            f, qref, nref = _field(r, default_table)
            items.append({"field": f, "queryRef": qref, "nativeQueryRef": nref})
        proj[role] = {"projections": items}
    vis = {"visualType": v["type"], "query": {"queryState": proj}, "drillFilterOtherVisuals": True}
    sort = v.get("sort")
    if sort:
        f, _, _ = _field(sort, default_table)
        vis["query"]["sortDefinition"] = {"sort": [{"field": f, "direction": "Descending"}], "isDefaultSort": True}
    if v["type"] in ("clusteredBarChart", "clusteredColumnChart", "lineChart", "barChart", "columnChart"):
        vis["objects"] = {"labels": [{"properties": {"show": _lit("true")}}]}
    container = {}
    if v.get("title"):
        container["title"] = [{"properties": {"show": _lit("true"), "text": _lit("'%s'" % v["title"].replace("'", "''"))}}]
    if v["type"] == "slicer":
        vis["objects"] = {"data": [{"properties": {"mode": _lit("'Dropdown'")}}]}
    if container:
        vis["visualContainerObjects"] = container
    x, y, w, h = v["pos"]
    out = {
        "$schema": f"{SCHEMA}/item/report/definition/visualContainer/1.4.0/schema.json",
        "name": _id(seed),
        "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z},
        "visual": vis,
    }
    if v.get("exclude"):
        # visual-level filter: drop the listed values of one column
        tbl, col, values = v["exclude"]
        src = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}}
        cond = {"Not": {"Expression": {"In": {"Expressions": [src], "Values": [
            [{"Literal": {"Value": "'%s'" % val.replace("'", "''")}}] for val in values]}}}}
        out["filterConfig"] = {"filters": [{
            "name": _id(seed + "filter"),
            "field": {"Column": {"Expression": {"SourceRef": {"Entity": tbl}}, "Property": col}},
            "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": tbl, "Type": 0}],
                       "Where": [{"Condition": cond}]},
        }]}
    return out


THEME = {
    "name": "CY24SU10",
    "dataColors": ["#1F6E8C", "#E07A2E", "#2E8B57", "#8E5EA2", "#C0392B", "#7F8C8D",
                   "#16A085", "#D4AC0D", "#34495E", "#E67E22", "#27AE60", "#9B59B6"],
    "foreground": "#252423", "background": "#FFFFFF", "tableAccent": "#1F6E8C",
    "good": "#2E8B57", "neutral": "#D4AC0D", "bad": "#C0392B",
    "maximum": "#1F6E8C", "center": "#D4AC0D", "minimum": "#F4F9FB",
}


def _report(root, name, pages, default_table):
    rp = root / f"{name}.Report"
    _write(rp / "definition.pbir", {
        "$schema": f"{SCHEMA}/item/report/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{name}.SemanticModel"}}})
    d = rp / "definition"
    _write(d / "version.json", {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json",
                                "version": "2.0.0"})
    _write(d / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/1.2.0/schema.json",
        "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.61",
                                          "type": "SharedResources"}},
        "layoutOptimization": "None",
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True},
    })
    _write(rp / "StaticResources" / "SharedResources" / "BaseThemes" / "CY24SU10.json", THEME)
    order = []
    for pi, p in enumerate(pages):
        pid = _id(name + p["name"])
        order.append(pid)
        _write(d / "pages" / pid / "page.json", {
            "$schema": f"{SCHEMA}/item/report/definition/page/1.3.0/schema.json",
            "name": pid, "displayName": p["name"], "displayOption": "FitToPage",
            "height": 720, "width": 1280})
        for vi, v in enumerate(p["visuals"]):
            vj = _visual(v, default_table, vi * 1000, f"{name}{p['name']}{vi}")
            _write(d / "pages" / pid / "visuals" / vj["name"] / "visual.json", vj)
    _write(d / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": order, "activePageName": order[0]})


def build(out_dir, name, tables, measures, pages, relationships=None, data_folder=""):
    root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)
    _write(root / f"{name}.pbip", {
        "$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{name}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    _write(root / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    _semantic_model(root, name, tables, measures, relationships or [], data_folder)
    _report(root, name, pages, tables[0]["name"])
    return root


def kpi_row(measures, y=60, x0=20, width=1240, h=110):
    """Lay out a row of card visuals for a list of measure names."""
    n = len(measures)
    gap = 12
    w = (width - gap * (n - 1)) / n
    return [{"type": "card", "pos": (x0 + i * (w + gap), y, w, h),
             "fields": {"Values": [("measure", m)]}} for i, m in enumerate(measures)]
