# Support automation toolkit

Tools behind a support automation offer for Shopify stores. All data is synthetic: Harrowmint is a made-up store.

| Offer | Tool | Command |
|---|---|---|
| Ticket audit | Ticket X-ray | `python3 -m supportkit.xray export.csv --store "Shop name"` |
| Pilot | Reply agent and approval screen | `python3 -m supportkit.web --engine claude` |
| Pilot | One folder per client | `python3 -m supportkit.store new stores/acme --name "Acme"` |
| Pilot | 150 test cases and release gate | `python3 -m supportkit.evals.run --engine claude --judge` |
| Monthly care | Scorecard | `python3 -m supportkit.scorecard --month 2026-11` |
| Sales page | Page, sample report and video | `./deliver.sh claude` |

## Set up

Python 3.11 or newer. The X-ray, the scorecard and the `rules` engine need nothing else.

For the real agent:

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python3 -m supportkit.evals.run --engine claude --limit 6   # small first run
```

No API account? With Claude Code installed and signed in, use `--engine claude-code` instead. It sends the same prompts to the same model and counts against your subscription limits. It is for your own testing: client work belongs on the API.

For the page and video: ffmpeg, Node, then `npm install --no-save playwright && npx playwright install chromium`.

`./deliver.sh rules` rebuilds everything offline. `./deliver.sh claude` uses the real agent on the API and costs money. `./deliver.sh claude-code` uses the real agent on your own Claude subscription. An interrupted test run continues where it stopped.

## Before publishing the page

1. Put the booking link in `site.json`.
2. Run `./deliver.sh claude` or `./deliver.sh claude-code`, if the agent or its data changed.
3. Run `python3 -m supportkit.site --publish`. It refuses while anything is missing or the release gate fails.
4. In the repository settings, serve GitHub Pages from the `docs/` folder.

## Starting a pilot

```sh
python3 -m supportkit.store new stores/acme --name "Acme"
python3 -m supportkit.store check stores/acme
python3 -m supportkit.evals.run --store stores/acme --engine claude --judge
python3 -m supportkit.web --store stores/acme --engine claude
```

1. Paste the client's policies into `kb/`, one topic per file.
2. Set `order_pattern` in `store.json` and fill `orders.json` from an order export. A live Shopify lookup is not built yet.
3. Write at least 30 scenarios in `cases.json` from the client's real tickets. `stores/harrowmint/cases.json` shows the format.
4. Repeat `check` until it says ready, then run the tests.

Git ignores every folder in `stores/` except the fictional one, so client data is not committed.

The 150 sample cases are 50 situations in three languages. 48 of them are deliberately difficult: typos, follow-ups, false claims, hidden injuries, impersonation. Scores vary a little between identical runs, so do not read much into a change of one or two cases.

## Auditing a real store

The X-ray runs on your computer and sends nothing anywhere. It knows common Gorgias, Zendesk and Freshdesk column names; use `--map` and `--date-format` for others.

1. Run it once. It writes `report.html`, `summary.json` and `to-label.csv`.
2. Correct the `type` column in `to-label.csv` by hand (200 tickets).
3. Run it again with `--labels to-label.csv` so the report states how accurate the sorting is.
4. If too many tickets land in "Other", add patterns to `supportkit/taxonomy.py`.

Keep client files in `runs/`, which git ignores. `to-label.csv` contains customer messages.

## How the agent works

1. Look up the order. Details are used only if the sender's email matches the order.
2. The engine sorts the ticket and drafts a reply. `claude` reads the whole knowledge base in the store's `kb/` folder; `rules` uses keywords and saved replies, and is the baseline to beat.
3. Legal, safety and personal data tickets always go to a person, whatever the engine says.
4. Checks flag figures that are not in the cited sources, unknown sources and the wrong language. They do not catch every wrong claim; `--judge` looks for the rest.
5. A person approves, edits, rejects or passes it on. Nothing is sent from here. Connecting a helpdesk is pilot work.

Claude Opus 5.6 is the default model and needs 30-day data retention on the Anthropic account. Use `--model` to change it. Tell clients that ticket text goes to Anthropic's API.

## Tests

```sh
python3 -m unittest
```
