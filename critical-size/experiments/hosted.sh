#!/bin/bash
# Finishes the brains that run on our own servers. Main run first, then the follow-up. `lab/fleet.py tend` must be running.
cd "$(dirname "$0")/.." || exit 1
W=/tmp/critical-size-hosts.want
one() {   # list, name, id, arms, lines needed (0 for the skill test only), out, cache
  local f="results/$6.jsonl"
  while [ "$5" -gt 0 ] && [ "$(grep -c "\"brain\": \"$3\"" $f)" -lt "$5" ]; do python3 -W ignore -u experiments/sweep.py --list $1 --brains $2 --arms $4 --reps 3 --seed 100 --parallel 9 --cache results/$7.sqlite --out $f >> results/hosted_$2.log 2>&1; sleep 20; done
  while ! grep -q "\"brain\": \"$3\"" results/skill.jsonl; do python3 -W ignore -u experiments/skill.py $2 >> results/hosted_$2.log 2>&1; sleep 20; done
  sed -i "\#^$3\$#d" $W; echo "$(date -u +%H:%M) $2 done" >> /tmp/hosted.log; }
A=unjudged,judged,frozen; B=unjudged,judged
printf '%s\n' Qwen/Qwen3-4B-Instruct-2507 Qwen/Qwen2.5-7B-Instruct meta-llama/Llama-3.2-3B-Instruct Qwen/Qwen2.5-Coder-7B-Instruct google/gemma-4-12B-it > $W
one brains.json qwen3-4b Qwen/Qwen3-4B-Instruct-2507 $A 9 lines small_cache_4b &
one brains.json qwen2.5-7b Qwen/Qwen2.5-7B-Instruct $A 9 lines small_cache_own &
one brains.json llama-3b meta-llama/Llama-3.2-3B-Instruct $A 9 lines small_cache_l3 &
one brains_more.json coder-7b Qwen/Qwen2.5-Coder-7B-Instruct $B 6 lines_more small_cache_more &
one brains.json gemma4-12b google/gemma-4-12B-it $A 9 lines small_cache_g12 & g=$!
for j in $(jobs -p); do [ $j = $g ] || wait $j; done
printf '%s\n' openbmb/MiniCPM5-2B Qwen/Qwen3.5-9B Qwen/Qwen3-VL-4B-Instruct >> $W
one brains_more.json minicpm5-2b openbmb/MiniCPM5-2B $B 6 lines_more small_cache_more &
one brains_more.json qwen3.5-9b Qwen/Qwen3.5-9B $B 6 lines_more small_cache_q9 &
one brains_more.json qwen3vl-4b Qwen/Qwen3-VL-4B-Instruct $B 6 lines_more small_cache_vl &
wait; touch /tmp/hosted.done
