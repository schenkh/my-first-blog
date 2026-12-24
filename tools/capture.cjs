// Makes the PDF of the sample report and the approval screenshot: node tools/capture.cjs rules|claude
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path'), os = require('os');
const engine = process.argv[2] || 'rules', root = path.resolve(__dirname, '..'), port = 8032;
(async () => {
  const server = spawn(process.env.PYTHON || 'python3', ['-m', 'supportkit.web', '--engine', engine, '--port', port, '--log', path.join(os.tmpdir(), `capture-${process.pid}.jsonl`)], { cwd: root, stdio: ['ignore', 'pipe', 'inherit'] });
  const browser = await chromium.launch();
  try {
    await new Promise((ok, no) => { server.stdout.once('data', ok); server.once('exit', c => no(new Error(`approval screen stopped (${c})`))); });
    const page = await browser.newPage({ viewport: { width: 1440, height: 720 }, deviceScaleFactor: 2 });
    await page.goto(`http://127.0.0.1:${port}/`);
    await page.waitForFunction(() => state && state.items.every(i => i.result || i.error), null, { timeout: 300000 });
    await page.click('nav button[data-id="D-1"]');
    await page.screenshot({ path: path.join(root, 'docs/approval.png') });
    await page.goto('file://' + path.join(root, 'docs/sample-xray.html'));
    await page.pdf({ path: path.join(root, 'docs/sample-xray.pdf'), format: 'A4', printBackground: true, preferCSSPageSize: false });
    console.log('wrote docs/approval.png and docs/sample-xray.pdf');
  } finally { await browser.close(); server.kill(); }
})().catch(e => { console.error(`error: ${e.message}`); process.exit(1); });
