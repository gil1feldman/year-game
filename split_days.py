# -*- coding: utf-8 -*-
"""
מפצל את on_this_day.json לקובץ קטן לכל יום (data/MM-DD.json) עבור המשחק,
ומסנן פריטים לא שמישים:
  - השנה מופיעה בטקסט (מסגיר את התשובה)
  - טקסט קצר מדי או טקסט שהוא רק תאריך ("20 בפברואר")
שדות בקובץ היום: y=שנה, t=טקסט, m=ערך מרכזי, b=שנת לידה, d=שנת פטירה
"""
import json, re, sys, time
from pathlib import Path

t0 = time.time()
src = Path(sys.argv[1] if len(sys.argv) > 1 else "on_this_day.json")
out = Path(sys.argv[2] if len(sys.argv) > 2 else "data")
out.mkdir(exist_ok=True)

MONTHS = "ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר"
DATE_ONLY = re.compile(rf"^\d{{1,2}} ב({MONTHS})$")

data = json.loads(src.read_text("utf-8"))["days"]
kept = dropped = 0
index = {}
for key, day in data.items():
    o = {"title": day["title"]}
    for cat in ("events", "births", "deaths"):
        rows = []
        for it in day[cat]:
            t = it["text"].strip()
            if it.get("year_in_text") or len(t) < 8 or DATE_ONLY.match(t):
                dropped += 1
                continue
            r = {"y": it["year"], "t": t}
            if it.get("main"): r["m"] = it["main"]
            if "birth_year" in it: r["b"] = it["birth_year"]
            if "death_year" in it: r["d"] = it["death_year"]
            rows.append(r)
            kept += 1
        o[cat] = rows
    (out / f"{key}.json").write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), "utf-8")
    index[key] = {c: len(o[c]) for c in ("events", "births", "deaths")}

(out / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), "utf-8")
size = sum(f.stat().st_size for f in out.glob("*.json")) / 1e6
print(f"ימים: {len(index)} | נשמרו {kept:,} פריטים | סוננו {dropped:,} | גודל כולל {size:.1f}MB")
print(f"זמן ריצה: {time.time() - t0:.1f} שניות")
