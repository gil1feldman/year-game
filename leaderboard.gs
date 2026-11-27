/**
 * טבלת שחקנים למשחק "באיזו שנה?"
 * התקנה:
 *  1. גיליון Google חדש ← הרחבות ← Apps Script ← להדביק את הקוד הזה.
 *  2. פריסה ← פריסה חדשה ← סוג: אפליקציית אינטרנט
 *     הפעלה בתור: אני | גישה: כל אחד
 *  3. להעתיק את כתובת ה-Web App ל-SCRIPT_URL בקובץ index.html.
 *
 * הגיליון "scores" נוצר אוטומטית: timestamp | date | player | name | score | correct | avg_time
 */
const SHEET_NAME = 'scores';
const MAX_SCORE = 100;
const BUCKETS = 10;

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET_NAME);
  if (!sh) {
    sh = ss.insertSheet(SHEET_NAME);
    sh.appendRow(['timestamp', 'date', 'player', 'name', 'score', 'correct', 'avg_time']);
    sh.setFrozenRows(1);
    sh.getRange('B:C').setNumberFormat('@');   // שיישארו טקסט ולא יהפכו לתאריך
  }
  return sh;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function dateKey_(v) {
  return v instanceof Date ? Utilities.formatDate(v, 'Asia/Jerusalem', 'yyyy-MM-dd') : String(v);
}

// GET ?date=2026-11-27&player=... ← סטטיסטיקה בלבד
function doGet(e) {
  const p = e.parameter || {};
  if (!/^\d{4}-\d{2}-\d{2}$/.test(p.date || '')) return json_({ ok: false, error: 'bad date' });
  return json_(stats_(p.date, p.player));
}

// POST {date, player, name, score, correct, avgTime} ← שמירה (פעם אחת לשחקן ליום) + סטטיסטיקה
function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (err) { return json_({ ok: false, error: 'bad json' }); }
  const score = Math.round(Number(d.score));
  const correct = Math.round(Number(d.correct));
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d.date || '') || !d.player ||
      !(score >= 0 && score <= MAX_SCORE) || !(correct >= 0 && correct <= 10)) {
    return json_({ ok: false, error: 'bad data' });
  }
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const sh = sheet_();
    const rows = sh.getDataRange().getValues().slice(1);
    const exists = rows.some(r => dateKey_(r[1]) === d.date && String(r[2]) === String(d.player));
    if (!exists) {
      const name = String(d.name || '').replace(/[<>]/g, '').slice(0, 20);
      sh.appendRow([new Date(), d.date, String(d.player).slice(0, 60), name, score, correct, Number(d.avgTime) || '']);
    }
  } finally {
    lock.releaseLock();
  }
  return json_(stats_(d.date, d.player));
}

function stats_(date, player) {
  const rows = sheet_().getDataRange().getValues().slice(1).filter(r => dateKey_(r[1]) === date);
  const scores = rows.map(r => Number(r[4]));
  const n = scores.length;
  const mine = rows.find(r => String(r[2]) === String(player));
  const myScore = mine ? Number(mine[4]) : null;
  const bucketSize = MAX_SCORE / BUCKETS;
  const hist = new Array(BUCKETS).fill(0);
  scores.forEach(s => hist[Math.min(BUCKETS - 1, Math.floor(s / bucketSize))]++);
  const top = rows
    .sort((a, b) => Number(b[4]) - Number(a[4]) || Number(a[6]) - Number(b[6]))
    .slice(0, 10)
    .map(r => ({ name: String(r[3] || ''), score: Number(r[4]), me: String(r[2]) === String(player) }));
  return {
    ok: true,
    date: date,
    count: n,
    average: n ? Math.round(scores.reduce((a, b) => a + b, 0) / n) : 0,
    rank: myScore === null ? null : 1 + scores.filter(s => s > myScore).length,
    percentile: myScore === null || n < 2 ? null : Math.round(100 * scores.filter(s => s < myScore).length / (n - 1)),
    hist: hist,
    bucketSize: bucketSize,
    top: top
  };
}
