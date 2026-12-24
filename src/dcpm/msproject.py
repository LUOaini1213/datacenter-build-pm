"""Write a plan as Microsoft Project XML and read such a file back.

Calendar: seven working days a week, eight hours a day (08:00-12:00, 13:00-17:00),
so one plan day is one calendar day.  The format stores minutes, therefore every
duration is rounded to a whole minute first and the dates follow from the rounded
durations.
"""
from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET

import numpy as np

from . import cpm

NS = "http://schemas.microsoft.com/project"
MINUTES = 480
LINK = {"FF": 0, "FS": 1, "SS": 3}


def rounded(d) -> np.ndarray:
    return np.round(np.asarray(d, dtype=float) * MINUTES) / MINUTES


def clock(start: str, day: float, finish: bool) -> dt.datetime:
    """Date and time of a day number; a finish at the end of a day is 17:00, a start there is 08:00 next day."""
    total = int(round(day * MINUTES))
    n, m = divmod(total, MINUTES)
    if finish and m == 0 and total > 0:
        n, m = n - 1, MINUTES
    lunch = 60 if (m > MINUTES // 2 or (m == MINUTES // 2 and not finish)) else 0
    return dt.datetime.combine(dt.date.fromisoformat(start), dt.time(8)) + dt.timedelta(days=n, minutes=m + lunch)


def write(path, net: cpm.Network, d, start: str, title: str, author: str) -> dict:
    d = rounded(d)
    r = cpm.passes(net, d)
    ET.register_namespace("", NS)
    root = ET.Element(f"{{{NS}}}Project")

    def put(parent, **fields):
        for k, v in fields.items():
            ET.SubElement(parent, f"{{{NS}}}{k}").text = v.isoformat() if isinstance(v, dt.datetime) else str(v)

    finish = clock(start, float(r["finish"]), True)
    put(root, SaveVersion=14, Name="baseline.xml", Title=title, Author=author, CreationDate=clock(start, 0, False),
        ScheduleFromStart=1, StartDate=clock(start, 0, False), FinishDate=finish, CriticalSlackLimit=0,
        CalendarUID=1, DefaultStartTime="08:00:00", DefaultFinishTime="17:00:00", MinutesPerDay=MINUTES,
        MinutesPerWeek=7 * MINUTES, DaysPerMonth=30, DefaultTaskType=1, DurationFormat=7, WorkFormat=2,
        NewTasksAreManual=0)
    cal = ET.SubElement(ET.SubElement(root, f"{{{NS}}}Calendars"), f"{{{NS}}}Calendar")
    put(cal, UID=1, Name="Seven days", IsBaseCalendar=1, BaseCalendarUID=-1)
    week = ET.SubElement(cal, f"{{{NS}}}WeekDays")
    for day in range(1, 8):
        w = ET.SubElement(week, f"{{{NS}}}WeekDay")
        put(w, DayType=day, DayWorking=1)
        times = ET.SubElement(w, f"{{{NS}}}WorkingTimes")
        for a, b in (("08:00:00", "12:00:00"), ("13:00:00", "17:00:00")):
            put(ET.SubElement(times, f"{{{NS}}}WorkingTime"), FromTime=a, ToTime=b)
    tasks = ET.SubElement(root, f"{{{NS}}}Tasks")
    for k, info in enumerate(net.info):
        minutes = int(round(d[k] * MINUTES))
        t = ET.SubElement(tasks, f"{{{NS}}}Task")
        milestone = minutes == 0
        put(t, UID=k + 1, ID=k + 1, Name=f"{info['id']} {info['name']}", Type=1, IsNull=0, WBS=info["id"],
            OutlineNumber=k + 1, OutlineLevel=1, Priority=500,
            Start=clock(start, float(r["es"][k]), milestone and r["es"][k] > 0),
            Finish=clock(start, float(r["ef"][k]), r["ef"][k] > 0),
            Duration=f"PT{minutes // 60}H{minutes % 60}M0S", DurationFormat=7, Estimated=0,
            Milestone=int(milestone), Summary=0, Critical=int(r["tf"][k] <= 1e-6), ConstraintType=0, CalendarUID=-1)
        for i, j, typ, lag in net.relations:
            if j == k:
                put(ET.SubElement(t, f"{{{NS}}}PredecessorLink"), PredecessorUID=i + 1, Type=LINK[typ], CrossProject=0,
                    LinkLag=int(round(lag * MINUTES * 10)), LagFormat=7)
    ET.indent(root)
    with open(path, "wb") as f:
        f.write(b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n")
    return {"activities": len(net.ids), "links": len(net.relations), "finish_days": float(r["finish"]),
            "finish_time": finish.isoformat(), "critical_activities": int(np.sum(r["tf"] <= 1e-6))}


def read(path) -> tuple[cpm.Network, np.ndarray]:
    """Network and durations from the file alone (its stored dates are ignored)."""
    tag = lambda x: f"{{{NS}}}{x}"  # noqa: E731
    root = ET.parse(path).getroot()
    per_day = float(root.findtext(tag("MinutesPerDay")))
    kind = {str(v): k for k, v in LINK.items()}
    tasks = root.find(tag("Tasks")).findall(tag("Task"))
    where = {t.findtext(tag("UID")): k for k, t in enumerate(tasks)}
    ids, d, rel = [], [], []
    for k, t in enumerate(tasks):
        ids.append(t.findtext(tag("WBS")))
        h, m = re.fullmatch(r"PT(\d+)H(\d+)M0S", t.findtext(tag("Duration"))).groups()
        d.append((60 * int(h) + int(m)) / per_day)
        for p in t.findall(tag("PredecessorLink")):
            rel.append((where[p.findtext(tag("PredecessorUID"))], k, kind[p.findtext(tag("Type"))],
                        float(p.findtext(tag("LinkLag"))) / 10 / per_day))
    return cpm.Network(ids, np.array(d), rel, [{"id": i} for i in ids]), np.array(d)
