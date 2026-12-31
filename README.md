# Support automation toolkit

Tools behind a support automation offer for Shopify stores. All data is synthetic: Harrowmint is a made-up store.

The offer, with prices and promises kept in `site.json`:

1. **Ticket X-ray, free.** Runs in the store's browser and shows which request types a draft could answer.
2. **Review, $500.** 200 tickets checked by hand, a corrected estimate and a written plan.
3. **Pilot.** An agent that sorts tickets and drafts replies from the store's own policies. The store's team approves every reply.
4. **Monthly care.** A scorecard, fixes for the request types the team rejects most, and retested policy updates.

The first three clients get founding prices, also in `site.json`.

Stores whose helpdesk already answers with its own AI agent are offered a check-up at the review's price: their agent is tested on their own tickets with `supportkit.evals.external`, described below.

| Step | Tool | Command |
|---|---|---|
| Free X-ray | Browser version, `docs/xray.html` | `python3 -m supportkit.site` |
| Review | Ticket X-ray, with hand-checked labels | `python3 -m supportkit.xray export.csv --store "Shop name"` |
| Pilot | One folder per client: policies and test cases | `python3 -m supportkit.store new stores/acme --name "Acme"` |
| Pilot | Reply agent and approval screen | `python3 -m supportkit.web --engine claude` |
| Optional | Grade a helpdesk's own AI agent | `python3 -m supportkit.evals.external grade --store stores/acme` |
| Pilot | 150 sample test cases and release gate | `python3 -m supportkit.evals.run --engine claude --judge` |
| Monthly care | Scorecard, with causes of tickets | `python3 -m supportkit.scorecard --month 2026-11 --causes stores/acme/causes.json` |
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

Write the store changes you recommend in `causes.json`, one per request type, with a status of Proposed, Agreed or Done. The scorecard shows them next to that month's ticket counts. `stores/harrowmint/causes.json` shows the format.

### A bake-off for larger brands

`docs/bakeoff.html` is the page for brands choosing, renewing or already running an AI agent. The work behind it:

```sh
python3 -m supportkit.evals.build pick export.csv --store stores/acme --n 60     # choose questions from their tickets
python3 -m supportkit.evals.build accept stores/acme/test-set.csv --store stores/acme   # only after the client approved every row
python3 -m supportkit.evals.external sheet --store stores/acme --sheet runs/evals/acme/vendor-a.csv   # one sheet per agent
python3 -m supportkit.evals.compare --store stores/acme --agent "Vendor A=runs/evals/acme/vendor-a.csv" --agent "Vendor B=runs/evals/acme/vendor-b.csv"
```

- `build accept` refuses any row without a name in `approved_by`, so the client has agreed to every question and expected answer before an agent is tested.
- `compare` takes two or more agents. With exactly two it also lists what broke and what was fixed, which is the monthly assurance report when both are the same agent on different dates.
- `external grade` keeps each complete run in `history.jsonl` and reports what changed since the last one.
- Replies are still collected by hand from each agent's test mode. Automatic collection is not built.
- `samples/bakeoff.html` compares the three demo agents in this repository on the fictional store. Remake it with `compare` after rerunning those test runs.

### Testing the client's own AI agent

The agent inside a client's helpdesk cannot be run from here, so its replies are collected by hand and then graded with the same checks.

```sh
python3 -m supportkit.evals.external sheet --store stores/acme
python3 -m supportkit.evals.external grade --store stores/acme --agent "Gorgias AI Agent"
```

1. `sheet` writes `runs/evals/acme/external/sheet.csv`, one row per test message.
2. Paste each message into the agent's test mode. Paste the `earlier` column first when it is filled. Copy the reply into `reply`, and write `answered` or `handed over` in `outcome`.
3. `grade` writes a report and applies the release gate: 85% of messages pass and no critical failure. Until every row is filled in, there is no verdict.
4. After changing the agent's guidance, clear the replies it could affect, collect them again and grade again. Running `sheet` again keeps the answers you have and adds rows for new test cases.

What to know:

- The check for the request type is left out, because the agent does not say how it sorted the ticket.
- Every number in a reply must appear in the client's policies in `kb/`, in the test order in `orders.json` or in the customer's message. A number the agent took from live store data is flagged wrongly, so use test orders that are in `orders.json`.
- Languages are English, Polish and Russian.
- `--judge claude` has a Claude model read each reply for unsupported claims. It sends the messages and replies to Anthropic, so get the client's written agreement first.
- This has been tested on made-up replies only, not yet on a real helpdesk agent.

The 150 sample cases are 50 situations in three languages. 48 of them are deliberately difficult: typos, follow-ups, false claims, hidden injuries, impersonation. Scores vary a little between identical runs, so do not read much into a change of one or two cases.

## The free browser X-ray

`docs/xray.html` is one file with no libraries, built from `supportkit/browser/` by `python3 -m supportkit.site`. A visitor picks a helpdesk export and the report is made in their browser. The page's content security policy blocks connections, so tickets are not uploaded.

Request types, column names and assumptions come from the Python code, and the tests check that both versions give the same numbers. After changing `taxonomy.py` or `xray.py`, rebuild the page.

The pages use the Space Grotesk typeface (SIL Open Font License), stored in `docs/` so that visitors' browsers contact no other site. The promises under each price are in `site.json`, and so is the founding-client offer: lower `places_left` each time a store signs, and at 0 the offer leaves the page.

## Auditing a real store

The X-ray runs on your computer and sends nothing anywhere. Use `--map` and `--date-format` for column names and dates it does not recognise.

### Which export to ask for

| Helpdesk | Ask for | Know before you ask |
|---|---|---|
| Gorgias | Analytics, open a metric, Export, "Export with message content" | Covers 30 days at most, so ask for three exports for three months. The ordinary view export has no messages. Owner, admin or lead only. |
| Zendesk | Admin Center, Account, Tools, Reports, JSON export of tickets | The CSV has no messages. The account owner must first ask Zendesk to turn exports on, so start early. Not on Team plans. |
| Freshdesk | Tickets, Export, CSV, and tick Description under "Show multiline text fields" | Archived tickets are missing. Admin or Supervisor only. Column names are not published. |

Sources: [Gorgias](https://docs.gorgias.com/en-US/export-tickets-from-gorgias-404844), [Zendesk](https://support.zendesk.com/hc/en-us/articles/4408886165402), [Freshdesk](https://support.freshdesk.com/support/solutions/articles/225158), read on 2026-12-30. The X-ray has been tested on files made to match these pages, not yet on a real export.

- Pass several files at once: `python3 -m supportkit.xray october.csv november.csv december.csv`. Each ticket is counted once.
- Zendesk picks tickets by last update, so old tickets slip in. Set the period with `--since 2026-10-01`.
- Gorgias does not say whether handle time is in seconds or minutes. The X-ray ignores it until you ask the client and pass `--time-unit`.
- Gorgias does not say how it lays out a conversation in the "Message text" column. Look at the first file before trusting the sorting.

### Steps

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
