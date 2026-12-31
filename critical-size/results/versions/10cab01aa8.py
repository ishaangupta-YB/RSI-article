
FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try fenced blocks, then the whole reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        # Try each block
        for i in range(1, len(parts)):
            block = parts[i].split(FENCE, 1)[0]
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
        # Fall back to first block
        return parts[1].split(FENCE, 1)[0]
    # No fence, try whole reply
    try:
        compile(reply, "code", "exec")
        return reply
    except (SyntaxError, ValueError):
        return reply


def extract_file(reply):
    """Find the complete agent file in a reply."""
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


def solve(task, env):
    """Answer one task by having the small model write Python code to compute the answer."""
    # Strategy: ask small model to write a Python program that prints the answer
    prompt = (
        "Write a Python program that solves the following task and prints ONLY the final answer (no explanation).\n"
        "The program should use only the Python standard library.\n"
        "Put the program in a ```python code block.\n\n"
        "Task: " + task + "\n\n"
        "Write the Python program:"
    )
    
    best_answer = ""
    
    for attempt in range(3):
        try:
            reply = env.small(prompt, temperature=0.0 if attempt == 0 else 0.3, max_tokens=400)
            code = extract_code(reply)
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()
            
            if stdout and not stderr:
                best_answer = stdout
                break
            elif stdout:
                # Got output but also stderr, still use stdout
                best_answer = stdout
                break
        except Exception:
            continue
    
    # If code execution failed, fall back to direct small model answer
    if not best_answer:
        try:
            best_answer = env.small(
                task + "\n\nReply with only the final answer, no explanation.",
                temperature=0.0, max_tokens=200
            ).strip()
        except Exception:
            best_answer = ""
    
    return best_answer.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Categorize failures to give the big model better context
    failure_examples = []
    for r in wrong[:5]:
        failure_examples.append(
            "TASK: " + r["task"][:300] + "\n"
            "EXPECTED: " + r["expected"][:200] + "\n"
            "GOT: " + r["got"][:200] + "\n"
            "ERROR: " + str(r.get("error", ""))[:100]
        )
    
    cases_text = "\n---\n".join(failure_examples)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "KEY INSIGHT: The small model (env.small) is weak at arithmetic, counting, and transformations, "
        "but good at writing Python code. The env.python tool can run that code. "
        "So solve() should ask the small model to write a Python program that computes and prints the answer, "
        "then run it with env.python. This is much more reliable than asking the small model for a direct answer.\n\n"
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
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases_text + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    try:
        reply = env.big(prompt, temperature=0.3)
        new_source = extract_file(reply)
        return new_source
    except Exception:
        # If big model fails, return current source unchanged
        return source
