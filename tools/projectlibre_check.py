"""Load change_control/baseline.xml with ProjectLibre's own import and scheduling code, without opening its window.

  msiexec /a ProjectLibre-1.9.8.msi /qn TARGETDIR=<folder>      (unpacks the installer, installs nothing)
  python tools/projectlibre_check.py <folder>/ProjectLibre      (needs: pip install JPype1==1.8.1)

Compares every finish time and critical flag with cpm.py, then enters the progress update of
docs/projectlibre-steps.md and compares the new finish.  This checks the file and the numbers in the guide.  It is not
a person working in ProjectLibre.  Writes results/projectlibre_check.json.
"""
from __future__ import annotations

import datetime as dt
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dcpm import cpm, msproject  # noqa: E402
from dcpm.jsonio import dump_json, load_json  # noqa: E402

XML = ROOT / "change_control" / "baseline.xml"
UPDATE = {"C01": ("2027-03-01T08:00", "2027-03-23T17:00"), "C02": ("2027-03-24T08:00", "2027-04-27T17:00")}
ZERO = dt.datetime(1970, 1, 1)


def main() -> int:
    import jpype
    home = Path(sys.argv[1])
    jpype.startJVM(str(home / "runtime" / "bin" / "server" / "jvm.dll"), "-Xmx400m", "-Djava.awt.headless=true",
                   "-Duser.home=" + tempfile.mkdtemp(prefix="dcpm_pl_"),
                   classpath=[str(next((home / "app").glob("projectlibre-*.jar")))])
    J = jpype.JClass
    J("com.projectlibre1.session.SessionFactory").getInstance().setJobQueue(J("com.projectlibre1.job.JobQueue")("q", False))
    o = J("com.projectlibre1.session.LoadOptions")()
    o.setFileName(str(XML))
    o.setImporter("com.projectlibre1.exchange.MicrosoftImporter")
    o.setSync(True)
    o.setLocal(True)
    p = J("com.projectlibre1.pm.task.ProjectFactory").getInstance().openProject(o)
    p.recalculate()
    when = lambda ms: ZERO + dt.timedelta(milliseconds=int(ms))  # noqa: E731
    ms = lambda text: int((dt.datetime.fromisoformat(text) - ZERO).total_seconds() * 1000)  # noqa: E731
    tasks = {str(t.getName()).split()[0]: t for t in p.getTasks()}
    start = load_json(ROOT / "results" / "schedule.json")["start_date"]
    net, d = msproject.read(XML)
    r = cpm.passes(net, d)
    worst, flags = 0.0, 0
    for k, a in enumerate(net.ids):
        ours = msproject.clock(start, float(r["ef"][k]), r["ef"][k] > 0)
        worst = max(worst, abs((when(tasks[a].getEnd()) - ours).total_seconds()) / 60)
        flags += bool(tasks[a].isCritical()) != bool(r["tf"][k] <= 1e-6)
    out = {"program": next((home / "app").glob("projectlibre-*.jar")).stem.replace("projectlibre-", "ProjectLibre "), "window_opened": False,
           "activities": len(tasks), "critical_activities": sum(bool(t.isCritical()) for t in tasks.values()),
           "finish": when(p.getEnd()).isoformat(), "largest_finish_difference_minutes": worst,
           "critical_flags_different": flags}
    for a, (s, f) in UPDATE.items():
        tasks[a].setActualStart(ms(s))
        tasks[a].setActualFinish(ms(f))
        p.recalculate()
    d2 = d.copy()
    for a, (s, f) in UPDATE.items():       # both run whole days, so days = dates counted inclusive
        d2[net.index(a)] = (dt.date.fromisoformat(f[:10]) - dt.date.fromisoformat(s[:10])).days + 1
    ours = float(cpm.passes(net, d2)["finish"])
    out["progress_update"] = {"entered": {a: list(v) for a, v in UPDATE.items()}, "finish": when(p.getEnd()).isoformat(),
                              "finish_cpm": msproject.clock(start, ours, True).isoformat(), "finish_days_cpm": ours,
                              "days_later": ours - float(r["finish"])}
    out["xml_finish_days"] = float(r["finish"])
    dump_json(ROOT / "results" / "projectlibre_check.json", out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
