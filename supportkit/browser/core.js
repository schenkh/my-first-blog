// The ticket X-ray in the browser. Same rules and arithmetic as supportkit/xray.py; tests compare the two.
// Request types, column names and assumptions come from Python through `config`, so they are written once.
function makeXray(config) {
  const W = '[\\p{L}\\p{N}_]', B = `(?:(?<!${W})(?=${W})|(?<=${W})(?!${W}))`; // \w and \b as Python reads them
  const re = (p, flags) => new RegExp(p.replaceAll('\\b', B).replaceAll('\\w', '\\p{L}\\p{N}_'), flags);
  const patterns = config.types.map(t => [t.key, t.patterns.map(p => new RegExp(`(?<!${W})` + p.replaceAll('\\b', B), 'iu'))]);
  const kinds = Object.fromEntries(config.types.map(t => [t.key, t]));
  const POLISH = new Set(config.polish), ENGLISH = new Set(config.english);
  const NO_UNIT = 'handling times ignored because the unit is unclear';

  function classify(subject, body) {
    let best = 'other', top = 0; const found = {};
    for (const [key, list] of patterns) {
      let score = 0;
      for (const p of list) score += 2 * p.test(subject) + p.test(body);
      if (score) found[key] = score;
      if (score > top) { best = key; top = score; }
    }
    return config.priority.find(k => found[k]) || best;
  }
  function language(text) {
    text = text.toLowerCase();
    const letters = text.match(/\p{L}/gu);
    if (!letters) return 'en';
    if ((text.match(/[а-яё]/g) || []).length / letters.length > 0.3) return 'ru';
    const words = new Set(text.match(/[\p{L}\p{N}_]+/gu)); let pl = 2 * (text.match(/[ąćęłńśźż]/g) || []).length, en = 0;
    for (const w of words) { pl += POLISH.has(w); en += ENGLISH.has(w); }
    return pl > en ? 'pl' : 'en';
  }
  const EMAIL = re('[\\w.+\\-]+@[\\w\\-]+(\\.[\\w\\-]+)+', 'gu'), PHONE = /\+?\d[\d \-()]{7,}\d/g, NUMBER = re('#?\\b[A-Z]{0,4}-?\\d{4,}\\b', 'gu');
  const redact = t => t.replace(EMAIL, '[email]').replace(PHONE, '[number]').replace(NUMBER, '[number]');

  function* csvRows(text, delimiter) {
    const n = text.length; let i = 0, row = [];
    const plain = () => { const s = i; while (i < n && text[i] !== delimiter && text[i] !== '\n' && text[i] !== '\r') i++; return text.slice(s, i); };
    while (i < n) {
      if (text[i] === '"') {
        let value = '', j = i + 1;
        for (;;) {
          const k = text.indexOf('"', j);
          if (k < 0) { value += text.slice(j); i = n; break; }
          if (text[k + 1] === '"') { value += text.slice(j, k + 1); j = k + 2; } else { value += text.slice(j, k); i = k + 1; break; }
        }
        row.push(value + plain());
      } else row.push(plain());
      if (text[i] === delimiter && i < n) { i++; if (i >= n) row.push(''); continue; }
      if (text[i] === '\r') i++;
      if (text[i] === '\n') i++;
      if (row.length > 1 || row[0] !== '') yield row;
      row = [];
    }
    if (row.length) yield row;
  }
  function* jsonRows(text) {
    let items;
    try { const all = JSON.parse(text); items = Array.isArray(all) ? all : all.tickets || [all]; }
    catch { items = text.split('\n').filter(l => l.trim()).map(l => JSON.parse(l)); }
    for (const item of items) {
      const t = item.ticket || item;
      yield [String(t.id ?? ''), t.created_at, t.subject || t.raw_subject, t.description, t.status];
    }
  }
  function mapColumns(header, overrides) {
    const lower = {}, found = {};
    header.forEach((h, i) => { lower[h.trim().toLowerCase().replaceAll('_', ' ')] = i; });
    for (const [field, names] of Object.entries(config.aliases)) { const name = names.find(x => x in lower); if (name) found[field] = lower[name]; }
    for (const [field, column] of Object.entries(overrides || {})) if (header.includes(column)) found[field] = header.indexOf(column);
    if (!('created' in found) || !('subject' in found || 'body' in found)) throw Object.assign(new Error('columns'), { header });
    return found;
  }
  function timeUnit(column) {
    const m = /\b(s|sec|seconds?|m|min|minutes?)\b/.exec(column.toLowerCase());
    return m && (m[1].startsWith('s') ? 'seconds' : 'minutes');
  }
  function parseMinutes(text, unit) {
    if (!text) return null;
    const num = s => /^\s*[+-]?(\d+\.?\d*|\.\d+)\s*$/.test(s) ? +s : NaN;
    if (text.includes(':')) {
      const [h, m, s, ...more] = text.split(':').map(num);
      return more.length || Number.isNaN(h + m + s) || s === undefined ? null : h * 60 + m + s / 60;
    }
    const v = num(text.replace(',', '.'));
    return Number.isNaN(v) || !unit ? null : unit === 'seconds' ? v / 60 : v;
  }

  // Slow part: read files and sort every ticket. `pause` lets the page redraw between batches.
  async function read(files, overrides, pause = async () => {}) {
    const tickets = [], skipped = {}, seen = new Set(), skip = k => { skipped[k] = (skipped[k] || 0) + 1; };
    for (const { name, text: raw } of files) {
      const text = raw.replace(/^\uFEFF/, ''), json = /^\s*[{[]/.test(text);
      let rows, cols, header = ['id', 'created', 'subject', 'description', 'status'];
      if (json) { rows = jsonRows(text); cols = { id: 0, created: 1, subject: 2, body: 3, status: 4 }; }
      else {
        const line = text.slice(0, 8192).split(/\r?\n/)[0], count = d => line.split(d).length;
        rows = csvRows(text, [',', ';', '\t'].reduce((a, b) => count(b) > count(a) ? b : a));
        header = rows.next().value || [];
        cols = mapColumns(header, overrides);
      }
      const unit = timeUnit(header[cols.minutes] || ''); let n = 1;
      for (const row of rows) {
        n++;
        if (n % 400 === 0) await pause(tickets.length);
        const get = f => String(row[cols[f]] ?? '').trim(), id = get('id') || `${name}-row-${n}`;
        if (seen.has(id)) { skip('repeated rows for the same ticket'); continue; }
        seen.add(id);
        if (config.skip_status.includes(get('status').toLowerCase())) { skip('spam, merged or deleted'); continue; }
        const subject = get('subject'), body = get('body');
        if (!subject && !body) { skip('no text'); continue; }
        tickets.push({ id, created: get('created'), type: classify(subject, body), language: language(subject + ' ' + body),
          example: Array.from(redact(subject || body)).slice(0, 90).join(''), message: !!body, time: get('minutes'), unit });
      }
    }
    return { tickets, skipped, json: files.some(f => /^\s*[{[]/.test(f.text)) };
  }

  // ISO dates as in Python. Also 30/12/2026 and 12/30/2026, which spreadsheets like to write.
  const ISO = /^(\d{4})-(\d\d)-(\d\d)(?:[T ]\d\d.*)?$/, SLASH = /^(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?:\D.*)?$/;
  function dateOrder(tickets) {
    let day = false, month = false, any = false;
    for (const t of tickets) { const m = SLASH.exec(t.created); if (m) { any = true; day ||= +m[1] > 12; month ||= +m[2] > 12; } }
    return !any ? null : day && !month ? 'day' : month && !day ? 'month' : 'unclear';
  }
  function parseDay(text, order) {
    let m = ISO.exec(text), y, mo, d;
    if (m) [, y, mo, d] = m; else if ((m = SLASH.exec(text))) { y = m[3]; [d, mo] = order === 'month' ? [m[2], m[1]] : [m[1], m[2]]; } else return null;
    const at = Date.UTC(y, mo - 1, d), back = new Date(at);
    return back.getUTCMonth() === mo - 1 && back.getUTCDate() === +d ? at : null;
  }
  const iso = at => new Date(at).toISOString().slice(0, 10);

  function analyse(data, { since, until, unit, order, handleMinutes, hourlyCost } = {}) {
    const a = config.assumptions, base = handleMinutes || a.handle_minutes, skipped = { ...data.skipped }, skip = k => { skipped[k] = (skipped[k] || 0) + 1; };
    order ||= dateOrder(data.tickets);
    const groups = {}, languages = {}; let total = 0, first = Infinity, last = -Infinity, withMessage = 0;
    for (const t of data.tickets) {
      const at = parseDay(t.created, order);
      if (at === null) { skip('unreadable date'); continue; }
      if ((since && iso(at) < since) || (until && iso(at) > until)) { skip('outside the chosen dates'); continue; }
      const minutes = parseMinutes(t.time, unit || t.unit);
      if (t.time && minutes === null) skip(NO_UNIT);
      total++; first = Math.min(first, at); last = Math.max(last, at); withMessage += t.message;
      languages[t.language] = (languages[t.language] || 0) + 1;
      const g = groups[t.type] ||= { n: 0, timed: [], examples: new Set() };
      g.n++; if (minutes) g.timed.push(minutes); if (g.examples.size < 3) g.examples.add(t.example);
    }
    if (!total) throw new Error(skipped['unreadable date'] ? 'dates' : 'empty');
    const days = Math.round((last - first) / 864e5) + 1, months = days / 30.44;
    const rows = Object.entries(groups).map(([type, g]) => {
      const kind = kinds[type], s = g.timed.sort((x, y) => x - y), mid = s.length >> 1, measured = s.length >= 20;
      const minutes = measured ? (s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2) : base;
      const each = Math.max(0, minutes - (a.review_minutes[kind.fit] || 0)), hours = i => g.n / months * a.usable_share[kind.fit][i] * each / 60;
      return { type, name: kind.name, fit: kind.fit, why: kind.why, tickets: g.n, share: g.n / total, per_month: g.n / months, minutes,
        minutes_measured: measured, hours_low: hours(0), hours_high: hours(1), examples: [...g.examples] };
    }).sort((x, y) => y.tickets - x.tickets || (x.type < y.type ? -1 : 1));
    const sum = k => rows.reduce((s, r) => s + r[k], 0);
    return { tickets: total, from: iso(first), to: iso(last), days, per_month: total / months, rows, hours_low: sum('hours_low'), hours_high: sum('hours_high'),
      automate_share: rows.filter(r => r.fit === 'automate').reduce((s, r) => s + r.share, 0), hourly_cost: hourlyCost || null,
      languages, skipped, with_message: withMessage / total, assumptions: { ...a, handle_minutes: base } };
  }
  return { read, analyse, dateOrder, NO_UNIT };
}
if (typeof module !== 'undefined') module.exports = makeXray;
