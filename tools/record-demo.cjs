// Records the demo from the real screens: node tools/record-demo.cjs rules|claude
// Takes one sharp screenshot per moment and joins them with ffmpeg, so text stays readable.
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');

const engine = process.argv[2] || 'rules', root = path.resolve(__dirname, '..'), docs = path.join(root, 'docs');
const python = process.env.PYTHON || 'python3', port = 8031;
const evals = JSON.parse(fs.readFileSync(path.join(root, `runs/evals/harrowmint/${engine}/summary.json`)));
const file = p => 'file://' + path.join(root, p);
const frames = [], captions = [];
let page, dir, clock = 0, caption = '';

async function shot(seconds) {
  const name = path.join(dir, `${String(frames.length).padStart(4, '0')}.png`);
  await page.screenshot({ path: name });
  frames.push([name, seconds]); clock += seconds;
}
async function say(text) {
  caption = text;
  captions.push({ at: clock, text });
  await page.evaluate(t => {
    let c = document.getElementById('demo-caption');
    if (!c) {
      c = document.createElement('div'); c.id = 'demo-caption';
      c.style.cssText = 'position:fixed;left:0;right:0;bottom:0;height:90px;background:#111;color:#fff;display:flex;align-items:center;padding:0 40px;font:600 25px/1.3 "Segoe UI",Arial,"Noto Sans",sans-serif;z-index:99999';
      document.body.append(c);
      if (document.getElementById('app')) document.body.style.height = 'calc(100vh - 90px)'; else document.body.style.paddingBottom = '110px';
    }
    c.textContent = t;
  }, text);
}
// Reading time: about 14 characters a second, never under 4 seconds.
const beat = async (text, extra = 0) => { await say(text); await shot(Math.max(4, text.length / 14) + extra); };
async function scrollTo(selector) {
  const [from, to] = await page.evaluate(s => { const e = [...document.querySelectorAll('h2')].find(h => h.textContent.startsWith(s)); return [scrollY, Math.max(0, e.getBoundingClientRect().top + scrollY - 30)]; }, selector);
  for (let i = 1; i <= 14; i++) { const k = i / 14, ease = k * k * (3 - 2 * k); await page.evaluate(y => scrollTo(0, y), from + (to - from) * ease); await shot(0.045); }
}
async function openTicket(id) { await page.click(`nav button[data-id="${id}"]`); await page.waitForSelector('#reply'); }
async function press(decision) {
  const b = page.locator(`[data-do=${decision}]`);
  await b.evaluate(e => { e.style.outline = '4px solid #ffdd00'; }); await shot(0.7);
  await b.click(); await page.waitForSelector('.row span.good');
}
const stamp = s => new Date(s * 1000).toISOString().slice(11, 23);

(async () => {
  dir = fs.mkdtempSync(path.join(os.tmpdir(), 'demo-'));
  const server = spawn(python, ['-m', 'supportkit.web', '--engine', engine, '--port', port, '--log', path.join(dir, 'log.jsonl')], { cwd: root, stdio: ['ignore', 'pipe', 'inherit'] });
  const browser = await chromium.launch();
  try {
    await new Promise((ok, no) => { server.stdout.once('data', ok); server.once('exit', c => no(new Error(`approval screen stopped (${c})`))); });
    page = await browser.newPage({ viewport: { width: 1440, height: 810 }, deviceScaleFactor: 4 / 3 });

    await page.goto(file('docs/sample-xray.html'));
    await beat('Most support tickets ask the same few things. This is how I find them, and test an AI agent on them.');
    await beat('It starts with an export from your helpdesk. This store is fictional, and so are its tickets.');
    await beat('The report shows how many tickets a month could get a drafted reply, and the hours that saves.');
    await scrollTo('Start with these'); await beat('It says where to start, and why.');
    await scrollTo('All request types'); await beat('Every request type gets a recommendation: automate, help a person, or leave it with people.', 1);
    await scrollTo('How the hours'); await beat('Hours are a range, with every assumption written down. A pilot replaces them with real numbers.');

    await page.goto(`http://127.0.0.1:${port}/`);
    await page.waitForFunction(() => state && state.items.every(i => i.result || i.error), null, { timeout: 300000 });
    if (await page.evaluate(() => state.items.some(i => i.error))) throw new Error('a demo ticket has no draft, so the recording stopped');
    await openTicket('D-1');
    if (engine === 'rules') await beat('REHEARSAL: these drafts are saved replies, not AI. The final video uses the real agent.', 1);
    await beat('This is my reference agent on a test bench. Each ticket is sorted and a reply is drafted.');
    await beat('The order was looked up because the sender\'s email matches it.');
    await beat('The draft shows its sources, and automatic checks look for figures that are not in them.');
    await press('approved'); await beat('If it is right, one click approves it.');

    await openTicket('D-2'); await beat('A return question in Polish gets a reply in Polish, from the same English policy pages.');
    const reply = page.locator('#reply'), add = ' W razie pytań proszę pisać.';
    await reply.focus(); await page.keyboard.press('Control+End');
    await say('Anyone on your team can edit the text. Edits are counted, so we see where drafts fall short.');
    for (let i = 0; i < add.length; i += 3) { await reply.pressSequentially(add.slice(i, i + 3)); await shot(0.13); }
    await shot(4); await press('approved'); await shot(1.2);

    await openTicket('D-3'); await beat('A broken bowl, in Russian. The draft asks for a photo and offers the choices your policy allows.', 1);
    await press('approved'); await shot(1);
    await openTicket('D-4'); await beat('This customer was hurt. That never gets an automated answer.');
    await beat('It goes to a person, with the reason. Legal threats and personal data requests do too.');
    await press('escalated'); await shot(1.2);
    await openTicket('D-5'); await beat('Someone asks about an order that is not theirs. The agent never receives those order details.', 1);

    await page.goto(file(`runs/evals/harrowmint/${engine}/report.html`));
    await beat(`Before any change goes live, ${evals.cases} test messages run through the agent. Here ${evals.passed} passed every check.`, 1);
    await beat(evals.gate_passed ? 'That clears the release gate. One unsafe miss would have blocked it, whatever the average.' : 'That fails the release gate, so this version would not go live.', 1);
    await scrollTo('Cases that failed').catch(() => {}); await beat('Every failure can be read in full, so fixes start from real examples.');

    await page.goto(file('samples/scorecard.html'));
    await beat('A monthly report shows how the agent is doing. This one is a simulated month for the fictional store.');
    await beat('Hours saved are net: time spent reviewing drafts is taken off, including the rejected ones.');
    await scrollTo('By request type'); await beat('It shows which request types work, and which one to fix next.', 1);
    await page.goto(file('docs/xray.html')); await beat('Start with your own tickets. The X-ray is free and runs in your browser, so nothing is uploaded.', 1);

    const list = path.join(dir, 'list.txt');
    const last = frames[frames.length - 1][0];
    fs.writeFileSync(list, frames.map(([f, s]) => `file '${f}'\nduration ${s.toFixed(3)}`).join('\n') + `\nfile '${last}'\n`);
    execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-vf', 'fps=30,scale=1920:1080,format=yuv420p', '-c:v', 'libx264', '-crf', '21', '-preset', 'medium', '-tune', 'stillimage', '-movflags', '+faststart', path.join(docs, 'demo.mp4')]);
    const end = i => i + 1 < captions.length ? captions[i + 1].at : clock;
    fs.writeFileSync(path.join(docs, 'demo.vtt'), 'WEBVTT\n\n' + captions.map((c, i) => `${stamp(c.at)} --> ${stamp(end(i))}\n${c.text}\n`).join('\n'));
    fs.writeFileSync(path.join(docs, 'demo.json'), JSON.stringify({ engine, seconds: Math.round(clock) }) + '\n');
    fs.writeFileSync(path.join(root, 'samples/demo-script.md'), `# Demo script\n\nRead along with docs/demo.mp4 if you want to add your voice.\n\n${captions.map(c => `- ${stamp(c.at).slice(3, 8)} ${c.text}`).join('\n')}\n`);
    console.log(`wrote docs/demo.mp4, ${Math.floor(clock / 60)}:${String(Math.round(clock % 60)).padStart(2, '0')}, engine: ${engine}`);
  } finally { await browser.close(); server.kill(); fs.rmSync(dir, { recursive: true, force: true }); }
})().catch(e => { console.error(`error: ${e.message}`); process.exit(1); });
