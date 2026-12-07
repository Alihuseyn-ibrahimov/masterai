/**
 * MasterAI quiz nəticələri → Google Sheet (2026-12-07).
 * Cədvəlin «Extensions → Apps Script» bölməsinə yapışdırılır, «Deploy → Web app»
 * (Execute as: Me, Access: Anyone) ilə dərc olunur. Quraşdırma: deploy/sheets/README.md.
 *
 * Server sessiya bitəndə bura POST göndərir. Skript:
 *  - sirri yoxlayır (Project Settings → Script properties: SECRET),
 *  - tələbəni «Nəticələr»in A sütunundakı adla uyğunlaşdırır (ə/e, ı/i, İ/i və söz sırası fərqi nəzərə alınmır),
 *  - dərsin tarixini 1-ci sətirdə tapıb faizi xanaya yazır,
 *  - tanımadığını və ya tarixi cədvəldə olmayan nəticəni «Tanınmadı»ya yazır, heç nə itmir.
 */

var RESULTS_SHEET = 'Nəticələr';
var UNKNOWN_SHEET = 'Tanınmadı';
var FIRST_STUDENT_ROW = 3;
var FIRST_DATE_COL = 2;

function foldName(text) {
  var s = String(text == null ? '' : text).replace(/İ/g, 'i').replace(/I/g, 'ı').toLowerCase();
  var map = { 'ə': 'e', 'ı': 'i', 'ö': 'o', 'ü': 'u', 'ş': 's', 'ç': 'c', 'ğ': 'g' };
  s = s.replace(/[əıöüşçğ]/g, function (c) { return map[c]; });
  return s.replace(/[^a-z0-9]+/g, ' ').trim();
}

function nameKey(text, keepNumber) {
  var tokens = foldName(text).split(' ').filter(Boolean);
  if (!keepNumber) tokens = tokens.filter(function (t) { return !/^\d+$/.test(t); });
  return tokens.sort().join(' ');
}

/** sheetNames: A sütunu (siyahı). Qaytarır {row: indeks|null, reason}. */
function matchName(typed, sheetNames) {
  var exact = [];
  var loose = [];
  var fullKey = nameKey(typed, true);
  var looseKey = nameKey(typed, false);
  for (var i = 0; i < sheetNames.length; i++) {
    if (!sheetNames[i]) continue;
    if (nameKey(sheetNames[i], true) === fullKey) exact.push(i);
    if (nameKey(sheetNames[i], false) === looseKey) loose.push(i);
  }
  if (exact.length === 1) return { index: exact[0] };
  if (loose.length === 1) return { index: loose[0] };
  if (loose.length > 1) return { index: null, reason: 'eyni adlı bir neçə tələbə' };
  return { index: null, reason: 'siyahıda yoxdur' };
}

function dateText(value, tz) {
  if (value instanceof Date) return Utilities.formatDate(value, tz, 'yyyy-MM-dd');
  return String(value == null ? '' : value).trim();
}

function findDateColumn(headerRow, date, tz) {
  for (var c = FIRST_DATE_COL - 1; c < headerRow.length; c++) {
    if (dateText(headerRow[c], tz) === date) return c;
  }
  return -1;
}

/** Saf hissə: yazılacaq xanalar və tanınmayanlar. */
function plan(payload, sheetNames, headerRow, tz) {
  var col = findDateColumn(headerRow, payload.date, tz);
  var writes = [];
  var unknown = [];
  (payload.students || []).forEach(function (s) {
    var m = matchName(s.name, sheetNames);
    if (col < 0) unknown.push({ name: s.name, percent: s.percent, reason: 'tarix cədvəldə yoxdur' });
    else if (m.index === null) unknown.push({ name: s.name, percent: s.percent, reason: m.reason });
    else writes.push({ row: m.index, col: col, percent: s.percent });
  });
  return { writes: writes, unknown: unknown, column: col };
}

function reply(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  try {
    var payload = JSON.parse(e.postData.contents);
    var secret = PropertiesService.getScriptProperties().getProperty('SECRET');
    if (!secret || payload.secret !== secret) return reply({ ok: false, error: 'forbidden' });

    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var tz = ss.getSpreadsheetTimeZone();
    var sheet = ss.getSheetByName(RESULTS_SHEET);
    var last = sheet.getLastRow();
    var names = sheet.getRange(FIRST_STUDENT_ROW, 1, Math.max(last - FIRST_STUDENT_ROW + 1, 1), 1)
      .getValues().map(function (r) { return r[0]; });
    // Cədvəlin aşağısındakı yekun sətirləri ad deyil: «orta»/«iştirak» ilə başlayanlar atılır.
    for (var i = 0; i < names.length; i++) {
      if (/^(dərs üzrə|iştirak)/i.test(String(names[i]))) names[i] = '';
    }
    var header = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
    var result = plan(payload, names, header, tz);

    result.writes.forEach(function (w) {
      sheet.getRange(FIRST_STUDENT_ROW + w.row, w.col + 1).setValue(w.percent);
    });
    if (result.unknown.length) {
      var u = ss.getSheetByName(UNKNOWN_SHEET);
      result.unknown.forEach(function (x) {
        u.appendRow([new Date(), payload.date, x.name, x.percent, payload.session_id, x.reason]);
      });
    }
    return reply({ ok: true, written: result.writes.length, unknown: result.unknown.length });
  } catch (err) {
    return reply({ ok: false, error: String(err) });
  }
}

if (typeof module !== 'undefined') module.exports = { foldName: foldName, nameKey: nameKey, matchName: matchName, plan: plan };
