#!/bin/bash
# Finishes what still needs the provider's free capacity, stage by stage. Every line resumes from its trace, so this can be stopped and started again.
cd "$(dirname "$0")/.." || exit 1
save() { git add results && git commit -qm "Unattended run: $1

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01KYVG46otxbh5Tch4n7ywBK" && git push -q; }
until_done() {   # label, expected lines, file, sweep arguments
  while [ "$(cat "$3" 2>/dev/null | wc -l)" -lt "$2" ]; do
    python3 -W ignore -u experiments/sweep.py ${@:4} >> "results/unattended_$1.log" 2>&1 & p=$!
    while kill -0 $p 2>/dev/null; do for _ in $(seq 90); do kill -0 $p 2>/dev/null || break; sleep 10; done; save "$1, $(cat "$3" 2>/dev/null | wc -l) of $2 lines"; done; sleep 30
  done; save "$1 finished"; }
until_done recursion 60 results/lines_recursion.jsonl --reps 6 --seed 500 --brains deepseek-flash,gemma-26b,mimo-flash,qwen3.8-27b,glm-flash --arms judged,frozen --parallel 60 --rpm 18 --places 4 --cache results/small_cache_rec.sqlite --out results/lines_recursion.jsonl
python3 -W ignore experiments/exam.py --sets sealed2 --lines lines_recursion.jsonl >> results/unattended_exam.log 2>&1; python3 experiments/analyze_recursion.py > results/recursion.log 2>&1; save "recursion test graded"; touch /tmp/recursion.done
until_done long 18 results/lines_long.jsonl --reps 3 --seed 300 --budget 24 --brains deepseek-flash,gemma-26b,glm-flash --arms unjudged,judged --parallel 18 --rpm 18 --places 4 --cache results/small_cache_long.sqlite --out results/lines_long.jsonl
python3 -W ignore -u experiments/improver.py 0 >> results/unattended_improver.log 2>&1; python3 experiments/analyze_more.py > results/more.log 2>&1; save "long lines and rewriter test"; touch /tmp/all.done
pkill -f "fleet.py keep"; python3 lab/fleet.py stop
