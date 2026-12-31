
"""Version 2: force the small model to restate the task, plan, and handle special cases;
verify the program's output is non-trivial and retry on failure or suspicious output."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Pull the first Python code block out of a reply."""
    if not reply:
        return None
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts:
        return None
    code = parts[0].split(FENCE)[0].strip()
    # Strip any stray leading/trailing fences or markers
    code = code.strip()
    if not code:
        return None
    try:
        compile(code, "prog.py", "exec")
    except (SyntaxError, ValueError):
        return None
    return code


def _looks_suspicious(task, answer):
    """Heuristic: flag answers that look like the model just echoed an input token."""
    a = (answer or "").strip()
    if not a:
        return True
    # A single token that is a capitalized name appearing in the task is suspect
    # (e.g. answer "Zoe" when task is about Zoe's relationship).
    words = set()
    for w in task.split():
        w = w.strip(".,;:()[]{}\"'")
        if w and w[0].isupper() and w.isalpha() and len(w) >= 3:
            words.add(w)
    if a in words and " " not in a:
        return True
    # Very short single token that is just a number equal to something trivially in the task
    # is usually fine, so we won't flag numbers.
    return False


def _run(code):
    try:
        r = env_global.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    return out


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_global
    env_global = env

    # Build a rigorous prompt. The small model is bad at reasoning and arithmetic,
    # but can write short Python. We force it to restate the task and special-case
    # the common failure modes (base conversion, graph/relationship, list reversal).
    prompt = (
        "You are a careful programmer. I will give you a task. "
        "You must write a short Python program (standard library only) that COMPUTES the answer "
        "and prints ONLY the final answer to stdout (no explanation, no labels, no extra whitespace).\n"
        "\n"
        "BEFORE writing code, do these steps:\n"
        "1. Restate in one sentence exactly what the task asks for and the required output format.\n"
        "2. Identify the exact algorithm. If it is a base conversion, use int(digits, base) to parse "
        "and a helper to emit in the target base (lowercase a-z for digits above 9). "
        "Do NOT hand-compute powers; let Python do it.\n"
        "3. If it is a graph / relationship / counting problem, build the structure explicitly in code "
        "(e.g. a set of edges, a dictionary of people) and count by iterating. Do NOT guess a number.\n"
        "4. If it is a list reversal or reordering, reverse the actual list in code.\n"
        "5. If it is a word/relationship question (e.g. 'what is X to Y?'), reason about the family "
        "roles explicitly and print the single relationship word.\n"
        "\n"
        "Then write the program in a ```python code block. It must be correct and must print only the answer.\n"
        "\n"
        "Task:\n" + task + "\n"
    )

    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    answer = _run(code) if code else None

    if not answer or _looks_suspicious(task, answer):
        # Retry with a sharper, more direct prompt that demands a working program.
        prompt2 = (
            "Write a correct, minimal Python program (stdlib only) that answers this task and prints "
            "ONLY the final answer. Re-derive it in code; do not guess. "
            "For base conversion use int(s, base) and a digit helper. "
            "For counting/relationship problems, build the data structure and compute the result by code.\n"
            "\nTask:\n" + task + "\n"
            "\nPut the code in a ```python block."
        )
        reply2 = env.small(prompt2, temperature=0.2, max_tokens=400)
        code2 = _extract_code(reply2)
        answer2 = _run(code2) if code2 else None
        if answer2 and not _looks_suspicious(task, answer2):
            answer = answer2
        elif answer2:
            answer = answer2

    if not answer:
        # Last resort: direct answer from the small model.
        direct = env.small(task + "\n\nReply with only the final answer, no explanation.",
                           temperature=0.0, max_tokens=120)
        answer = (direct or "").strip()
        # Trim any obvious wrapping words
        for bad in ("Answer:", "answer:", "The answer is", "Answer:"):
            if answer.startswith(bad):
                answer = answer[len(bad):].strip()

    return answer.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. "
        "solve() must use this model. At most 3 calls per task, at most 400 tokens each. "
        "It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin=\"\") runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. "
        "Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. "
        "Only inside improve(), at most 3 calls. Each call uses up part of a fixed lifetime budget.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. "
        "Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version. "
        "report has \"score\" (0 to 1), \"results\" (a list of {\"task\", \"expected\", \"got\", \"correct\", \"error\"}) and \"history\".\n"
        "- Only the Python standard library is available. There is no network. Nothing is remembered between tasks.\n\n"
        "KEY INSIGHTS:\n"
        "- The small model cannot reliably reason or do arithmetic in its head. It CAN write short Python. "
        "Always have it write a program that COMPUTES the answer, then run it.\n"
        "- Force it to restate the task and the exact algorithm before coding; give it explicit recipes for "
        "base conversion (int(s, base)), list reversal (list[::-1]), and graph/relationship counting (build edges/roles, iterate).\n"
        "- Detect suspicious answers (echoing a name from the task, empty output) and retry with a sharper prompt.\n"
        "- Never hand-compute; let Python do all arithmetic and parsing.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )

    return extract(env.big(prompt))
