"""Are the files that people open well formed? Run `python run.py` first."""
import re
import xml.etree.ElementTree as ET
import zipfile

import pandas as pd
import pytest
from openpyxl import load_workbook

from wholesale import config as cfg


@pytest.fixture(scope="module")
def twb():
    with zipfile.ZipFile(next(cfg.TABLEAU_DIR.glob("*.twbx"))) as z:
        name = next(n for n in z.namelist() if n.endswith(".twb"))
        return z.read(name).decode(), z.namelist()


def test_tableau_dashboards_only_use_sheets_that_exist(twb):
    root = ET.fromstring(twb[0])
    sheets = {w.get("name") for w in root.iter("worksheet")}
    dashboards = root.findall("./dashboards/dashboard")
    assert len(dashboards) == 5
    used = {z.get("name") for d in dashboards for z in d.iter("zone") if z.get("name")}
    assert used and used <= sheets


def test_tableau_package_has_its_data_and_no_local_paths(twb):
    text, files = twb
    assert any(f.endswith(".hyper") for f in files)
    assert not re.search(r"/Users/|/home/|C:\\\\Users", text)
    assert "synthetic" in text


def test_excel_report_is_live_and_error_free():
    path = max(cfg.EXCEL_DIR.glob("*.xlsx"))
    formulas = sum(isinstance(c.value, str) and c.value.startswith("=") for ws in load_workbook(path) for r in ws.iter_rows() for c in r)
    values = [c.value for ws in load_workbook(path, data_only=True) for r in ws.iter_rows() for c in r]
    assert formulas > 100
    assert not [v for v in values if isinstance(v, str) and v.startswith("#")]


def test_control_totals_match_the_exported_results():
    t = pd.read_csv(cfg.PROCESSED / "control_totals.csv").set_index("measure").python_total
    monthly = pd.read_csv(cfg.MARTS / "mart_monthly.csv")
    assert monthly.revenue.sum() == pytest.approx(t["revenue_gbp"], abs=1)


def test_every_table_of_raw_data_is_labelled_synthetic():
    for f in cfg.MASTER.glob("*.csv"):
        assert "synthetic" in pd.read_csv(f, usecols=["data_source"]).data_source.iloc[0].lower(), f.name


def test_every_tableau_source_reads_its_packed_file_directly(twb):
    """An extra <extract> element left the sources of every dashboard but the opening one disconnected, so they were blank."""
    text, files = twb
    sources = ET.fromstring(text).findall("./datasources/datasource")
    assert sources and all(s.find("extract") is None for s in sources)
    packed = {c.get("dbname") for s in sources for c in s.iter("connection") if c.get("class") == "hyper"}
    assert len(packed) == len(sources) and packed <= set(files)
