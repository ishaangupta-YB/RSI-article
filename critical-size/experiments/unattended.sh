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
# The recursion test and its exam ran first and are done.
# Qwen3.5 35B falls asleep at the provider and I may not wake it. It runs only while it is awake, within a time limit, once before and once after the other stages.
live() { curl -s https://api.hub.sybil.com/hub/catalog | python3 -c 'import json,sys; d=json.load(sys.stdin); d=d if isinstance(d,list) else d.get("models") or d.get("data"); sys.exit(not any(m["id"]=="Qwen/Qwen3.5-35B-A3B-FP8" and m.get("serving")=="live" for m in d))'; }
try35() { live && [ $(grep -c Qwen3.5-35B results/lines_more.jsonl) -lt 6 ] && timeout 3000 $S --list brains_more.json --brains qwen3.5-35b --arms unjudged,judged --reps 3 --seed 100 --parallel 6 --cache results/small_cache_35b.sqlite --out results/lines_more.jsonl >> results/unattended_35b.log 2>&1
  live && ! grep -q Qwen3.5-35B results/skill.jsonl && timeout 900 python3 -W ignore -u experiments/skill.py qwen3.5-35b >> results/unattended_skill.log 2>&1; save 35b; }
try35
run improver '[ -f results/improver.done ]' python3 -W ignore -u experiments/improver.py
run long "$(lines results/lines_long.jsonl 18)" $S --reps 3 --seed 300 --budget 24 --brains deepseek-flash,gemma-26b,glm-flash --arms unjudged,judged --parallel 18 --cache results/small_cache_long.sqlite --out results/lines_long.jsonl
try35
touch /tmp/all.done
