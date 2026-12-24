"""Change matrix, recovery measures, plan export and workbook. Everything here uses SIMULATED events."""
import copy
import datetime as dt
import itertools
import json
import re
import subprocess
import sys
import zipfile

import openpyxl
import pytest

from dcpm import change_impact as ci
from dcpm import cpm, msproject
from dcpm.ledger import day_to_date

RATES = {"normal_hours_per_day": 8, "overtime_hours_per_day": 2, "overtime_efficiency": 0.5, "overtime_limit_days": 20,
         "overtime_pay_multiple": 1.5, "labour_rate_rmb_per_hour": 10, "overlap_share": 0.5, "overlap_loss": 0.2,
         "notice_days": 2, "overtime_risk_classes": ["civil"], "overlap_pairs": [{"first": "A", "second": "B"}]}


@pytest.fixture(scope="module")
def cfg(root):
    return ci.load_events(root / "config" / "change_events.json")


@pytest.fixture(scope="module")
def plan(root, results):
    net = cpm.load_wbs(root / "config" / "wbs.csv")
    return ci.Plan.of(net, cpm.scaled(net, results["schedule"]["duration_scale"]))


@pytest.fixture(scope="module")
def out(results):
    return results["change_impact"]


def small(d, links, crew=1.0):
    ids = ["M", *"ABCDEFG"[:len(d)]]
    info = [{"id": i, "name": i, "discipline": "x", "crew": crew, "weight": 1.0, "account": "x", "risk": "civil",
             "fixed": False} for i in ids]
    rel = [(ids.index(a), ids.index(b), t, float(lag)) for a, b, t, lag in links]
    return ci.Plan.of(cpm.Network(ids, [0.0, *map(float, d)], rel, info), [0.0, *d])


CHAIN = [("M", "A", "FS", 0), ("A", "B", "FS", 0)]


def event(day, *steps):
    return {"id": "EV", "day": day, "type": "site delay", "title": "", "cause": "", "responsible": "", "ledger_ref": None,
            "cost_level": "low", "steps": [{"id": i, "name": i, "days": d, "after": a, "holds": h} for i, d, a, h in steps]}


# ------------------------------------------------------------------ the plan and the hand calculation

def test_no_event_leaves_the_plan_unchanged(plan, results, out):
    same = ci.insert(plan, [])
    assert len(same.net.ids) == 82 and round(same.finish) == 479
    assert same.finish == plan.finish == pytest.approx(results["schedule"]["baseline_finish_days"], abs=1e-6)
    assert same.path() == results["schedule"]["critical_path"]
    assert out["no_event"]["activities"] == 82


def test_hand_calculation(out):
    want = {"finish_before": 20, "finish_after": 22, "float_before": 6, "float_used": 6, "days_added": 2,
            "path_before": ["A", "B", "D"], "path_after": ["A", "C", "EV.1", "D"]}
    assert ci.hand_example() == want == out["hand_example"]


def test_work_beside_other_work_costs_less_than_its_length():
    # A runs days 0-10, B 10-20. Paper work days 4-9 runs beside A; 3 days of rework follow A: B starts on day 13.
    p = small([10, 10], CHAIN)
    e = event(4, ("S1", 5, [], []), ("S2", 3, ["S1", "A"], ["B"]))
    x = ci.assess(p, e)
    assert (x["completion_days"], x["extra_work_days"], x["rule_of_thumb_days"]) == (3, 8, 8)
    assert x["float_of"] == "A" and x["float_used"] == 0
    # same steps on day 9: paper work ends day 14, rework day 17
    assert ci.assess(p, event(9, ("S1", 5, [], []), ("S2", 3, ["S1", "A"], ["B"])))["completion_days"] == 7


def test_extra_work_that_ends_early_changes_nothing():
    x = ci.assess(small([10, 10], CHAIN), event(2, ("S1", 5, [], ["B"])))
    assert x["completion_days"] == 0 == x["float_used"] and x["rule_of_thumb_days"] == 5
    # with float: E.g. C (4 days) beside B (10): float 6, start slips 3, 3 left
    p = small([5, 10, 4], [("M", "A", "FS", 0), ("A", "B", "FS", 0), ("A", "C", "FS", 0)])
    y = ci.assess(p, event(5, ("S1", 3, [], ["C"])))
    assert [y[k] for k in ("float_before", "float_used", "float_left", "completion_days")] == [6, 3, 3, 0]
    z = ci.assess(p, event(5, ("S1", 8, [], ["C"])))
    assert [z[k] for k in ("float_before", "float_used", "float_left", "completion_days")] == [6, 6, 0, 2]


def test_float_is_measured_on_the_predecessor_that_finishes_last():
    # B (days 5-15) and C (5-9) both come before D (15-20); 3 days of extra work follow both
    p = small([5, 10, 4, 5], [("M", "A", "FS", 0), ("A", "B", "FS", 0), ("A", "C", "FS", 0), ("B", "D", "FS", 0), ("C", "D", "FS", 0)])
    x = ci.assess(p, event(5, ("S1", 3, ["C", "B"], ["D"])))
    assert (x["float_of"], x["float_before"], x["float_used"], x["completion_days"]) == ("B", 0, 0, 3)


# ------------------------------------------------------------------ the twelve events

def test_events_file(cfg, plan, root):
    ci.check_events(plan, cfg["events"])
    assert cfg["simulated"] is True and len(cfg["events"]) == 12
    ledger = {r.split(",")[0]: r.split(",") for r in (root / "ledger" / "issue_log.csv").read_text().splitlines()[1:]}
    for e in cfg["events"]:
        assert e["cause"] and e["responsible"] and e["cost_level"] in cfg["cost_level_bands"]
        if e["ledger_ref"]:
            entry = ledger[e["ledger_ref"]]
            assert entry[1] == e["type"] and int(float(entry[5])) == e["day"]
    assert {e["type"] for e in cfg["events"]} == set(ci.TYPES)


@pytest.mark.parametrize("change, message", [
    (lambda e: e.update(id="CE-02"), "used twice"),
    (lambda e: e.update(type="bad weather"), "unknown type"),
    (lambda e: e["steps"][0].update(days=0), "positive"),
    (lambda e: e["steps"][0].update(holds=["Z99"]), "unknown activity"),
    (lambda e: e["steps"][0].update(after=["Z99"]), "unknown activity"),
    (lambda e: e["steps"][0].update(holds=["C02"]), "already started"),            # in progress on day 30
    (lambda e: e["steps"][0].update(after=["C01"]), "already finished"),
    (lambda e: e["steps"][0].update(holds=[]), "holds no activity")])
def test_senseless_events_are_refused(cfg, plan, change, message):
    events = copy.deepcopy(cfg["events"])
    change(events[0])
    with pytest.raises(ValueError, match=message):
        ci.check_events(plan, events)


def test_matrix_recomputes_and_two_methods_agree(cfg, plan, out):
    for e, x in zip(cfg["events"], out["events"]):
        y = ci.assess(plan, e)
        after = ci.insert(plan, [e])
        bf = cpm.longest_path_bellman_ford(after.net, after.d)          # third way: edge relaxation
        assert max(bf + after.d) - plan.finish == pytest.approx(y["completion_days"], abs=1e-9)
        assert y["formula_days"] == pytest.approx(y["completion_days"], abs=1e-9)
        assert y["float_before"] == pytest.approx(plan.at(y["float_of"], "tf"), abs=1e-9)
        assert y["float_before"] == pytest.approx(y["float_used"] + y["float_left"], abs=1e-9)
        for k in ("completion_days", "float_before", "float_used", "extra_work_days", "rule_of_thumb_days"):
            assert x[k] == pytest.approx(y[k], abs=1e-6)
        assert x["affected"] == y["affected"] and x["affected"]
        assert x["date"] == day_to_date(out["start_date"], e["day"])


def test_summary_numbers(cfg, plan, out):
    days = [x["completion_days"] for x in out["events"]]
    assert out["events_that_move_finish"] == sum(d > 0.01 for d in days) and out["events_absorbed"] == 12 - sum(d > 0.01 for d in days)
    assert [f["id"] for f in out["full_analysis"]] == [out["events"][k]["id"] for k in sorted(range(12), key=lambda k: -days[k])[:3]]
    assert out["largest_days"] == max(days) and out["third_largest_days"] == sorted(days)[-3]
    assert out["sum_of_single_results_days"] == pytest.approx(sum(days), abs=1e-5)
    assert out["all_together_days"] == pytest.approx(ci.insert(plan, cfg["events"]).finish - plan.finish, abs=1e-6)
    assert out["all_together_days"] < out["sum_of_single_results_days"]
    rt = out["rule_of_thumb"]
    assert rt["same_as_network"] + rt["different"] == 12 and rt["too_high"] == rt["different"]      # README wording


def test_full_analysis_dates_and_paths(cfg, plan, out):
    for f in out["full_analysis"]:
        after = ci.insert(plan, [next(e for e in cfg["events"] if e["id"] == f["id"])])
        assert f["finish_after_date"] == day_to_date(out["start_date"], after.finish)
        assert f["finish_before_date"] == out["no_event"]["finish_date"]
        assert f["path_after"] == after.path() and f["path_before"] == plan.path()
        assert any(s["id"] in f["path_after"] for s in f["steps"])
        moved = {b["id"] for b in f["bars"] if b["before"] and b["after"][0] > b["before"][0]}
        assert moved and "X51" in moved
        for s in f["steps"]:
            assert s["start_day"] >= next(x["day"] for x in out["events"] if x["id"] == f["id"])


# ------------------------------------------------------------------ winning days back

def test_overtime_hand_values():
    # 2 extra hours at 50 % on 8 hours: an overtime day does 1.125 days of work
    assert ci.overtime_effect(9, RATES) == {"days_on": pytest.approx(8), "saved": pytest.approx(1)}
    assert ci.overtime_effect(90, RATES) == {"days_on": 20, "saved": pytest.approx(2.5)}          # 20-day limit
    # 8 days x 2 h x 1.5 = 24 paid hours, less 1 day x 8 h = 16 hours x crew 3 x RMB 10
    assert ci.overtime_cost(9, 3, RATES) == pytest.approx(480)


def test_overlap_hand_values():
    p = small([10, 10], CHAIN, crew=4)
    q = ci.apply(p, "overlap", [("A", "B")], RATES)
    assert (q.at("B", "es"), q.at("B", "ef")) == (5, 16)             # starts 5 earlier, takes 1 day longer
    assert ci.overlap_cost(10, 4, RATES) == pytest.approx(320)       # 1 day x 8 h x crew 4 x RMB 10
    short = ci.apply(small([10, 1], CHAIN), "overlap", [("A", "B")], RATES)
    assert short.at("B", "ef") == short.at("A", "ef") == 10          # the second never finishes before the first
    with pytest.raises(ValueError):
        ci.apply(p, "overlap", [("B", "A")], RATES)


def test_only_work_after_the_notice_period_may_change():
    p = small([10, 10, 10], [*CHAIN, ("B", "C", "FS", 0)])
    assert set(ci.options(p, 8, "overtime", RATES)) == {"B", "C"}    # B starts day 10 = 8 + 2 days' notice
    assert set(ci.options(p, 8.5, "overtime", RATES)) == {"C"}
    assert ci.options(p, 8, "overlap", RATES) == {}                  # A has started
    p.net.info[3]["risk"] = "procurement"
    assert set(ci.options(p, 8, "overtime", RATES)) == {"B"}


def test_recovery_cannot_be_improved(cfg, plan, out):
    """Overtime: everything on at once wins no more. Overlap: no subset of the pairs wins more."""
    r = cfg["recovery"]
    for f in out["full_analysis"]:
        e = next(x for x in cfg["events"] if x["id"] == f["id"])
        after = ci.insert(plan, [e])
        for m, v in ci.compare(plan, e, r).items():
            assert v["days_won_back"] == pytest.approx(f["recovery"][m]["days_won_back"], abs=1e-6)
            assert v["labour_cost_rmb"] == pytest.approx(f["recovery"][m]["labour_cost_rmb"], abs=1e-3)
            pool = list(ci.options(after, e["day"], m, r))
            sets = [pool] if m == "overtime" else [c for k in range(len(pool) + 1) for c in itertools.combinations(pool, k)]
            best = min(ci.apply(after, m, c, r).finish for c in sets)
            assert max(best, plan.finish) == pytest.approx(max(v["finish_after"], plan.finish), abs=1e-9)
            chosen = [tuple(c) if m == "overlap" else c for c in v["chosen"]]
            for c in chosen:                                          # nothing superfluous is paid for
                less = ci.apply(after, m, [x for x in chosen if x != c], r).finish
                assert less > max(v["finish_after"], plan.finish) + 1e-6
            assert v["days_won_back"] + v["days_still_late"] == pytest.approx(f["days_added"], abs=1e-6)


def test_cheapest_overlap(cfg, plan, out):
    """No set of overlaps with the same gain costs less than the one the README names."""
    r = cfg["recovery"]
    for f in out["full_analysis"]:
        e = next(x for x in cfg["events"] if x["id"] == f["id"])
        after, v, low = ci.insert(plan, [e]), f["recovery"]["overlap"], f["cheapest_overlap"]
        cost = ci.options(after, e["day"], "overlap", r)
        assert low["sets_tried"] == 2 ** len(cost)
        chosen = [tuple(o) for o in low["chosen"]]
        reached = max(plan.finish, ci.apply(after, "overlap", chosen, r).finish)
        assert after.finish - reached == pytest.approx(v["days_won_back"], abs=1e-6)
        assert low["labour_cost_rmb"] == pytest.approx(sum(cost[o] for o in chosen), abs=1e-3)
        assert low["labour_cost_rmb"] <= v["labour_cost_rmb"] + 1e-3
        for k in range(len(cost) + 1):
            for c in itertools.combinations(cost, k):
                if sum(cost[o] for o in c) < low["labour_cost_rmb"] - 0.01:
                    assert max(plan.finish, ci.apply(after, "overlap", c, r).finish) > reached + 1e-6
    dearer = [f["id"] for f in out["full_analysis"]
              if f["recovery"]["overlap"]["labour_cost_rmb"] > f["cheapest_overlap"]["labour_cost_rmb"] + 1]
    assert dearer == ["CE-08"]                                       # README names this one only


def test_recovery_takes_the_cheaper_option_first():
    # B and C follow each other; one day is needed; either alone gives it; C has the smaller crew
    p = small([10, 9, 9], [*CHAIN, ("B", "C", "FS", 0)])
    p.net.info[2]["crew"], p.net.info[3]["crew"] = 5.0, 2.0
    assert ci.recover(p, p.finish - 1, 0, "overtime", RATES)["chosen"] == ["C"]


def test_readme_claims_about_recovery(out):
    big, checks = out["full_analysis"][0], out["recovery_checks"]
    assert all(v["days_still_late"] > 1 for v in big["recovery"].values())
    for f in out["full_analysis"]:
        assert f["recovery"]["overlap"]["days_won_back"] >= f["recovery"]["overtime"]["days_won_back"] - 1e-6
    for c in checks.values():
        x = c["days_won_back"][big["id"]]
        assert x["overlap"] > x["overtime"]
    assert (checks["overtime_efficiency_high"]["days_won_back"][big["id"]]["overtime"]
            > checks["overlap_loss_high"]["days_won_back"][big["id"]]["overlap"])            # both changes: order flips
    assert max(s["days"] for s in big["steps"]) == next(s["days"] for s in big["steps"] if "Make" in s["name"])


# ------------------------------------------------------------------ files

def test_project_xml_round_trip(root, plan, out, results, tmp_path):
    path = root / "change_control" / "baseline.xml"
    net, d = msproject.read(path)
    r = cpm.passes(net, d)
    assert len(net.ids) == 82 and net.ids == plan.net.ids
    assert sorted(net.relations) == sorted(plan.net.relations)
    assert float(r["finish"]) == pytest.approx(plan.finish, abs=1 / 24)
    assert cpm.critical_path(net, r) == plan.path()
    assert out["xml"]["critical_activities"] == results["schedule"]["critical_activities"] == 21
    again = tmp_path / "again.xml"
    msproject.write(again, plan.net, plan.d, out["start_date"], "x", "y")
    body = lambda p: re.sub(r"<(Title|Author)>.*?</\1>", "", p.read_text(encoding="utf-8"))  # noqa: E731
    assert body(again) == body(path)


def test_clock():
    t = lambda day, end: msproject.clock("2027-03-01", day, end)  # noqa: E731
    assert t(0, False) == dt.datetime(2027, 3, 1, 8) and t(1, False) == dt.datetime(2027, 3, 2, 8)
    assert t(1, True) == dt.datetime(2027, 3, 1, 17)
    assert t(0.5, True) == dt.datetime(2027, 3, 1, 12) and t(0.5, False) == dt.datetime(2027, 3, 1, 13)
    assert t(0.75, True) == dt.datetime(2027, 3, 1, 15)


def test_projectlibre_record_matches_plan_and_guide(root, results, out):
    p, u = results["projectlibre_check"], results["projectlibre_check"]["progress_update"]
    assert p["window_opened"] is False and p["activities"] == 82 and p["critical_activities"] == 21
    assert p["largest_finish_difference_minutes"] == 0 == p["critical_flags_different"]
    assert p["finish"] == out["xml"]["finish_time"] and p["xml_finish_days"] == pytest.approx(out["xml"]["finish_days"])
    assert u["finish"] == u["finish_cpm"]
    guide = (root / "docs" / "projectlibre-steps.md").read_text(encoding="utf-8")
    for text in (p["finish"], u["finish"], *[f for _, f in u["entered"].values()]):
        assert text.replace("T", " ")[:16] in guide or text[:10] in guide
    done = (root / "change_control" / "projectlibre" / "dc-plan-update-1.pod").exists()
    assert ("not done yet" in guide) is not done
    assert ("not done yet" in (root / "README.md").read_text(encoding="utf-8")) is not done


def test_workbook_has_every_event_and_live_formulas(root, out, results):
    path = root / "change_control" / "change_impact.xlsx"
    f, v = openpyxl.load_workbook(path), openpyxl.load_workbook(path, data_only=True)
    s, w = v["Change matrix"], f["Change matrix"]
    rows = {r[0].value: r for r in s.iter_rows(min_row=6, max_row=17)}
    for x in out["events"]:
        r = rows[x["id"]]
        got = [c.value for c in r]
        assert got[5] == x["cause"] and got[6] == x["responsible"] and got[9] == ", ".join(x["affected"])
        assert got[12] == pytest.approx(x["float_before"], abs=1e-6) and got[13] == pytest.approx(x["float_used"], abs=1e-6)
        assert got[15] == pytest.approx(x["completion_days"], abs=1e-6)
        assert str(got[16])[:10] == x["finish_after_date"]
        assert all(str(w[f"{c}{r[0].row}"].value).startswith("=") for c in "KMNOPQ")
    n = sum(c.data_type == "f" for ws in f for line in ws.iter_rows() for c in line)
    assert n == results["workbook_check"]["formulas"] > 5000
    got = [[c.value for c in r] for r in v["Recovery"].iter_rows(min_row=6, max_row=11)]
    want = [(x["id"], m, x["recovery"][m]) for x in out["full_analysis"] for m in ("overtime", "overlap")]
    for g, (i, m, y) in zip(got, want):
        assert g[0] == i and g[2] == m and str(g[6])[:10] == y["finish_after_date"]
        assert g[7] == pytest.approx(y["days_won_back"], abs=1e-6) and g[9] == pytest.approx(y["labour_cost_rmb"], abs=1e-3)


def test_workbook_is_the_one_that_was_recalculated(root, results, tmp_path, cfg):
    c = results["workbook_check"]
    assert c["different_from_python"] == 0 == c["changed_input"]["different_from_python"]
    assert c["changed_notice"]["different_from_python"] == 0 and c["changed_notice"]["formulas"] == c["formulas"]
    sys.path[:0] = [str(root / "tools"), str(root / "scripts")]
    import check_workbook
    import run_change_impact
    from dcpm import workbook
    committed = root / "change_control" / "change_impact.xlsx"
    assert check_workbook.content_hash(committed) == c["content_sha256"]
    plan, out, _ = run_change_impact.study(cfg)
    workbook.write(tmp_path / "new.xlsx", plan, cfg, json.loads(json.dumps(out)))
    count, wrong = check_workbook.compare(committed, tmp_path / "new.xlsx")
    assert wrong == [] and count == c["formulas"]
    a, b = openpyxl.load_workbook(committed), openpyxl.load_workbook(tmp_path / "new.xlsx")
    for ws in a:                                                      # same formulas and texts, not only the same values
        assert [[x.value for x in line] for line in ws.iter_rows()] == [[x.value for x in line] for line in b[ws.title].iter_rows()]
    sheet = a["CE-11"]                                                # the switches follow the notice period
    head = next(r[0].row for r in sheet.iter_rows() if r[0].value == "ID")
    m12 = next(r[0].row for r in sheet.iter_rows(min_row=head) if r[0].value == "M12")
    assert "Assumptions!$B$7" in sheet[f"N{m12}"].value and "Assumptions!$B$7" in sheet["D14"].value
    assert a["Assumptions"]["A7"].value.startswith("Notice")


def test_files_carry_no_names(root):
    with zipfile.ZipFile(root / "change_control" / "change_impact.xlsx") as z:
        props = z.read("docProps/core.xml").decode() + z.read("docProps/app.xml").decode()
        everything = b"".join(z.read(n) for n in z.namelist()).decode("utf-8", "ignore")
    assert set(re.findall(r"<(?:dc:creator|cp:lastModifiedBy)>(.*?)<", props)) == {"Wenjie Luo"}
    assert not re.search(r"[A-Za-z]:\\|Users[\\/]", everything)
    pdf = (root / "change_control" / "change_impact.pdf").read_bytes()
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 1 and b"Users" not in pdf


def test_mutation_record_is_current(root, results):
    m = results["mutation_change"]
    assert m["caught"] == m["mutants"] >= 10
    p = subprocess.run([sys.executable, str(root / "tools" / "mutation_check.py"), "--check"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout
