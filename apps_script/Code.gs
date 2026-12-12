/**
 * Phoenix Opportunities Bot -> Google Sheet.
 *
 * Paste this whole file into the sheet's Extensions > Apps Script editor.
 * New sheet: run setup() once, then deploy as a web app (README, "Google Sheet").
 * Sheet made with the earlier version: deploy a new version, then run
 * migrateLayout() once (README explains).
 * The bot POSTs new jobs here; nobody else edits the rows.
 */

var JOBS_TAB = 'All Jobs';
// A..H are shown. I (dedup key) and J (underclassmen flag) are hidden.
var HEADERS = ['Company', 'Role', 'Application Link', 'Location', 'Channel',
               'Date Posted', 'Date Added', 'Term', 'Key', 'Underclassmen'];
var KEY_COL = 9;
var UNDER_COL = 10;
var DATE_COLS = 'F:G';

// One tab per Slack channel: [tab name, value in the Channel column]
var CHANNEL_TABS = [
  ['Consulting', 'Consulting'],
  ['Business & Finance', 'Business / Finance / Banking'],
  ['CS & Tech', 'CS / Engineering / Tech'],
  ['Healthcare', 'Healthcare / Medicine'],
  ['Programs', 'Programs'],
];
var OLD_TABS = ['Consulting Tracker'];  // tabs from earlier versions to remove

/** Run once on a new sheet: creates the tabs and the bot's secret token. */
function setup() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var jobs = ss.getSheetByName(JOBS_TAB) || ss.insertSheet(JOBS_TAB, 0);
  formatJobs_(jobs);
  buildTabs_(ss);

  var blank = ss.getSheetByName('Sheet1');
  if (blank && blank.getLastRow() === 0 && ss.getSheets().length > 1) ss.deleteSheet(blank);

  var props = PropertiesService.getScriptProperties();
  if (!props.getProperty('TOKEN')) {
    props.setProperty('TOKEN', Utilities.getUuid().replace(/-/g, ''));
  }
  Logger.log('Setup done. Bot token (put it in the GitHub secret SHEETS_WEBHOOK_TOKEN): '
             + props.getProperty('TOKEN'));
}

/**
 * Run once on a sheet made with the earlier version: moves every row into
 * the new column order, drops the removed columns and the Consulting
 * Tracker tab, and rebuilds the channel tabs. Safe to run again.
 */
function migrateLayout() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(JOBS_TAB);
  var lastRow = sh.getLastRow(), lastCol = Math.max(sh.getLastColumn(), 13);
  var rows = lastRow > 1 ? sh.getRange(2, 1, lastRow - 1, lastCol).getValues() : [];
  var out = rows.filter(function (r) { return r.join('') !== ''; }).map(normalizeRow_);

  if (sh.getFilter()) sh.getFilter().remove();
  sh.showColumns(1, sh.getMaxColumns());
  sh.clear();
  if (sh.getMaxColumns() > HEADERS.length) {
    sh.deleteColumns(HEADERS.length + 1, sh.getMaxColumns() - HEADERS.length);
  }
  if (out.length) sh.getRange(2, 1, out.length, HEADERS.length).setValues(out);
  formatJobs_(sh);

  OLD_TABS.forEach(function (name) {
    var t = ss.getSheetByName(name);
    if (t) ss.deleteSheet(t);
  });
  buildTabs_(ss);
  Logger.log('Migrated ' + out.length + ' rows to the new layout.');
}

/** A row in either the old layout (key in column M) or the new one. */
function normalizeRow_(r) {
  var oldKey = String(r[12] || '');
  if (oldKey.indexOf('|') !== -1) {
    // Old: Date Added, Date Posted, Company, Role, Channel, Location, Term,
    //      Apply Link, Source, Tags, Slack Post, Firm, Key
    var under = String(r[9]).indexOf('Underclassmen') !== -1 ? 'Yes' : '';
    return [r[2], r[3], r[7], r[5], r[4], r[1], r[0], r[6], r[12], under];
  }
  return r.slice(0, HEADERS.length);
}

function formatJobs_(sh) {
  sh.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS])
      .setFontWeight('bold').setBackground('#f1f3f4');
  sh.setFrozenRows(1);
  sh.hideColumns(KEY_COL, 2);
  sh.getRange(DATE_COLS).setNumberFormat('mm/dd/yy');
  // Links are plain URLs (the QUERY tabs drop HYPERLINK links); clip them so
  // they stay one line. Sheets still makes them clickable.
  sh.getRange('C:C').setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);
  var widths = [180, 340, 200, 220, 190, 95, 95, 110];
  widths.forEach(function (w, i) { sh.setColumnWidth(i + 1, w); });
  if (!sh.getFilter()) sh.getRange(1, 1, sh.getMaxRows(), KEY_COL - 1).createFilter();
}

function buildTabs_(ss) {
  CHANNEL_TABS.forEach(function (t) {
    queryTab_(ss, t[0], "select A,B,C,D,F,G,H where E = '" + t[1] + "'");
  });
  queryTab_(ss, 'Underclassmen', "select A,B,C,D,E,F,G,H where J = 'Yes'");
}

function queryTab_(ss, name, select) {
  var sh = ss.getSheetByName(name) || ss.insertSheet(name);
  sh.clear();
  sh.getRange('A1').setFormula(
      '=QUERY(\'' + JOBS_TAB + '\'!A:J, "' + select + '", 1)');
  sh.setFrozenRows(1);
  sh.getRange('1:1').setFontWeight('bold');
  sh.getRange('A:Z').setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);
  // Date Posted / Date Added land in E:F on channel tabs, F:G on Underclassmen.
  sh.getRange(name === 'Underclassmen' ? 'F:G' : 'E:F').setNumberFormat('mm/dd/yy');
}

/** The bot POSTs {token, rows: [...]} here. */
function doPost(e) {
  var body = JSON.parse(e.postData.contents);
  var token = PropertiesService.getScriptProperties().getProperty('TOKEN');
  if (!token || body.token !== token) return json_({ok: false, error: 'bad token'});

  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(JOBS_TAB);
    var last = sh.getLastRow();
    var have = {};
    if (last > 1) {
      sh.getRange(2, KEY_COL, last - 1, 1).getValues().forEach(function (r) { have[r[0]] = true; });
    }
    var fresh = (body.rows || []).filter(function (r) { return r.key && !have[r.key]; });
    if (fresh.length) {
      // Newest first at the top. Inserting whole rows keeps comments on their job.
      fresh.reverse();
      sh.insertRowsBefore(2, fresh.length);
      var range = sh.getRange(2, 1, fresh.length, HEADERS.length);
      range.setValues(fresh.map(toRow_));
      // New rows sit under the header; keep them from copying its style.
      range.setFontWeight('normal').setBackground(null);
      sh.getRange(2, 6, fresh.length, 2).setNumberFormat('mm/dd/yy');
    }
    return json_({ok: true, added: fresh.length});
  } finally {
    lock.releaseLock();
  }
}

function toRow_(r) {
  var under = String(r.tags || '').indexOf('Underclassmen') !== -1 ? 'Yes' : '';
  return [r.company, r.role, r.apply_url || '', r.location, r.channel,
          date_(r.date_posted), date_(r.date_added), r.term, r.key, under];
}

function date_(iso) {
  if (!iso) return '';
  var p = iso.split('-');
  return new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
      .setMimeType(ContentService.MimeType.JSON);
}
