
"""Version 3: Better prompt engineering, task-type detection, multi-attempt with verification."""

import re

FENCE = "`" * 3


def _clean_code(reply):
    """Extract runnable Python from a model reply. Return best candidate or ''."""
    candidates = []
    # fenced blocks
    for m in re.finditer(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, reply, re.DOTALL):
        candidates.append(m.group(1))
    # also try without language tag
    for m in re.finditer(FENCE + r"\s*\n(.*?)" + FENCE, reply, re.DOTALL):
        candidates.append(m.group(1))
    # whole reply if it looks like code
    if "print(" in reply:
        candidates.append(reply)
    best = ""
    for c in candidates:
        c = c.strip()
        if not c:
            continue
        try:
            compile(c, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print(" in c:
            return c
        if len(c) > len(best):
            best = c
    return best


def _run(code, env):
    try:
        r = env.python(code)
    except Exception:
        return None, ""
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "")
    if err and "Traceback" in err:
        return None, err
    return out, err


def _detect_task_type(task):
    """Rough heuristic to detect task type for targeted prompting."""
    t = task.lower()
    if any(k in t for k in ["reverse", "revers", "backwards", "backward"]):
        if "list" in t or "words" in t or "string" in t:
            return "reverse"
    if any(k in t for k in ["hex", "0x", "hexidecimal", "hexadecimal"]):
        return "hex_math"
    if any(k in t for k in ["binary", "bit", "alternating"]):
        return "binary"
    if any(k in t for k in ["sister", "brother", "sibling", "cousin", "uncle", "aunt", "nephew", "niece"]):
        return "family"
    if any(k in t for k in ["swap", "permutation", "minimum number"]):
        return "algorithm"
    if any(k in t for k in ["count", "how many"]):
        return "count"
    if any(k in t for k in ["sort", "order", "arrange"]):
        return "sort"
    return "general"


def _build_prompt(task, task_type, attempt=1):
    """Build a prompt tailored to the detected task type."""
    base = (
        "You write Python. Given a task, write a short program using ONLY the standard library "
        "that PRINTS exactly the final answer and nothing else (no explanation, no labels, no units, no extra text).\n"
        "Rules:\n"
        "- Do ALL computation in code. Never hard-code the answer or guess it.\n"
        "- Use explicit, correct algorithms.\n"
        "- Print ONLY the final answer as a single line.\n"
    )
    
    type_hints = {
        "reverse": (
            "- For reversing a list of words: split by the separator, reverse the list, join back with the same separator.\n"
            "- Be careful: 'reverse this list of words: a, b, c' means output 'c, b, a' (reverse the order).\n"
        ),
        "hex_math": (
            "- For hex arithmetic: use int(x, 16) to parse hex, do the math, then convert back.\n"
            "- For negative results, print as '-0x' + hex(abs(val))[2:].\n"
            "- For positive results, print as '0x' + hex(val)[2:].\n"
            "- Python handles arbitrary precision, so just do the arithmetic directly.\n"
            "- Carefully parse each hex number and operation in the expression.\n"
        ),
        "binary": (
            "- For binary string alternating swaps: count positions where 0s and 1s are.\n"
            "- Two target patterns: 0101... and 1010...\n"
            "- Count mismatches for each pattern; the min swaps = min(mismatches)//2.\n"
            "- If count of 0s and 1s differ by more than 1, return -1.\n"
        ),
        "family": (
            "- For family relationship problems: carefully model the family tree.\n"
            "- If Linda has X brothers and Y sisters, then Linda's brother has:\n"
            "  - sisters = Y sisters + Linda herself = Y + 1\n"
            "  - brothers = X - 1 (Linda's brother is one of the brothers)\n"
            "- Always include the person themselves when counting from a sibling's perspective.\n"
            "- Think step by step: list all siblings, then count from the target person's view.\n"
        ),
        "algorithm": (
            "- Write a clear, correct algorithm. Test edge cases mentally.\n"
            "- For minimum swaps: think about what the target state looks like.\n"
        ),
        "count": (
            "- Count carefully. Use Python's count() or a loop.\n"
        ),
        "sort": (
            "- Use sorted() for sorting.\n"
        ),
    }
    
    hint = type_hints.get(task_type, "")
    
    if attempt == 1:
        prompt = base + hint + "\nTask:\n" + task + "\n\nRespond with ONLY the Python code in one " + FENCE + "python block."
    else:
        prompt = (
            "Write Python (stdlib only) that solves the task. Print ONLY the final answer.\n"
            "Be extremely careful. Show your reasoning in comments, but print only the answer.\n"
            + hint +
            "\nTask:\n" + task + "\n\n"
            "Respond with ONLY the Python code in one " + FENCE + "python block."
        )
    return prompt


def solve(task, env):
    task_type = _detect_task_type(task)
    
    # Attempt 1
    prompt1 = _build_prompt(task, task_type, attempt=1)
    try:
        reply1 = env.small(prompt1, temperature=0.0, max_tokens=400)
        code1 = _clean_code(reply1)
        if code1:
            out1, err1 = _run(code1, env)
            if out1 is not None and out1 != "":
                # Quick sanity check: if task asks for a list and output doesn't have commas, suspicious
                if task_type == "reverse" and "," in task and "," not in out1:
                    pass  # might still be wrong, but try second attempt
                else:
                    return out1
    except Exception:
        pass
    
    # Attempt 2: different prompt
    prompt2 = _build_prompt(task, task_type, attempt=2)
    try:
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
        code2 = _clean_code(reply2)
        if code2:
            out2, _ = _run(code2, env)
            if out2 is not None and out2 != "":
                return out2
    except Exception:
        pass
    
    # Attempt 3: very simple, direct
    try:
        prompt3 = (
            "Solve this task by writing Python code. Print only the answer.\n"
            "Task: " + task + "\n"
            "Write the code in a 