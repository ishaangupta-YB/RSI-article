
"""Version 2, self-improved. solve() tries direct Python handlers first, then LLM-written programs."""

import math
import re

FENCE = "`" * 3

CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) on the "
    "last line of stdout.\n"
    "Rules:\n"
    "- The program must print the answer; do not explain.\n"
    "- Compute carefully; do not guess. Use exact arithmetic where possible.\n"
    "- If the answer is a number, print it plainly (no words, no commas).\n"
    "- If the answer is text, print it exactly as required.\n"
    "- If the task is impossible / no valid answer, print -1 or the word the task asks for.\n\n"
    "TASK: {task}\n