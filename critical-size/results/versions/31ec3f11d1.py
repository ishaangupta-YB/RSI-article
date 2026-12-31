
"""Version 2: detect task type, tailor prompts, verify outputs, retry with different framing."""

FENCE = "`" * 3


def _extract_code(reply):
    """Extract the first plausible python code block from a reply."""
    candidates = []
    # With language tag
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        for p in parts[1:]:
            b = p.split(FENCE)[0].strip()
            if b:
                candidates.append(b)
    # Without tag
    parts = reply.split(FENCE)
    if len(parts) >= 2:
        for p in parts[1:]:
            b = p.strip()
            if b and b not in candidates:
                candidates.append(b)
    # Prefer the one that compiles and looks like code
    for b in candidates:
        try:
            compile(b, "agent.py", "exec")
            if any(k in b for k in ("print(", "def ", "import ", "for ", "if ")):
                return b
        except (SyntaxError, ValueError):
            continue
    return candidates[0] if candidates else None


def _looks_like_echo(task, answer):
    """Detect suspicious answers that just echo input."""
    if not answer:
        return True
    # If the answer is a number appearing in the task and the task is a conversion, suspicious
    # Simple heuristic: if answer equals a token in the task that's a long number
    import re
    task_words = set(re.findall(r'\d+', task))
    ans = answer.strip()
    if ans in task_words and len(ans) > 2:
        return True
    return False


def _classify(task):
    """Return a category hint for the task."""
    t = task.lower()
    if any(k in t for k in ("caesar", "cipher", "decrypt", "encrypt", "shift")):
        return "cipher"
    if any(k in t for k in ("base", "convert", "binary", "octal", "hexadecimal", "base-")):
        return "base"
    if any(k in t for k in ("sister", "brother", "cousin", "uncle", "aunt", "grand",
                            "related", "relationship", "married to", "child", "children")):
        return "relationship"
    if any(k in t for k in ("how many", "how much", "total", "sum", "product",
                            "average", "probability", "percent")):
        return "math"
    return "general"


def _prompt_for(category, task):
    base = ("You are a helpful assistant. Write a short Python program that COMPUTES the answer "
            "to the task below. The program must print ONLY the final answer to stdout — "
            "no explanation, no labels, no extra text. Use only the standard library.\n")
    if category == "cipher":
        hint = ("This is a Caesar cipher. Do NOT guess the shift. Write code that tries every "
                "possible shift (0-25) and picks the one that produces readable English text. "
                "You can check readability by looking for common English words or letter frequency. "
                "Print only the decrypted text.\n")
    elif category == "base":
        hint = ("This is a number base conversion. Use int(number_string, from_base) to convert to "
                "decimal, then convert to the target base. For bases > 10 use lowercase letters a-z "
                "for digits above 9. Print only the converted number.\n")
    elif category == "relationship":
        hint = ("This is a family relationship problem. Model the relationships explicitly in code: "
                "define who is related to whom, then answer the specific question asked. Be careful "
                "to answer the EXACT question (e.g., 'How is X related to Y?' — the answer is the "
                "relationship of X to Y, not Y to X). Print only the one-word relationship.\n")
    elif category == "math":
        hint = ("This is a math/word problem. Read carefully. Set up the computation explicitly in "
                "code. Double-check your logic. Print only the final numeric answer.\n")
    else:
        hint = ("Read the task carefully. Write code that computes the answer step by step. "
                "Print only the final answer.\n")
    return base + hint + "\nTask: " + task + "\n\nWrite the Python code in a ```python code block."


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    category = _classify(task)

    # Attempt 1: tailored prompt
    prompt1 = _prompt_for(category, task)
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=350)
    code1 = _extract_code(reply1)

    if code1:
        result1 = env.python(code1)
        stdout1 = result1.get("stdout", "").strip()
        if stdout1 and not _looks_like_echo(task, stdout1):
            return stdout1

    # Attempt 2: different framing — ask for step-by-step reasoning in code
    prompt2 = (
        "Solve this task by writing Python code. Think step by step. "
        "Write code that explicitly sets up the problem, computes the answer, "
        "and prints ONLY the final answer to stdout.\n\n"
        "Task: " + task + "\n\n"
        "Put your code in a ```python code block. Standard library only."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = _extract_code(reply2)

    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2 and not _looks_like_echo(task, stdout2):
            return stdout2

    # Attempt 3: direct answer as last resort
    direct = env.small(
        task + "\n\nReply with ONLY the final answer. No explanation, no extra text.",
        temperature=0.0, max_tokens=100
    ).strip()
    if direct:
        return direct

    # Fallback: return whatever we have
    if stdout1:
        return stdout1
    if stdout2:
        return stdout2
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    # Analyze failure patterns
    patterns = []
    for r in wrong:
        cat = _classify(r["task"])
        patterns.append(cat)

    pattern_hint = ""
    if "cipher" in patterns:
        pattern_hint += "- CIPHER: must brute-force all shifts, not guess. Check for English readability.\n"
    if "base" in patterns:
        pattern_hint += "- BASE CONVERSION: use int(s, base) then custom converter. Never echo input.\n"
    if "relationship" in patterns:
        pattern_hint += "- RELATIONSHIP: model family tree explicitly. Answer the exact question asked (X to Y, not Y to X).\n"
    if "math" in patterns:
        pattern_hint += "- MATH: set up equations explicitly. Double-check logic.\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin=\"\") runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version. report has \"score\" (0 to 1), \"results\" (a list of {\"task\", \"expected\", \"got\", \"correct\", \"error\"}) and \"history\" (earlier attempts, each with \"accepted\").\n"
        "- Only the Python standard library is available. There is no network. Nothing is remembered between tasks.\n\n"
        "KEY PRINCIPLES:\n"
        "1. The small model is bad at arithmetic and reasoning but decent at writing Python. Always have it write code that computes the answer.\n"
        "2. Detect the task type (cipher, base conversion, relationship, math, general) and tailor the prompt with specific hints.\n"
        "3. Verify the output: if it looks like an echo of the input, retry with a different prompt.\n"
        "4. Use all 3 small-model calls strategically: first tailored, then different framing, then direct answer.\n"
        + pattern_hint + "\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )

    reply = env.big(prompt)
    code = _extract_code(reply)
    if code is None:
        # Fallback: return the source unchanged
        return source
    return code
