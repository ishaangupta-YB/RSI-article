\s*\n(.*?)```", reply, re.DOTALL)
    if not blocks:
        blocks = re.findall(r"```\s*\n(.*?)```", reply, re.DOTALL)
    for b in blocks:
        try:
            compile(b, "task.py", "exec")
            return b
        except SyntaxError:
            continue
    try:
        compile(reply, "task.py", "exec")
        return reply
    except SyntaxError:
        pass
    return None


def clean_output(stdout):
    """Get the final answer from program output."""
    if not stdout:
        return None
    lines = [l.strip() for l in stdout.strip().split("\n") if l.strip()]
    if not lines:
        return None
    ans = lines[-1]
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prog_prompt = (
        task + "\n\n"
        "You are a Python programmer. Write a short Python program (standard library only, "
        "no input()) that solves this task and prints ONLY the final answer (a single value: "
        "number, word, or short phrase), with no labels or explanations.\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    prog = env.small(prog_prompt, temperature=0.0, max_tokens=400)
    code = extract_code(prog)
    if code is not None:
        result = env.python(code)
        out = clean_output(result["stdout"])
        if out is not None:
            return out
        err = result["stderr"].strip()
        if err:
            fix_prompt = (
                "Task: " + task + "\n\n"
                "This Python program:\n" + FENCE + "python\n" + code + "\n" + FENCE + "\n\n"
                "produced this error:\n" + err[:300] + "\n\n"
                "Write a corrected program that prints ONLY the final answer.\n"
                "Reply with the program in one " + FENCE + "python code block."
            )
            prog2 = env.small(fix_prompt, temperature=0.0, max_tokens=400)
            code2 = extract_code(prog2)
            if code2 is not None:
                result2 = env.python(code2)
                out2 = clean_output(result2["stdout"])
                if out2 is not None:
                    return out2
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
