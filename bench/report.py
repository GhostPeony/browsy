"""Summarise benchmark runs: python bench/report.py results.jsonl [split]"""

import json
import sys
from statistics import mean, median

runs = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
if len(sys.argv) > 2:
    runs = [r for r in runs if r["split"] == sys.argv[2]]
print(f"{'split':8}{'arm':9}{'runs':>5}{'perfect':>9}{'correct':>9}{'missed':>8}{'wrong':>7}{'touched':>9}{'median s':>10}{'mean s':>8}{'calls':>7}{'in':>9}{'out':>7}{'errors':>8}{'unfinished':>12}{'crashed':>9}")
for split in [*dict.fromkeys(r["split"] for r in runs), "all"]:
    for arm in sorted({r["arm"] for r in runs}):
        every = [r for r in runs if r["arm"] == arm and split in (r["split"], "all")]
        ok = [r for r in every if "crash" not in r]
        if ok:
            total = sum(r["fields"] for r in ok)
            print(f"{split:8}{arm:9}{len(ok):5}{sum(r['perfect'] for r in ok) / len(ok):9.0%}{sum(r['correct'] for r in ok) / total:9.1%}{sum(r['missed'] for r in ok):8}{sum(r['wrong'] for r in ok):7}"
                  f"{sum(r['touched'] for r in ok):9}{median(r['seconds'] for r in ok):10.1f}{mean(r['seconds'] for r in ok):8.1f}{mean(r['calls'] for r in ok):7.1f}{mean(r['tokens_in'] for r in ok):9.0f}"
                  f"{mean(r['tokens_out'] for r in ok):7.0f}{sum(r['tool_errors'] for r in ok):8}{sum(r['end'] != 'done' for r in ok):12}{len(every) - len(ok):9}")
