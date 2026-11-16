import csv

import numpy as np
import pandas as pd
import pytest

from dcpm import cpm, evm, ledger, posteval, progress, report

START = "2027-03-01"


def small_net():
    ids = ["A", "B", "C", "D"]
    info = [{"id": "A", "name": "Foundations", "discipline": "civil", "crew": 20.0, "weight": 1.0,
             "account": "civil_structure", "risk": "civil", "fixed": False},
            {"id": "B", "name": "Switchgear manufacture", "discipline": "electrical", "crew": 0.0, "weight": 1.0,
             "account": "power", "risk": "procurement", "fixed": False},
            {"id": "C", "name": "Switchgear installation", "discipline": "electrical", "crew": 10.0, "weight": 1.0,
             "account": "power", "risk": "mep", "fixed": False},
            {"id": "D", "name": "Handover", "discipline": "milestone", "crew": 0.0, "weight": 0.0,
             "account": "owner_and_contingency", "risk": "none", "fixed": True}]
    rel = [(0, 2, "FS", 0.0), (1, 2, "FS", 0.0), (2, 3, "FS", 0.0)]
    return cpm.Network(ids, np.array([40.0, 30.0, 30.0, 0.0]), rel, info)


@pytest.fixture(scope="module")
def gen():
    net = small_net()
    return net, progress.generate(net, net.durations, np.array([10.0, 20.0, 5.0, 0.0]), 99)


def test_pct_complete_hand_values():
    out = progress.pct_complete([0.0, 10.0, 5.0, 5.0], [10.0, 10.0, 0.0, 0.0], 5.0)
    assert out.tolist() == [0.5, 0.0, 1.0, 1.0]            # milestones are 0 or 1
    assert progress.pct_complete([0.0], [10.0], 25.0).tolist() == [1.0]
    assert progress.pct_complete([5.0], [0.0], 4.9).tolist() == [0.0]


def test_generator_is_seeded_and_within_three_point_range(gen):
    net, g = gen
    again = progress.generate(net, net.durations, np.array([10.0, 20.0, 5.0, 0.0]), 99)
    other = progress.generate(net, net.durations, np.array([10.0, 20.0, 5.0, 0.0]), 100)
    assert g["actual_d"].tolist() == again["actual_d"].tolist()
    assert g["actual_cost"].tolist() == again["actual_cost"].tolist()
    assert [i["raised_day"] for i in g["issues"]] == [i["raised_day"] for i in again["issues"]]
    assert g["actual_d"].tolist() != other["actual_d"].tolist()
    o, m, p = cpm.three_point(net)
    assert np.all(g["actual_d"] >= o) and np.all(g["actual_d"] <= p) and g["actual_d"][3] == 0.0
    assert g["actual_cost"][3] == 0.0 and np.all(g["cost_factor"] > 0.7) and np.all(g["cost_factor"] < 1.4)
    assert float(g["baseline"]["finish"]) == 70.0


def test_lots_and_issues_structure(gen):
    net, g = gen
    acts = {lot["activity_id"] for lot in g["lots"]}
    assert acts == {"A", "C"}                              # no lots for procurement or milestones
    n_a = sum(lot["activity_id"] == "A" for lot in g["lots"])
    assert n_a == max(1, round(g["actual_d"][0] / 10.0))
    for lot in g["lots"]:
        k = net.index(lot["activity_id"])
        assert g["actual"]["es"][k] < lot["inspected_day"] < g["actual"]["ef"][k] + 0.05
        if lot["first_result"] == "fail":
            assert 3 <= lot["rectified_day"] - lot["inspected_day"] <= 10
        else:
            assert lot["rectified_day"] is None
    ids = [i["issue_id"] for i in g["issues"]]
    assert ids == [f"ISS-{k + 1:04d}" for k in range(len(ids))]
    days = [i["raised_day"] for i in g["issues"]]
    assert days == sorted(days)
    ncr = [i for i in g["issues"] if i["type"] == "NCR"]
    assert len(ncr) == sum(lot["first_result"] == "fail" for lot in g["lots"])
    for i in g["issues"]:
        assert i["closed_day"] >= i["raised_day"] and i["due_day"] > i["raised_day"]
        assert i["due_day"] - i["raised_day"] == pytest.approx(progress.GENERATOR["due_days"][i["severity"]], abs=0.11)


def test_failure_rate_follows_generator_parameter():
    net = small_net()
    net.durations = np.array([4000.0, 30.0, 30.0, 0.0])
    g = progress.generate(net, net.durations, np.array([10.0, 20.0, 5.0, 0.0]), 5)
    civil = [lot for lot in g["lots"] if lot["discipline"] == "civil"]
    rate = sum(lot["first_result"] == "fail" for lot in civil) / len(civil)
    assert len(civil) > 300 and abs(rate - progress.GENERATOR["lot_fail_p"]["civil"]) < 0.04
    assert abs(sum(progress.GENERATOR["issue_types"].values()) - 1) < 1e-12
    assert abs(sum(progress.GENERATOR["severity"].values()) - 1) < 1e-12


def test_weekly_curve_hand_values(gen):
    net, g = gen
    wk = progress.weekly(net, g, 12)
    # baseline: A 0-40 (10), B 0-30 (20), C 40-70 (5); week 2 -> 14/40 x 10 + 14/30 x 20 = 12.8333
    assert wk["pv"].iloc[1] == pytest.approx(3.5 + 20 * 14 / 30)
    assert wk["pv"].iloc[9] == pytest.approx(35.0) and wk["week"].tolist() == list(range(1, 13))
    assert np.all(np.diff(wk["ev"]) >= -1e-12) and np.all(np.diff(wk["ac"]) >= -1e-12)
    ap = progress.pct_complete(g["actual"]["es"], g["actual_d"], 21.0)
    assert wk["ev"].iloc[2] == pytest.approx(float(np.sum(g["budgets"] * ap)))
    assert wk["ac"].iloc[2] == pytest.approx(float(np.sum(g["actual_cost"] * ap)))


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture()
def led(gen, tmp_path):
    net, g = gen
    info = ledger.write(net, g, 6, START, tmp_path)
    return net, g, tmp_path, info


def test_ledger_files_and_totals(led):
    net, g, d, info = led
    assert info["files"] == ["evm_weekly.csv", "investment_by_account.csv", "issue_log.csv",
                             "quality_lots.csv", "schedule_ledger.csv"]
    assert info["status_day"] == 42.0 and info["bac"] == 35.0
    sched = read(d / "schedule_ledger.csv")
    assert [r["activity_id"] for r in sched] == ["A", "B", "C", "D"]
    assert sched[0]["baseline_start"] == "2027-03-01" and sched[0]["baseline_finish"] == "2027-04-10"
    assert sched[2]["baseline_critical"] == "1" and sched[1]["baseline_critical"] == "0"
    assert sched[1]["baseline_total_float_days"] == "10.0"
    ev_rows = read(d / "evm_weekly.csv")
    assert len(ev_rows) == 6
    last = ev_rows[-1]
    assert float(last["ev"]) == pytest.approx(sum(float(r["ev_rmb_m"]) for r in sched), abs=2e-3)
    assert float(last["ac"]) == pytest.approx(sum(float(r["ac_rmb_m"]) for r in sched), abs=2e-3)
    assert float(last["sv"]) == pytest.approx(float(last["ev"]) - float(last["pv"]), abs=2e-4)
    assert last["spi_flag"] == str(evm.flag(float(last["spi"])))
    acc = {r["account"]: r for r in read(d / "investment_by_account.csv")}
    assert float(acc["power"]["budget_rmb_m"]) == 25.0
    assert float(acc["power"]["ev_rmb_m"]) == pytest.approx(float(sched[1]["ev_rmb_m"]) + float(sched[2]["ev_rmb_m"]))
    assert float(acc["civil_structure"]["pv_rmb_m"]) == 10.0          # A planned complete by day 40
    for r in sched:
        done = float(r["actual_pct"]) >= 100
        assert bool(r["actual_finish"]) == done
    assert ledger.day_to_date(START, 0.0) == START and ledger.day_to_date(START, 31.7) == "2027-04-01"


def test_ledger_status_cut_off(led):
    net, g, d, _ = led
    lots = read(d / "quality_lots.csv")
    assert all(float(r["inspected_day"]) <= 42.0 for r in lots)
    assert len(lots) == sum(lot["inspected_day"] <= 42.0 for lot in g["lots"])
    for r in lots:
        if r["first_result"] == "fail":
            assert r["status"] == ("closed" if float(r["rectified_day"]) <= 42.0 else "open")
        else:
            assert r["status"] == "closed"
    for r in read(d / "issue_log.csv"):
        assert float(r["raised_day"]) <= 42.0
        assert (r["status"] == "closed") == (r["closed_day"] != "")
        assert r["overdue"] == str(int(r["status"] == "open" and float(r["due_day"]) < 42.0))


TEMPLATE = ("Week {week} ({status_date}): SPI {spi} ({spi_flag}), CPI {cpi} ({cpi_flag}), PV {pv}, EV {ev}, "
            "AC {ac}, BAC {bac}, SV {sv}, CV {cv}, EAC {eac}, VAC {vac}, plan {planned_pct}, earned {earned_pct}, "
            "amber {amber}, red {red}, n {n_activities}/{n_done}/{n_in_progress}/{n_not_started}, "
            "behind {n_critical_behind}, finish {baseline_finish_date}, lots {lots_inspected}/{lots_failed_first}/"
            "{first_pass_rate}/{lots_open}, issues {issues_raised}/{issues_open}/{issues_overdue}/"
            "{issues_high_open}, worst {worst_account} {worst_account_cpi}.")


def test_report_two_code_paths_agree_and_verify(led):
    _, _, d, _ = led
    f1 = report.facts(d, 6, START)
    f2 = report.facts_plain(d, 6, START)
    assert f1 == f2
    assert f1["status_date"] == "2027-04-12" and f1["week"] == "6" and f1["n_activities"] == "4"
    assert f1["bac"] == "35.0" and f1["amber"] == "0.95" and f1["red"] == "0.90"
    assert int(f1["n_done"]) + int(f1["n_in_progress"]) + int(f1["n_not_started"]) == 4
    assert report.placeholders(TEMPLATE) == set(f1)
    text = report.render(TEMPLATE, f1)
    chk = report.verify(text, f1, f2)
    assert chk["ok"] and chk["facts_checked"] == len(f1) and chk["stray_numbers"] == []


def test_report_verify_catches_tampering(led):
    _, _, d, _ = led
    f1 = report.facts(d, 6, START)
    text = report.render(TEMPLATE, f1)
    extra = report.verify(text + " Margin 12.5.", f1, f1)
    assert not extra["ok"] and extra["stray_numbers"] == ["12", "5"]
    changed = dict(f1, spi="1.07")
    assert report.verify(report.render(TEMPLATE, changed), changed, f1)["mismatched_facts"] == ["spi"]
    dropped = report.verify(text.replace(f"finish {f1['baseline_finish_date']}", "finish"), f1, f1)
    assert not dropped["ok"] and dropped["facts_not_in_text"] == ["baseline_finish_date"]
    # a ledger edited after the report was written is detected
    rows = read(d / "schedule_ledger.csv")
    rows[0]["budget_rmb_m"] = "11.0"
    with open(d / "schedule_ledger.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    assert not report.verify(text, f1, report.facts_plain(d, 6, START))["ok"]


def test_report_number_boundaries_and_labels():
    f = {"a": "1.0", "b": "10", "flag": "green"}
    assert report.verify("a 1.0 b 10 green", f, f)["ok"]
    assert report.verify("a 1.0 b 10 green 11.0", f, f)["stray_numbers"] == ["11", "0"]
    assert report.verify("a 1.05 b 10 green", f, f)["stray_numbers"] == ["1", "05"]
    zh = report.render("{a} {b} {flag}", f, {"green": "绿"})
    assert zh == "1.0 10 绿" and report.verify(zh, f, f, {"green": "绿"})["ok"]
    assert not report.verify(zh, f, f)["ok"]


def test_weekly_facts_on_tiny_ledger(tmp_path):
    pd.DataFrame({"activity_id": ["A", "B", "C"], "baseline_finish": ["2027-01-05", "2027-02-01", "2027-01-20"],
                  "planned_pct": [100.0, 50.0, 0.0], "actual_pct": [100.0, 40.0, 0.0],
                  "baseline_critical": [1, 1, 0], "budget_rmb_m": [10.0, 30.0, 60.0]}
                 ).to_csv(tmp_path / "schedule_ledger.csv", index=False)
    pd.DataFrame({"week": [1, 2], "pv": [10.0, 25.0], "ev": [9.0, 22.0], "ac": [9.5, 24.0], "sv": [-1.0, -3.0],
                  "cv": [-0.5, -2.0], "spi": [0.9, 0.88], "cpi": [0.947, 0.9167], "eac": [105.6, 109.09],
                  "vac": [-5.6, -9.09], "spi_flag": ["amber", "red"], "cpi_flag": ["amber", "amber"]}
                 ).to_csv(tmp_path / "evm_weekly.csv", index=False)
    pd.DataFrame({"lot_id": ["1", "2", "3", "4"], "first_result": ["pass", "fail", "pass", "fail"],
                  "status": ["closed", "open", "closed", "closed"]}).to_csv(tmp_path / "quality_lots.csv", index=False)
    pd.DataFrame({"issue_id": ["1", "2", "3"], "severity": ["high", "low", "high"],
                  "status": ["open", "open", "closed"], "overdue": [1, 0, 0]}).to_csv(tmp_path / "issue_log.csv", index=False)
    pd.DataFrame({"account": ["x", "y", "z"], "ev_rmb_m": [10.0, 12.0, 0.0], "ac_rmb_m": [10.0, 14.0, 0.0]}
                 ).to_csv(tmp_path / "investment_by_account.csv", index=False)
    f = report.facts(tmp_path, 2, "2027-01-01")
    assert f == report.facts_plain(tmp_path, 2, "2027-01-01")
    expected = {"week": "2", "status_date": "2027-01-15", "bac": "100.0", "pv": "25.0", "ev": "22.0", "ac": "24.0",
                "sv": "-3.0", "cv": "-2.0", "spi": "0.88", "cpi": "0.92", "eac": "109.1", "vac": "-9.1",
                "planned_pct": "25.0", "earned_pct": "22.0", "spi_flag": "red", "cpi_flag": "amber",
                "n_activities": "3", "n_done": "1", "n_in_progress": "1", "n_not_started": "1",
                "n_critical_behind": "1", "baseline_finish_date": "2027-02-01", "lots_inspected": "4",
                "lots_failed_first": "2", "first_pass_rate": "50.0", "lots_open": "1", "issues_raised": "3",
                "issues_open": "2", "issues_overdue": "1", "issues_high_open": "1", "worst_account": "y",
                "worst_account_cpi": "0.86", "amber": "0.95", "red": "0.90"}
    assert f == expected


def test_posteval_helpers():
    assert posteval.pct(110.0, 100.0) == pytest.approx(10.0) and posteval.pct(90.0, 100.0) == pytest.approx(-10.0)
    v = posteval.account_variances({"a": 100.0, "b": 50.0, "z": 0.0}, {"a": 103.0, "b": 55.0, "z": 0.0})
    assert set(v) == {"a", "b"} and v["b"]["var_pct"] == pytest.approx(10.0)
    assert posteval.worst(v) == ("b", pytest.approx(10.0))
    assert posteval.largest_overrun({"a": 10.0, "b": 20.0, "c": 5.0}, {"a": 12.0, "b": 21.0, "c": 50.0}, {"a", "b"}) == ("a", 2.0)
    assert posteval.verdict(1.2, 1.2) == "meets" and posteval.verdict(1.21, 1.2) == "exceeds"
