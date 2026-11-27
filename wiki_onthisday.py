# -*- coding: utf-8 -*-
"""
הורדת נתוני "היום בהיסטוריה" מוויקיפדיה העברית למשחק ניחוש שנים.

לכל יום: אירועים / נולדו / נפטרו, עם שנה, טקסט נקי והערך המרכזי.

שימוש:
    python wiki_onthisday.py                      # לפי ההגדרות למטה (ALL_DAYS)
    python wiki_onthisday.py --start 2026-11-27 --days 7
    python wiki_onthisday.py --all                # כל 366 הימים

ויקיפדיה מבקשת פרטי קשר ב-User-Agent. אפשר להגדיר משתנה סביבה:
    set WIKI_CONTACT=your@email        (Windows)
פלט: on_this_day.json (+ on_this_day_review.xlsx לבדיקה, אם מותקן pandas+openpyxl)
"""
import os, re, json, time, argparse, datetime as dt
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None

# ---------- הגדרות להרצה מ-Spyder (בלי ארגומנטים) ----------
ALL_DAYS = True        # True = כל 366 הימים | False = DAYS ימים מ-START
START = None           # למשל "2026-11-27"; None = היום
DAYS = 7

API = "https://he.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": f"YearGuessGame/1.0 ({os.environ.get('WIKI_CONTACT', 'personal project')})"}
MONTHS = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני",
          "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
CATS = {"events": ("אירוע",), "births": ("נולד", "לידות"), "deaths": ("נפטר", "מתו", "פטירות")}
BCE = re.compile(r'לפנה["״]?ס|לפני הספירה|לפסה"נ')

# ---------- ניקוי ויקיטקסט ----------
def strip_templates(s):
    out, depth, i = [], 0, 0
    while i < len(s):
        if s.startswith("{{", i):
            depth += 1; i += 2; continue
        if s.startswith("}}", i) and depth:
            depth -= 1; i += 2; continue
        if depth == 0:
            out.append(s[i])
        i += 1
    return "".join(out)

def clean(s):
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>/]*/>", "", s)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    s = strip_templates(s)
    s = re.sub(r"\[\[(?:קובץ|תמונה|File|Image):[^\]]*\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"'{2,}", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", s).strip(" ,;:")

DATE_LINK = re.compile(r"\d{1,2} ב(" + "|".join(MONTHS) + ")")

def links(s):
    res = []
    for m in re.finditer(r"\[\[([^\]|#]+)(?:[^\]]*)\]\]", s):
        t = m.group(1).strip()
        if re.fullmatch(r'\d{1,4}( לפנה"ס)?', t) or DATE_LINK.fullmatch(t):
            continue
        if t.split(":")[0] in ("קובץ", "תמונה", "קטגוריה", "File", "Image"):
            continue
        res.append(t)
    return res

def parse_year(tok):
    t = clean(tok)
    m = re.search(r"(\d{1,4})", t)
    if not m:
        return None
    y = int(m.group(1))
    return -y if BCE.search(t) else y

# ---------- פירוק עמוד ----------
LIFE = re.compile(r"\(\s*(נפטר|נפטרה|נולד|נולדה|מת|מתה)\s*(?:ב-?|בשנת\s*)?([^)]*?)\)")
# שנה בתחילת שורה, ואחריה מפריד: מקף ארוך / מקף מוקף רווחים / נקודתיים
YEAR_ONLY = re.compile(r'^(\[\[\d{1,4}(?: לפנה"ס)?\]\])\s+(.*)$')   # שנה בלי מפריד
HEAD = re.compile(r"^(\[\[[^\]]+\]\]|[^\[\]–—:]{1,25}?)\s*(?:[–—−]|\s-\s|:)\s*(.*)$")

def parse_item(year, raw):
    item = {"year": year}
    m = LIFE.search(raw)
    if m:
        y2 = parse_year(m.group(2))
        if y2 is not None:
            key = "death_year" if m.group(1).startswith(("נפטר", "מת")) else "birth_year"
            item[key] = y2
        raw = raw[:m.start()] + raw[m.end():]
    lk = links(raw)
    text = clean(raw)
    if not text:
        return None
    item["text"] = text
    item["main"] = lk[0] if lk else None
    item["links"] = lk[:5]
    # השנה עצמה מופיעה בטקסט - מסגיר את התשובה
    item["year_in_text"] = str(abs(year)) in re.findall(r"\d{3,4}", text)
    return item

def parse_page(wikitext):
    data = {k: [] for k in CATS}
    skipped = []
    cat, parent_year = None, None
    for line in wikitext.splitlines():
        h = re.match(r"^==\s*([^=].*?)\s*==\s*$", line)
        if h:   # רק כותרת רמה 2 משנה קטגוריה; === תת-כותרות נשארות באותה קטגוריה
            title = clean(h.group(1))
            cat = next((k for k, keys in CATS.items() if any(x in title for x in keys)), None)
            if any(x in title for x in ("חג", "מועד", "ראו גם", "קישורים")):
                cat = None      # חגים ומועדים / ראו גם - לא שייכים למשחק
            parent_year = None
            continue
        if cat is None or not line.startswith("*"):
            continue
        level = len(line) - len(line.lstrip("*"))
        body = line.lstrip("*").strip()
        if level >= 2 and parent_year is not None:
            it = parse_item(parent_year, body)     # תת-פריט של שורת שנה
            if it: data[cat].append(it)
            continue
        m = HEAD.match(body) or YEAR_ONLY.match(body)
        year = parse_year(m.group(1)) if m else None
        if year is None or abs(year) > 2100:
            skipped.append(body[:80]); parent_year = None; continue
        parent_year = year
        rest = m.group(2).strip()
        if not clean(rest):
            continue        # "* [[1945]]:" - הפריטים יבואו בשורות **
        it = parse_item(year, rest)
        if it: data[cat].append(it)
        else: skipped.append(body[:80])
    return data, skipped

# ---------- רשת ----------
def api(params, tries=4, post=False):
    params = {**params, "format": "json", "formatversion": 2}
    last = ""
    for a in range(tries):
        try:
            if post:
                r = requests.post(API, data=params, headers=HEADERS, timeout=30)
            else:
                r = requests.get(API, params=params, headers=HEADERS, timeout=30)
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}"
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", 5)))
        except requests.RequestException as e:
            last = str(e)[:100]
        time.sleep(2 * (a + 1))
    raise RuntimeError(f"API failed ({last}): {params.get('page') or params.get('titles', '')[:60]}")

def fetch_wikitext(title):
    j = api({"action": "parse", "page": title, "prop": "wikitext", "redirects": 1})
    if "error" in j:
        raise RuntimeError(j["error"].get("info"))
    return j["parse"]["wikitext"]

# ---------- ראשי ----------
def day_list(args):
    if args.all or (ALL_DAYS and not args.start):
        d0 = dt.date(2024, 1, 1)  # שנה מעוברת - כולל 29 בפברואר
        return [d0 + dt.timedelta(i) for i in range(366)]
    st = args.start or START
    start = dt.date.fromisoformat(st) if st else dt.date.today()
    return [start + dt.timedelta(i) for i in range(args.days or DAYS)]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start"); ap.add_argument("--days", type=int)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default="on_this_day.json")
    args = ap.parse_args()
    t0 = time.time()

    out_path = Path(args.out)
    result = json.loads(out_path.read_text("utf-8")) if out_path.exists() else {"days": {}}

    for d in day_list(args):
        key, title = f"{d.month:02d}-{d.day:02d}", f"{d.day} ב{MONTHS[d.month - 1]}"
        try:
            parsed, skipped = parse_page(fetch_wikitext(title))
        except Exception as e:
            print(f"  ✗ {title}: {e}"); continue
        result["days"][key] = {"title": title, **parsed}
        print(f"  ✓ {title}: אירועים {len(parsed['events'])} | נולדו {len(parsed['births'])} "
              f"| נפטרו {len(parsed['deaths'])} | דולגו {len(skipped)}")
        for s in skipped[:3]:
            print(f"      דילוג: {s}")
        time.sleep(0.5)

    result["days"] = dict(sorted(result["days"].items()))
    result["generated"] = dt.datetime.now().isoformat(timespec="seconds")
    result["source"] = "he.wikipedia.org (CC BY-SA 4.0)"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf-8")
    print(f"\nנשמר: {out_path.resolve()}  ({len(result['days'])} ימים)")

    try:  # קובץ בדיקה באקסל
        import pandas as pd
        heb = {"events": "אירוע", "births": "נולד", "deaths": "נפטר"}
        rows = [{"יום": v["title"], "קטגוריה": heb[c], "שנה": it["year"], "טקסט": it["text"],
                 "ערך מרכזי": it.get("main"),
                 "השנה מופיעה בטקסט": it["year_in_text"]}
                for v in result["days"].values() for c in CATS for it in v[c]]
        x = out_path.with_name(out_path.stem + "_review.xlsx")
        pd.DataFrame(rows).to_excel(x, index=False)
        print(f"קובץ בדיקה: {x.resolve()}")
    except Exception as e:
        print(f"(דילוג על קובץ אקסל: {e})")

    el = time.time() - t0
    print(f"\nזמן ריצה: {el:.1f} שניות ({el / 60:.2f} דקות)")

if __name__ == "__main__":
    if requests is None:
        raise SystemExit("חסר requests: pip install requests")
    main()
