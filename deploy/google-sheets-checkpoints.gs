const REQUIRED_COLUMNS = ['source', 'external_id', 'event_id', 'occurred_at', 'stage', 'location'];
const OPTIONAL_COLUMNS = ['estimated_delivery', 'inventory_units', 'capacity_units', 'incident_reference'];
const MAX_ROWS_PER_RUN = 25;

function onCheckpointEdit(event) {
  const sheet = event.range.getSheet();
  const config = checkpointConfig();
  if (sheet.getName() !== config.sheet) return;
  const first = Math.max(2, event.range.getRow());
  const last = event.range.getLastRow();
  if (first <= last) syncCheckpointRows(sheet, first, last, config);
}

function reconcileSelectedCheckpointRows() {
  const range = SpreadsheetApp.getActiveRange();
  const config = checkpointConfig();
  const sheet = range.getSheet();
  if (sheet.getName() !== config.sheet) throw new Error('Select rows on the configured checkpoint tab.');
  syncCheckpointRows(sheet, Math.max(2, range.getRow()), range.getLastRow(), config);
}

function checkpointConfig() {
  const properties = PropertiesService.getScriptProperties();
  const origin = properties.getProperty('AUTORAX_API_ORIGIN') || '';
  const token = properties.getProperty('AUTORAX_CHECKPOINT_TOKEN') || '';
  const sheet = properties.getProperty('AUTORAX_CHECKPOINT_TAB') || 'Checkpoints';
  if (!/^https:\/\/[a-z0-9.-]+(?::443)?$/i.test(origin) || token.length < 32) {
    throw new Error('Set an HTTPS API origin and a scoped checkpoint token in Script Properties.');
  }
  return { origin, token, sheet };
}

function syncCheckpointRows(sheet, first, last, config) {
  if (last < first) return;
  if (last - first + 1 > MAX_ROWS_PER_RUN) {
    throw new Error('Select up to 25 checkpoint rows per reconciliation run.');
  }
  const columns = sheet.getLastColumn();
  const headers = sheet.getRange(1, 1, 1, columns).getDisplayValues()[0]
    .map(value => value.trim().toLowerCase().replace(/\s+/g, '_'));
  const indexes = {};
  for (const key of REQUIRED_COLUMNS.concat(OPTIONAL_COLUMNS)) {
    const index = headers.indexOf(key);
    if (index !== headers.lastIndexOf(key)) throw new Error('Duplicate checkpoint column ' + key);
    if (index < 0 && REQUIRED_COLUMNS.includes(key)) throw new Error('Missing checkpoint column ' + key);
    indexes[key] = index;
  }
  const rows = sheet.getRange(first, 1, last - first + 1, columns).getValues();
  const failures = [];
  rows.forEach((row, offset) => {
    if (REQUIRED_COLUMNS.every(key => row[indexes[key]] === '')) return;
    try {
      const payload = {};
      for (const key of REQUIRED_COLUMNS.concat(OPTIONAL_COLUMNS)) {
        const value = row[indexes[key]];
        if (value === undefined || value === '') {
          if (REQUIRED_COLUMNS.includes(key)) throw new Error('incomplete checkpoint');
          continue;
        }
        if (key === 'occurred_at' || key === 'estimated_delivery') {
          const iso = value instanceof Date ? value.toISOString() : String(value).trim();
          if (!/T.*(?:Z|[+-]\d{2}:\d{2})$/i.test(iso) || !Number.isFinite(Date.parse(iso))) {
            throw new Error('timestamp needs a timezone');
          }
          payload[key] = iso;
        } else if (key === 'inventory_units' || key === 'capacity_units') {
          if (typeof value !== 'number' && !/^\d+$/.test(String(value).trim())) {
            throw new Error('invalid unit count');
          }
          const count = Number(value);
          if (!Number.isSafeInteger(count) || count < 0) throw new Error('invalid unit count');
          payload[key] = count;
        } else {
          payload[key] = String(value).trim();
        }
      }
      const response = UrlFetchApp.fetch(config.origin + '/v1/dispatch/source-movements', {
        method: 'post',
        contentType: 'application/json',
        headers: { 'X-AutoraX-Checkpoint-Token': config.token },
        payload: JSON.stringify(payload),
        muteHttpExceptions: true,
        followRedirects: false,
      });
      const status = response.getResponseCode();
      if (status < 200 || status >= 300) throw new Error('backend HTTP ' + status);
    } catch (error) {
      failures.push('row ' + (first + offset) + ' ' + error.message);
    }
  });
  if (failures.length) throw new Error(failures.join(', '));
}
