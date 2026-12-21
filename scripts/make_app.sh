#!/bin/sh
# Builds 小诊所.app in the repo folder:   sh scripts/make_app.sh
# Double-clicking the app stops whatever server is on port 80, starts one with the code in this folder, and opens the browser,
# so it always runs the latest code. Rebuild only if this folder moves (the app remembers the path).
cd "$(dirname "$0")/.." || exit 1
osacompile -o 小诊所.app \
  -e "do shell script \"cd '$PWD' && (lsof -ti tcp:80 -sTCP:LISTEN | xargs kill); sleep 1; .venv/bin/python3 -m emr >> emr.log 2>&1 & sleep 1\"" \
  -e 'open location "http://localhost/"'
