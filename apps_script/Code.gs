/**
 * Phoenix Opportunities Bot -> Google Sheet.
 *
 * Paste this whole file into the sheet's Extensions > Apps Script editor,
 * run setup() once, then deploy it as a web app (see README, "Google Sheet").
 * The bot POSTs new jobs here; nobody else edits the rows.
 */

var JOBS_TAB = 'All Jobs';
// A..K are shown; L (consulting firm, for the tracker) and M (dedup key) are hidden.
var HEADERS = ['Date Added', 'Date Posted', 'Company', 'Role', 'Channel', 'Location',
               'Term', 'Apply Link', 'Source', 'Tags', 'Slack Post', 'Firm', 'Key'];
var FIRM_COL = 12;
var KEY_COL = 13;

// One tab per Slack channel: [tab name, value in the Channel column]
var CHANNEL_TABS = [
  ['Consulting', 'Consulting'],
  ['Business & Finance', 'Business / Finance / Banking'],
  ['CS & Tech', 'CS / Engineering / Tech'],
  ['Healthcare', 'Healthcare / Medicine'],
  ['Programs', 'Programs'],
];

// Firms in the Consulting tracker (same list as CONSULTING_FIRMS in config.py).
var FIRMS = ['McKinsey', 'BCG', 'Bain', 'Deloitte', 'PwC', 'EY', 'KPMG', 'Accenture',
             'Oliver Wyman', 'L.E.K.', 'Kearney', 'Booz Allen', 'Strategy&',
             'Alvarez & Marsal', 'ZS', 'Guidehouse', 'Huron', 'Putnam',
             'Trinity Life Sciences', 'Clarion'];

/** Run once from the editor: creates the tabs and the bot's secret token. */
function setup() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();

  var jobs = ss.getSheetByName(JOBS_TAB) || ss.insertSheet(JOBS_TAB, 0);
  jobs.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS])
      .setFontWeight('bold').setBackground('#f1f3f4');
  jobs.setFrozenRows(1);
  jobs.hideColumns(FIRM_COL, 2);
  // Links are plain URLs (QUERY tabs drop HYPERLINK links); clip them so they
  // stay one line. Sheets still makes them clickable.
  jobs.getRange('H:H').setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);
  jobs.getRange('K:K').setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);
  jobs.getRange('A:B').setNumberFormat('mm/dd/yy');
  var widths = [90, 90, 180, 340, 190, 220, 110, 160, 170, 200, 160];
  widths.forEach(function (w, i) { jobs.setColumnWidth(i + 1, w); });
  if (!jobs.getFilter()) jobs.getRange(1, 1, jobs.getMaxRows(), FIRM_COL - 1).createFilter();

  CHANNEL_TABS.forEach(function (t) {
    queryTab_(ss, t[0], "select A,B,C,D,F,G,H,I,J,K where E = '" + t[1] + "'");
  });
  queryTab_(ss, 'Underclassmen', "select A,B,C,D,E,F,G,H,I,K where J contains 'Underclassmen'");
  trackerTab_(ss);

  var blank = ss.getSheetByName('Sheet1');
  if (blank && blank.getLastRow() === 0 && ss.getSheets().length > 1) ss.deleteSheet(blank);

  var props = PropertiesService.getScriptProperties();
  if (!props.getProperty('TOKEN')) {
    props.setProperty('TOKEN', Utilities.getUuid().replace(/-/g, ''));
  }
  Logger.log('Setup done. Bot token (put it in the GitHub secret SHEETS_WEBHOOK_TOKEN): '
             + props.getProperty('TOKEN'));
}

function queryTab_(ss, name, select) {
  var sh = ss.getSheetByName(name) || ss.insertSheet(name);
  sh.clear();
  sh.getRange('A1').setFormula(
      '=QUERY(\'' + JOBS_TAB + '\'!A:K, "' + select + '", 1)');
  sh.setFrozenRows(1);
  sh.getRange('1:1').setFontWeight('bold');
  sh.getRange('A:B').setNumberFormat('mm/dd/yy');
  sh.getRange('A:Z').setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);
}

function trackerTab_(ss) {
  var sh = ss.getSheetByName('Consulting Tracker') || ss.insertSheet('Consulting Tracker');
  sh.clear();
  sh.getRange(1, 1, 1, 4).setValues([['Firm', 'Last posting', 'Postings (last 30 days)', 'Postings (all time)']])
      .setFontWeight('bold');
  sh.setFrozenRows(1);
  // Exact match on the hidden Firm column, which the bot fills with the
  // firm's name from CONSULTING_FIRMS (so "EY" never matches "Keysight").
  var j = "'" + JOBS_TAB + "'!";
  FIRMS.forEach(function (firm, i) {
    var r = i + 2;
    sh.getRange(r, 1).setValue(firm);
    sh.getRange(r, 2).setFormula('=IFERROR(1/(1/MAXIFS(' + j + 'A:A,' + j + 'L:L,A' + r + ')),"")');
    sh.getRange(r, 3).setFormula('=COUNTIFS(' + j + 'L:L,A' + r + ',' + j + 'A:A,">="&TODAY()-30)');
    sh.getRange(r, 4).setFormula('=COUNTIF(' + j + 'L:L,A' + r + ')');
  });
  sh.getRange('B:B').setNumberFormat('mm/dd/yy');
  sh.setColumnWidth(1, 180);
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
      sh.getRange(2, 1, fresh.length, HEADERS.length).setValues(fresh.map(toRow_));
      sh.getRange(2, 1, fresh.length, 2).setNumberFormat('mm/dd/yy');
    }
    return json_({ok: true, added: fresh.length});
  } finally {
    lock.releaseLock();
  }
}

function toRow_(r) {
  return [date_(r.date_added), date_(r.date_posted), r.company, r.role, r.channel,
          r.location, r.term, r.apply_url || '', r.source, r.tags,
          r.slack_url || '', r.consulting_firm || '', r.key];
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
