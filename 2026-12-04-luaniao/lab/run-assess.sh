#!/bin/bash
./lab/lab-up-lua.sh
cd ./lab/LuaN1aoAgent
GOAL="$(cat ./lab/goal.txt)"
node dist/src/cli.js --goal "$GOAL" --scope 127.0.0.1 --max-cycles 8 --max-parallel-tasks 2 --max-run-time-ms 600000 --jsonl --no-tui
