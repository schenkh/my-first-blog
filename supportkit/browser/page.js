{
  const CONFIG = JSON.parse(document.getElementById('config').textContent), X = makeXray(CONFIG), $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), num = n => Math.round(n).toLocaleString('en-US'), pct = n => Math.round(n * 100) + '%';
  const range = (a, b) => num(a) === num(b) ? num(a) : `${num(a)}–${num(b)}`;
  const LABEL = { automate: 'Automate', assist: 'AI helps a person', human: 'Keep with a person' }, NAMES = { en: 'English', pl: 'Polish', ru: 'Russian' };
  let files = [], data = null, run = 0;

  const table = (head, rows) => `<div class="scroll"><table><thead><tr>${head.map(([h, n, c]) => `<th class="${c || (n ? 'n' : '')}">${h}</th>`).join('')}</tr></thead><tbody>${
    rows.map(r => `<tr>${r.map((c, i) => `<td class="${head[i][2] || (head[i][1] ? 'n' : '')}">${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

  function report(r, sample) {
    const a = r.assumptions, best = r.rows.filter(x => x.hours_high).sort((x, y) => y.hours_high - x.hours_high).slice(0, 3), top = r.rows[0].tickets;
    const other = r.rows.find(x => x.type === 'other'), bad = t => `<p class="bad">${t}</p>`, out = [];
    out.push(`<h2 id="result" tabindex="-1">${sample ? 'Sample: a fictional store' : 'What your tickets are made of'}</h2><p class="soft">${num(r.tickets)} tickets, ${r.from} to ${r.to}</p>`);
    out.push(`<div class="figs"><div><b>${num(r.per_month)}</b><span>tickets a month</span></div><div><b>${pct(r.automate_share)}</b><span>are types an AI agent could answer</span></div><div><b>${range(r.hours_low, r.hours_high)}</b><span>hours saved a month, estimated</span></div></div>`);
    if (r.days < 28) out.push(bad(`These tickets cover only ${r.days} day${r.days === 1 ? '' : 's'}, so the monthly figures are rough.`));
    if (r.with_message < 0.5) out.push(bad('Most of these tickets have only a subject line, no message, so the sorting is less certain.'));
    if (other && other.share > 0.35) out.push(bad(`${pct(other.share)} of tickets matched no known type, so the hours are probably too low. The sorting knows English, Polish and Russian only.`));
    if (r.hourly_cost) {
      const lo = r.hours_low * r.hourly_cost, hi = r.hours_high * r.hourly_cost, fee = CONFIG.retainer;
      out.push(`<p>At $${esc(r.hourly_cost)} an hour, that is <strong>$${num(lo)}–$${num(hi)}</strong> of support time a month. Monthly care costs $${num(fee)}, and your AI agent has its own fees. ${lo > 2 * fee ? 'On these estimates it would pay for itself.' : hi < fee ? 'It would cost more than it saves. I would not recommend it.' : 'It could go either way. The review would settle it.'}</p>`);
    }
    if (best.length) out.push(`<h3>Start with ${best.length > 1 ? `these ${best.length}` : 'this one'}</h3>` + table([['Request type'], ['Hours saved a month', 1], ['Why it fits']], best.map(x => [`<strong>${esc(x.name)}</strong>`, range(x.hours_low, x.hours_high), esc(x.why)])));
    out.push('<h3>All request types</h3>' + table([['Request type'], ['', 0, 'bar'], ['Tickets', 1], ['Share', 1], ['Min each', 1], ['Hours saved / month', 1], ['Recommendation']],
      r.rows.map(x => [esc(x.name), `<span class="track"><span class="fill" style="width:${(100 * x.tickets / top).toFixed(1)}%"></span></span>`, num(x.tickets), (x.share * 100).toFixed(1) + '%', x.minutes.toFixed(1) + (x.minutes_measured ? '' : '*'), x.hours_high ? range(x.hours_low, x.hours_high) : '–', LABEL[x.fit]])));
    if (r.rows.some(x => !x.minutes_measured)) out.push(`<p class="soft">* Assumed ${a.handle_minutes} minutes, because the export has too few handling times for this type.</p>`);
    out.push('<h3>Check the sorting yourself</h3><p>Do these subjects belong under these types? If many look wrong, the hours above are wrong too. Email addresses and long numbers are hidden, but names are not.</p>' + table([['Request type'], ['Examples']], r.rows.map(x => [esc(x.name), x.examples.map(esc).join('<br>')])));
    const share = k => a.usable_share[k].map(pct).join('–');
    out.push('<h3>How the hours are estimated</h3><p>Tickets a month × share answered well × (handling time − checking time). It assumes a person still checks each reply, so it is a cautious estimate.</p>' + table([['Assumption'], ['Automate', 1], ['AI helps a person', 1]],
      [['Share of replies usable with little or no editing', share('automate'), share('assist')], ['Minutes to check a reply', a.review_minutes.automate, a.review_minutes.assist]]) + '<p>The usable share is an assumption, not a result. Only a pilot on your own tickets measures it.</p>');
    out.push(`<p class="soft">Languages: ${Object.entries(r.languages).sort((x, y) => y[1] - x[1]).map(([k, v]) => `${NAMES[k]} ${pct(v / r.tickets)}`).join(', ')}.</p>`);
    const left = Object.entries(r.skipped).filter(([k]) => k !== X.NO_UNIT);
    if (left.length) out.push(`<p class="soft">Left out: ${left.map(([k, v]) => `${num(v)} ${esc(k)}`).join(', ')}.</p>`);
    return out.join('');
  }

  function say(text, isError) { $('status').textContent = text; $('status').className = isError ? 'bad' : ''; }
  function show(result, sample) {
    $('report').innerHTML = report(result, sample); $('out').hidden = false; $('adjust').hidden = sample; $('save').hidden = sample; $('next').hidden = sample;
  }
  const value = id => $(id).value;
  function update() {
    if (!data) return;
    const guess = X.dateOrder(data.tickets);
    $('order-row').hidden = guess !== 'unclear';
    try {
      const result = X.analyse(data, { since: value('since'), until: value('until'), unit: value('unit'), order: guess === 'unclear' ? value('order') : guess, handleMinutes: +value('handle') || 0, hourlyCost: +value('cost') || 0 });
      $('unit-row').hidden = !result.skipped[X.NO_UNIT] && !value('unit');
      const hints = [];
      if (guess === 'unclear') hints.push('Dates such as 03/04/2026 can be read two ways. Choose the right one below.');
      if (result.skipped[X.NO_UNIT]) hints.push('Your export has handling times but does not say whether they are seconds or minutes. Choose below to use them.');
      if (data.json && !value('since')) hints.push('Zendesk also exports old tickets that were updated recently. Set the first day of your period below.');
      $('hint').textContent = hints.join(' '); $('hint').hidden = !hints.length;
      show(result, false); say('Done. Nothing left your computer.');
      return true;
    } catch (e) {
      $('out').hidden = true;
      $('adjust').hidden = false; $('hint').hidden = true;
      say(e.message === 'dates' ? `The dates could not be read. They look like "${data.tickets[0].created}". Export them as 2026-12-30 and try again.` : e.message === 'empty' ? 'No tickets are left to count. Check the dates below, or the file.' : `Something went wrong: ${e.message}`, true);
    }
  }
  async function analyseFiles(overrides) {
    const mine = ++run; let drawn = 0;
    data = null; $('out').hidden = true; $('adjust').hidden = true; $('columns').hidden = true; say('Reading…');
    try {
      const read = await X.read(files, overrides, async n => {
        if (mine !== run) throw new Error('stopped');
        if (performance.now() - drawn > 80) { say(`Sorted ${num(n)} tickets…`); await new Promise(ok => setTimeout(ok)); drawn = performance.now(); }
      });
      if (mine !== run) return;
      data = read;
      if (!data.tickets.length) { say('No tickets found in this file.', true); return; }
      if (update()) $('result').focus();
    } catch (e) {
      if (e.message === 'stopped') return;
      if (!e.header) { say(e instanceof SyntaxError ? 'This looks like JSON, but it could not be read.' : `Something went wrong: ${e.message}`, true); return; }
      say('I could not tell which columns to use. Please choose them.', true);
      for (const f of ['created', 'subject', 'body']) $('col-' + f).innerHTML = '<option value="">Not in this file</option>' + e.header.map(h => `<option>${esc(h)}</option>`).join('');
      $('columns').hidden = false;
    }
  }
  async function pick(list) {
    const chosen = [...list]; if (!chosen.length) return;
    const mine = ++run; $('out').hidden = true; $('adjust').hidden = true; $('columns').hidden = true; data = null; say('Reading…');
    for (const id of ['since', 'until', 'unit', 'handle', 'cost']) $(id).value = '';
    const loaded = [];
    for (const f of chosen) {
      const bytes = new Uint8Array(await f.arrayBuffer()); let text;
      if (mine !== run) return;
      if (bytes[0] === 0x50 && bytes[1] === 0x4b) { say(`${f.name} is a zip or Excel file. Unzip it, or save the sheet as CSV UTF-8, then choose that file.`, true); return; }
      try { text = new TextDecoder(bytes[0] === 0xff && bytes[1] === 0xfe ? 'utf-16le' : 'utf-8', { fatal: true }).decode(bytes); }
      catch { say(`${f.name} could not be read as text. Save it as CSV UTF-8 and try again.`, true); return; }
      if (!text.trim()) { say(`${f.name} is empty.`, true); return; }
      loaded.push({ name: f.name, text });
    }
    files = loaded; await analyseFiles();
  }

  $('file').onchange = e => { pick(e.target.files); };
  const drop = $('drop');
  addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('over'); });
  addEventListener('dragleave', e => { if (!e.relatedTarget) drop.classList.remove('over'); });
  addEventListener('drop', e => { e.preventDefault(); drop.classList.remove('over'); pick(e.dataTransfer.files); });
  $('sample').onclick = () => { run++; data = null; $('columns').hidden = true; say(''); show(JSON.parse($('sample-data').textContent), true); $('result').focus(); };
  $('use-columns').onclick = () => analyseFiles(Object.fromEntries(['created', 'subject', 'body'].filter(f => value('col-' + f)).map(f => [f, value('col-' + f)])));
  for (const id of ['since', 'until', 'unit', 'order', 'handle', 'cost']) $(id).onchange = update;
  $('save').onclick = () => {
    const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ticket X-ray</title><style>${$('report-css').textContent}</style></head><body><main class="report">${$('report').innerHTML}</main></body></html>`;
    const a = document.createElement('a'), url = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
    a.href = url; a.download = 'ticket-xray.html'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  $('drop').hidden = false;
}
