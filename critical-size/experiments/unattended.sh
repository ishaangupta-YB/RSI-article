#!/bin/bash
# What still needs the provider, stage by stage. Every line resumes from its trace, so this can be stopped and started again. It never stops a server. That is done by hand at the end.
cd "$(dirname "$0")/.." || exit 1
save() { exec 9>/tmp/critical-size-git.lock; flock 9; git add results && git commit -qm "Unattended run: $1

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01KYVG46otxbh5Tch4n7ywBK" && git push -q; exec 9>&-; }
run() {   # label, test that is true when finished, command
  while ! eval "$2"; do
    "${@:3}" >> "results/unattended_$1.log" 2>&1 & p=$!
    while kill -0 $p 2>/dev/null; do for _ in $(seq 120); do kill -0 $p 2>/dev/null || break; sleep 10; done; save "$1"; done; sleep 30
  done; save "$1 finished"; }
lines() { echo "[ \$(cat $1 2>/dev/null | wc -l) -ge $2 ]"; }
S="python3 -W ignore -u experiments/sweep.py --rpm 18 --places 4"
run recursion "$(lines results/lines_recursion.jsonl 60)" $S --reps 6 --seed 500 --brains deepseek-flash,gemma-26b,mimo-flash,qwen3.8-27b,glm-flash --arms judged,frozen --parallel 60 --cache results/small_cache_rec.sqlite --out results/lines_recursion.jsonl
python3 -W ignore experiments/exam.py --sets sealed2 --lines lines_recursion.jsonl >> results/unattended_exam.log 2>&1; python3 experiments/analyze_recursion.py > results/recursion.log 2>&1; save "recursion test graded"; touch /tmp/recursion.done
run 35b '[ $(grep -c Qwen3.5-35B results/lines_more.jsonl) -ge 6 ]' $S --list brains_more.json --brains qwen3.5-35b --arms unjudged,judged --reps 3 --seed 100 --parallel 6 --cache results/small_cache_35b.sqlite --out results/lines_more.jsonl
run skill 'grep -q Qwen3.5-35B results/skill.jsonl' python3 -W ignore -u experiments/skill.py qwen3.5-35b
run improver '[ -f results/improver.done ]' python3 -W ignore -u experiments/improver.py
run long "$(lines results/lines_long.jsonl 18)" $S --reps 3 --seed 300 --budget 24 --brains deepseek-flash,gemma-26b,glm-flash --arms unjudged,judged --parallel 18 --cache results/small_cache_long.sqlite --out results/lines_long.jsonl
touch /tmp/all.done
