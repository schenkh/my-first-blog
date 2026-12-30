#!/bin/sh
# Rebuild everything: sample report, test results, scorecard, video and offer page.
#   ./deliver.sh rules         offline and free
#   ./deliver.sh claude        real agent on the API; costs money
#   ./deliver.sh claude-code   real agent on your own Claude subscription
set -eu
cd "$(dirname "$0")"
engine="${1:-rules}"
export PYTHON="${PYTHON:-python3}"
mkdir -p docs samples

"$PYTHON" -m supportkit.synth
"$PYTHON" -m supportkit.xray data/synthetic/tickets.csv --store Harrowmint --labels data/synthetic/labels.csv --synthetic
cp runs/xray/report.html docs/sample-xray.html
cp runs/xray/summary.json samples/xray.json
"$PYTHON" -m supportkit.sample_review

judge=""; [ "$engine" = rules ] || judge="--judge"
status=0
"$PYTHON" -m supportkit.evals.run --engine "$engine" $judge || status=$?
[ "$status" -le 1 ] || { echo "The test run is incomplete. Run this again to continue it."; exit "$status"; }
cp "runs/evals/harrowmint/$engine/report.html" "samples/evals-$engine.html"
cp "runs/evals/harrowmint/$engine/summary.json" "samples/evals-$engine.json"

"$PYTHON" -m supportkit.simulate --engine "$engine"
"$PYTHON" -m supportkit.scorecard --log runs/simulated-log.jsonl --month 2026-11 --xray runs/xray/summary.json \
  --evals "runs/evals/harrowmint/$engine/summary.json" --causes stores/harrowmint/causes.json --simulated --out samples/scorecard.html

"$PYTHON" -m supportkit.site  # the video shows docs/xray.html
node tools/capture.cjs "$engine" &
capture=$!
node tools/record-demo.cjs "$engine"
wait "$capture"
"$PYTHON" -m supportkit.site
