"""Small helpers that write Tableau workbook XML (.twb) and Hyper extracts.

The file uses the long-standing 18.1 format and lists the newer features it needs, so older and newer versions can open it.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr as q

import pandas as pd

# Food-trade colours with one job each. Green, claret and mustard were checked for colour-blind readers.
INK, MUTED, GRID = "#22302b", "#5f6b66", "#e8e4da"
BOTTLE, CREAM, SAGE = "#123c33", "#f7f4ed", "#e9efe8"      # header, page and advice panel
SLATE, STONE = "#64787a", "#c9c3b6"                         # plain facts and background facts
GREEN, CLARET, MUSTARD = "#1d8a6b", "#a8321f", "#e0a43a"    # earns, loses, target or needs a look
SIGN = {"Gain": GREEN, "Loss": CLARET}
FONT = "Tableau Book"
GBP, GBP_K, GBP_M, PCT, INT = '*£#,##0', '*£#,##0,"K"', '*£0.00"M"', '*0.0%', '*#,##0'
CHANGE, BPS = '*▲ 0.0%;▼ 0.0%', '*▲ #,##0 bps;▼ #,##0 bps'


def simple_id(name: str) -> str:
    return f"<simple-id uuid='{{{str(uuid.uuid5(uuid.NAMESPACE_URL, name)).upper()}}}' />"


def kind(s: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    if pd.api.types.is_integer_dtype(s) or pd.api.types.is_bool_dtype(s):
        return "integer"
    return "real" if pd.api.types.is_float_dtype(s) else "string"


class Source:
    """One extract: a table, its number formats, calculated fields and colour maps."""

    def __init__(self, key: str, caption: str, df: pd.DataFrame, formats=None, calcs=None, colours=None, dims=()):
        self.key, self.caption, self.df = key, caption, df
        self.id = f"federated.wholesale_{key}"
        self.formats, self.calcs, self.colours = formats or {}, calcs or {}, colours or {}
        self.kinds = {c: kind(df[c]) for c in df}
        self.dims = {c for c, k in self.kinds.items() if k in ("string", "date")} | set(dims)

    def column_xml(self, name: str) -> str:
        if name in self.calcs:
            formula, fmt = self.calcs[name]
            if fmt is None:  # a text calculation, used for colour
                return (f"<column caption={q(name)} datatype='string' name={q(f'[calc {name}]')} role='measure' type='nominal'>"
                        f"<calculation class='tableau' formula={q(formula)} /></column>")
            return (f"<column caption={q(name)} datatype='real' default-format={q(fmt)} name={q(f'[calc {name}]')} role='measure' "
                    f"type='quantitative'><calculation class='tableau' formula={q(formula)} /></column>")
        dim = name in self.dims
        fmt = f" default-format={q(self.formats[name])}" if name in self.formats else ""
        kind_ = self.kinds[name]
        type_ = "quantitative" if not dim else "nominal" if kind_ == "string" else "ordinal"
        return (f"<column caption={q(name.replace('_', ' ').capitalize())} datatype='{kind_}'{fmt} name={q(f'[{name}]')} "
                f"role='{'dimension' if dim else 'measure'}' type='{type_}' />")

    def xml(self) -> str:
        remote = {"integer": "20", "real": "5", "date": "133", "string": "129"}
        db, conn = f"Data/Extracts/{self.key}.hyper", f"hyper.{self.key}"
        attrs = f"class='hyper' dbname={q(db)} default-settings='yes' schema='Extract' sslmode='' tablename='Extract' username='tableau_internal_user'"
        meta = "".join(
            f"<metadata-record class='column'><remote-name>{c}</remote-name><remote-type>{remote[k]}</remote-type><local-name>[{c}]</local-name>"
            f"<parent-name>[Extract]</parent-name><remote-alias>{c}</remote-alias><ordinal>{i}</ordinal><local-type>{k}</local-type>"
            f"<aggregation>{'Sum' if c not in self.dims else 'Count'}</aggregation><contains-null>true</contains-null></metadata-record>\n"
            for i, (c, k) in enumerate(self.kinds.items()))
        cols = "\n".join(self.column_xml(c) for c in [*self.kinds, *self.calcs])
        inst, enc = "", ""
        for field, mapping in self.colours.items():
            calc = field in self.calcs
            column, name = (f"[calc {field}]", f"[usr:calc {field}:nk]") if calc else (f"[{field}]", f"[none:{field}:nk]")
            inst += f"<column-instance column='{column}' derivation='{'User' if calc else 'None'}' name='{name}' pivot='key' type='nominal' />\n"
            maps = "".join(f"<map to='{c}'><bucket>{escape(chr(34) + v + chr(34))}</bucket></map>" for v, c in mapping.items())
            enc += f"<encoding attr='color' field='{name}' type='palette'>{maps}</encoding>"
        style = f"<style><style-rule element='mark'>{enc}</style-rule></style>" if enc else ""
        # Read the packed .hyper file directly. Adding an <extract> element as well leaves every source that the opening
        # dashboard does not use disconnected, so the other dashboards come up blank.
        return f"""<datasource caption={q(self.caption)} inline='true' name='{self.id}' version='18.1'>
<connection class='federated'><named-connections><named-connection caption={q(self.caption)} name='{conn}'><connection {attrs} /></named-connection></named-connections>
<relation connection='{conn}' name='Extract' table='[Extract].[Extract]' type='table' />
<metadata-records>{meta}</metadata-records></connection>
<aliases enabled='yes' />
{cols}
{inst}<layout dim-ordering='alphabetic' dim-percentage='0.5' measure-ordering='alphabetic' measure-percentage='0.4' show-structure='true' />
{style}</datasource>"""

    def write_hyper(self, folder: Path) -> None:
        from tableauhyperapi import (Connection, CreateMode, HyperProcess, Inserter, Nullability, SqlType, TableDefinition,
                                     TableName, Telemetry)
        types = {"integer": SqlType.big_int(), "real": SqlType.double(), "date": SqlType.date(), "string": SqlType.text()}
        table = TableDefinition(TableName("Extract", "Extract"),
                                [TableDefinition.Column(c, types[k], Nullability.NULLABLE) for c, k in self.kinds.items()])
        data = pd.DataFrame({c: (self.df[c].dt.date if k == "date" else self.df[c]) for c, k in self.kinds.items()}).astype(object)
        data = data.where(self.df.notna().to_numpy(), None)
        for c, k in self.kinds.items():
            if k == "integer":
                data[c] = [None if v is None else int(v) for v in data[c]]
        path = folder / f"{self.key}.hyper"
        with HyperProcess(telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_config": ""}) as hyper:
            with Connection(hyper.endpoint, path, CreateMode.CREATE_AND_REPLACE) as con:
                con.catalog.create_schema("Extract")
                con.catalog.create_table(table)
                with Inserter(con, table) as ins:
                    ins.add_rows(data.itertuples(index=False, name=None))
                    ins.execute()


DERIVATION = {"sum": ("Sum", "qk"), "avg": ("Avg", "qk"), "max": ("Max", "qk"), "none": ("None", None), "month": ("Month-Trunc", "qk"),
              "usr": ("User", "qk")}
PREFIX = {"month": "tmn"}


class Sheet:
    """One worksheet. Fields are written as 'sum:revenue', 'none:region', 'month:month' or 'usr:Gross margin'."""

    def __init__(self, name: str, src: Source, title: str = "", subtitle: str = "", tooltip: list | None = None):
        self.name, self.src, self.title, self.subtitle = name, src, title, subtitle
        self.used, self.filters, self.sorts, self.panes, self.rules = {}, [], [], [], []
        self.sliced: list[str] = []  # every filtered field must also be listed as a slice
        self.rows = self.cols = ""

    def ref(self, field: str) -> str:
        agg, name = field.split(":", 1)
        derivation, suffix = DERIVATION[agg]
        if agg == "usr":
            text = self.src.calcs[name][1] is None
            column, type_ = f"[calc {name}]", "nominal" if text else "quantitative"
            inst = f"[usr:calc {name}:{'nk' if text else 'qk'}]"
        else:
            column = f"[{name}]"
            if suffix is None:
                k = self.src.kinds[name]
                suffix = "qk" if name not in self.src.dims or k == "date" else "nk" if k == "string" else "ok"
            type_ = {"qk": "quantitative", "nk": "nominal", "ok": "ordinal"}[suffix]
            inst = f"[{PREFIX.get(agg, agg)}:{name}:{suffix}]"
        self.used[inst] = (name, f"<column-instance column={q(column)} derivation='{derivation}' name={q(inst)} pivot='key' type='{type_}' />")
        return f"[{self.src.id}].{inst}"

    def keep(self, field: str, *values, group: int | None = None):
        """Filter to the given members, or show every member (as a dashboard filter) when no value is given."""
        r = self.ref(field)
        level = r.split("].", 1)[1]
        numeric = self.src.kinds[field.split(":")[1]] == "integer"
        members = [str(v) if numeric else f'"{v}"' for v in values]
        if not members:
            body = f"<groupfilter function='level-members' level={q(level)} />"
        elif len(members) == 1:
            body = f"<groupfilter function='member' level={q(level)} member={q(members[0])} />"
        else:
            body = "<groupfilter function='union'>" + "".join(
                f"<groupfilter function='member' level={q(level)} member={q(m)} />" for m in members) + "</groupfilter>"
        self.sliced.append(r)
        grp = f" filter-group='{group}'" if group else ""
        self.filters.append(f"<filter class='categorical' column={q(r)}{grp}>{body}</filter>")
        return self

    def between(self, field: str, low, high):
        self.sliced.append(self.ref(field))
        self.filters.append(f"<filter class='quantitative' column={q(self.ref(field))} included-values='in-range'><min>{low}</min><max>{high}</max></filter>")
        return self

    def sort(self, field: str, by: str, direction="DESC"):
        self.sorts.append(f"<computed-sort column={q(self.ref(field))} direction='{direction}' using={q(self.ref(by))} />")
        return self

    def shelf(self, rows=(), cols=()):
        def join(fields):
            refs = [self.ref(f) for f in fields]
            out = refs[-1] if refs else ""
            for r in reversed(refs[:-1]):
                out = f"({r} / {out})"
            return out
        self.rows, self.cols = join(rows), join(cols)
        return self

    def dual(self, axis: str, first: str, second: str, other: str):
        """Two marks on one shared axis. axis='rows' for vertical charts, 'cols' for horizontal."""
        a, b, o = self.ref(first), self.ref(second), self.ref(other)
        pair = f"({a} + {b})"
        self.rows, self.cols = (pair, o) if axis == "rows" else (o, pair)
        self.rules.append(("axis", f"<encoding attr='space' class='0' field={q(b)} field-type='quantitative' fold='true' scope='{axis}' "
                                   f"synchronized='true' type='space' /><format attr='display' class='0' field={q(b)} scope='{axis}' value='false' />"))
        return self

    def mark(self, cls: str, colour: str | None = SLATE, label: str | None = None, axis: tuple | None = None, size: float | None = None,
             text: list | None = None, colour_by: str | None = None, detail=(), size_by: str | None = None, label_colour: str = INK):
        enc = ""
        if colour_by:
            enc += f"<color column={q(self.ref(colour_by))} />"
        if size_by:
            enc += f"<size column={q(self.ref(size_by))} />"
        enc += "".join(f"<lod column={q(self.ref(d))} />" for d in detail)
        fields = [label] if label else []
        custom = ""
        if text:
            runs = ""
            for part, size_, bold, col in text:
                body = f"<![CDATA[<{self.ref(part[1:])}>]]>" if part.startswith("@") else escape(part)
                if part.startswith("@"):
                    fields.append(part[1:])
                runs += f"<run bold='{str(bold).lower()}' fontcolor='{col}' fontname='{FONT}' fontsize='{size_}'>{body}</run>"
            custom = f"<customized-label><formatted-text>{runs}</formatted-text></customized-label>"
        enc += "".join(f"<text column={q(self.ref(f))} />" for f in fields)
        fmt = "<format attr='mark-transparency' value='255' />"
        if colour and not colour_by:
            fmt += f"<format attr='mark-color' value='{colour}' />"
        if size:
            fmt += f"<format attr='size' value='{size}' />"
        if fields:
            fmt += "<format attr='mark-labels-show' value='true' /><format attr='mark-labels-cull' value='false' />"
        rules = f"<style-rule element='mark'>{fmt}</style-rule>"
        if label:
            rules = (f"<style-rule element='datalabel'><format attr='font-size' value='9' /><format attr='color' value='{label_colour}' />"
                     f"</style-rule>") + rules
        ax = ""
        if axis:
            which, field = axis
            ax = f" id='{len(self.panes) + 1}' {which}-axis-name={q(self.ref(field))}"
        self.panes.append(f"<pane{ax} selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' /></view>"
                          f"<mark class='{cls}' />" + (f"<encodings>{enc}</encodings>" if enc else "") + custom + f"<style>{rules}</style></pane>")
        return self

    def rule(self, element: str, xml: str):
        self.rules.append((element, xml))
        return self

    def hide_axis(self, field: str, scope: str):
        return self.rule("axis", f"<format attr='display' class='0' field={q(self.ref(field))} scope='{scope}' value='false' />")

    def axis_title(self, field: str, scope: str, title: str = ""):
        return self.rule("axis", f"<format attr='title' class='0' field={q(self.ref(field))} scope='{scope}' value={q(title)} />")

    def flat_labels(self, field: str):
        return self.rule("label", f"<format attr='text-orientation' field={q(self.ref(field))} value='0' />")

    def hide_field_label(self):
        return self.rule("worksheet", "<format attr='display-field-labels' scope='rows' value='false' /><format attr='display-field-labels' scope='cols' value='false' />")

    def xml(self) -> str:
        cols = {}
        for name, _ in self.used.values():
            cols[name] = self.src.column_xml(name)
            for c in self.src.kinds if name in self.src.calcs else ():
                if f"[{c}]" in self.src.calcs[name][0]:
                    cols[c] = self.src.column_xml(c)
        deps = "\n".join([*cols.values(), *(i for _, i in self.used.values())])
        runs = f"<run bold='true' fontcolor='{INK}' fontname='{FONT}' fontsize='12'>{escape(self.title)}</run>"
        if self.subtitle:
            runs += f"<run>Æ&#10;</run><run fontcolor='{MUTED}' fontname='{FONT}' fontsize='9'>{escape(self.subtitle)}</run>"
        title = f"<layout-options><title><formatted-text>{runs}</formatted-text></title></layout-options>" if self.title else ""
        slices = "".join(f"<column>{escape(c)}</column>" for c in dict.fromkeys(self.sliced))
        slice_xml = f"<slices>{slices}</slices>" if slices else ""
        grouped: dict[str, str] = {}
        base = [("gridline", f"<format attr='stroke-color' value='{GRID}' /><format attr='line-visibility' scope='cols' value='off' />"
                             "<format attr='line-visibility' scope='rows' value='off' />"),
                ("zeroline", "<format attr='line-visibility' value='off' />"),
                ("header", f"<format attr='font-size' value='9' /><format attr='color' value='{INK}' />")]
        for element, body in base + self.rules:
            grouped[element] = grouped.get(element, "") + body
        style = "".join(f"<style-rule element='{e}'>{b}</style-rule>" for e, b in sorted(grouped.items()))
        return f"""<worksheet name={q(self.name)}>{title}<table><view>
<datasources><datasource caption={q(self.src.caption)} name='{self.src.id}' /></datasources>
<datasource-dependencies datasource='{self.src.id}'>{deps}</datasource-dependencies>
{''.join(self.filters)}{''.join(self.sorts)}{slice_xml}<aggregation value='true' /></view>
<style>{style}</style><panes>{''.join(self.panes)}</panes><rows>{escape(self.rows)}</rows><cols>{escape(self.cols)}</cols></table>{simple_id(self.name)}</worksheet>"""


BREAK = ("Æ\n", 9, False, MUTED)  # how Tableau stores a line break: a run of its own


class Dashboard:
    """Fixed-size dashboard laid out in pixels. Every page has the same frame: finding, short answer, charts, advice, key."""

    W, H, EDGE = 1240, 750, 14

    def __init__(self, name: str, step: str, headline: str, answer: str, answer_width: int = 1212):
        self.name, self.zones, self.sheets, self.n = name, [], [], 2
        self.text(0, 0, self.W, 26, [("   " + step, 9, True, MUSTARD)], BOTTLE)
        self.text(0, 26, self.W, 40, [("  " + headline, 17, True, "#ffffff")], BOTTLE)
        self.text(self.EDGE, 70, answer_width, 34, [(answer, 10, False, INK)])

    def _pos(self, x, y, w, h):
        return (f"h='{round(h / self.H * 100000)}' w='{round(w / self.W * 100000)}' x='{round(x / self.W * 100000)}' "
                f"y='{round(y / self.H * 100000)}'")

    def _add(self, attrs, body=""):
        self.n += 1
        self.zones.append(f"<zone id='{self.n}' {attrs}>{body}</zone>")

    def text(self, x, y, w, h, runs, background=None, pad=0):
        body = "".join(f"<run bold='{str(b).lower()}' fontcolor='{c}' fontname='{FONT}' fontsize='{s}'>{escape(t)}</run>" for t, s, b, c in runs)
        fmt = (f"<format attr='background-color' value='{background}' />" if background else "") + (f"<format attr='padding' value='{pad}' />" if pad else "")
        self._add(f"type-v2='text' {self._pos(x, y, w, h)}", f"<formatted-text>{body}</formatted-text>" + (f"<zone-style>{fmt}</zone-style>" if fmt else ""))

    def put(self, sheet: Sheet, x, y, w, h, title=True):
        self.sheets.append(sheet)
        st = "" if title else " show-title='false'"
        style = ("<zone-style><format attr='border-color' value='#e3ded2' /><format attr='border-style' value='solid' />"
                 "<format attr='border-width' value='1' /><format attr='margin' value='3' /><format attr='background-color' value='#ffffff' /></zone-style>")
        self._add(f"name={q(sheet.name)}{st} {self._pos(x, y, w, h)}", style)

    def row(self, y, h, *items, title=True):
        """Place (sheet, width) pairs side by side."""
        x = self.EDGE
        for sheet, w in items:
            self.put(sheet, x, y, w, h, title)
            x += w

    def advice(self, label: str, cards: list[tuple[str, str]], note: str = ""):
        self.text(self.EDGE, 632, 1212, 18, [(label, 10, True, INK)] + ([("    " + note, 9, False, MUTED)] if note else []))
        w = (self.W - 2 * self.EDGE - 8 * (len(cards) - 1)) / len(cards)
        for i, (head, body) in enumerate(cards):
            self.text(self.EDGE + i * (w + 8), 650, w, 75, [(head, 11, True, BOTTLE), BREAK, (body, 9, False, INK)], SAGE, pad=5)
        self.text(self.EDGE, 728, 1212, 20, [
            ("Green", 9, True, GREEN), (" earns   ", 9, False, MUTED), ("Red", 9, True, CLARET), (" loses   ", 9, False, MUTED),
            ("Mustard", 9, True, "#a87415"), (" is the target or needs a look   ", 9, False, MUTED), ("Grey", 9, True, SLATE), (" is background", 9, False, MUTED),
            ("        Year to 20 December 2026 against the same dates in 2025. Independent portfolio project, fictional company, synthetic data.", 9, False, MUTED)])

    def filter(self, sheet: Sheet, field: str, x, y, w, h=48, single=False):
        self._add(f"name={q(sheet.name)} type-v2='filter' param={q(sheet.ref(field))} mode='{'dropdown' if single else 'checkdropdown'}' "
                  f"{self._pos(x, y, w, h)}")

    def click_to_filter(self, *sheets: Sheet) -> str:
        """Clicking a bar on one of these sheets filters the rest of the page. Clicking it again clears the filter."""
        return "".join(
            f"<action caption={q('Filter by ' + s.name.lower())} name='[Action{i}_{uuid.uuid5(uuid.NAMESPACE_URL, s.name).hex.upper()}]'>"
            f"<activation auto-clear='true' type='on-select' /><source dashboard={q(self.name)} type='sheet' worksheet={q(s.name)} />"
            f"<command command='tsc:tsl-filter'><param name='special-fields' value='all' /><param name='target' value={q(self.name)} /></command></action>"
            for i, s in enumerate(sheets, 1))

    def xml(self) -> str:
        return (f"<dashboard name={q(self.name)}><style><style-rule element='table'><format attr='background-color' value='{CREAM}' /></style-rule></style>"
                f"<size maxheight='{self.H}' maxwidth='{self.W}' minheight='{self.H}' minwidth='{self.W}' sizing-mode='fixed' />"
                f"<zones><zone h='100000' id='1' type-v2='layout-basic' w='100000' x='0' y='0'>{''.join(self.zones)}</zone></zones>{simple_id(self.name)}</dashboard>")


def workbook(sources: list[Source], dashboards: list[Dashboard], actions: str = "") -> str:
    sheets = list(dict.fromkeys(s for d in dashboards for s in d.sheets))
    # Render sheets last: dashboard filters may add fields to a sheet's dependencies
    dash_xml = "\n".join(d.xml() for d in dashboards)
    cards = ("<cards><edge name='left'><strip size='160'><card type='pages' /><card type='filters' /><card type='marks' /></strip></edge>"
             "<edge name='top'><strip size='2147483647'><card type='columns' /></strip><strip size='2147483647'><card type='rows' /></strip>"
             "<strip size='31'><card type='title' /></strip></edge></cards>")
    windows = "".join(
        f"<window class='dashboard' name={q(d.name)}{' maximized=' + q('true') if i == 0 else ''}><viewpoints>"
        + "".join(f"<viewpoint name={q(s.name)}><zoom type='entire-view' /></viewpoint>" for s in d.sheets)
        + f"</viewpoints><active id='-1' />{simple_id('window ' + d.name)}</window>" for i, d in enumerate(dashboards))
    windows += "".join(f"<window class='worksheet' hidden='true' name={q(s.name)}>{cards}{simple_id('window ' + s.name)}</window>" for s in sheets)
    return f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version='18.1' source-build='0.0.0 (0000.0.0.0)' source-platform='mac' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
<document-format-change-manifest><SheetIdentifierTracking /><SortTagCleanup /><WindowsPersistSimpleIdentifiers /></document-format-change-manifest>
<preferences><preference name='ui.encoding.shelf.height' value='24' /><preference name='ui.shelf.height' value='26' /></preferences>
<datasources>{chr(10).join(s.xml() for s in sources)}</datasources>
{f'<actions>{actions}</actions>' if actions else ''}
<worksheets>{chr(10).join(s.xml() for s in sheets)}</worksheets>
<dashboards>{dash_xml}</dashboards>
<windows source-height='30'>{windows}</windows>
</workbook>
"""
