
"""Version 3: More explicit prompts, better verification, handle common task types."""

FENCE = "`" * 3


def _clean_code(reply):
    """Extract runnable Python from a model reply. Return best candidate or ''."""
    import re
    candidates = []
    # fenced blocks
    for m in re.finditer(FENCE + r"(?:python)?\s*\n(.*?)" + FENCE, reply, re.DOTALL):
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
        best = c
    return best


def _run(code):
    try:
        r = env_global.python(code)
    except Exception:
        return None, ""
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "")
    if err and "Traceback" in err:
        return None, err
    return out, err


def solve(task, env):
    global env_global
    env_global = env

    # Detect task type to give more specific guidance
    task_lower = task.lower()
    
    # Build task-specific hints
    hints = []
    if "reverse" in task_lower and "list" in task_lower:
        hints.append("For reversing a list of words: split by comma, strip spaces, reverse the list, join with ', ' (comma-space). Preserve original capitalization exactly.")
    if "probability" in task_lower or "heads" in task_lower or "coin" in task_lower:
        hints.append("For probability: use math.comb(n, k) * (0.5 ** n) for exactly k heads in n fair coin flips. Print with full precision (no rounding).")
    if "legs" in task_lower or "animals" in task_lower:
        hints.append("For animal legs: define a dictionary with EXACT leg counts: giraffe=4, sheep=4, wasp=6, horse=4, beetle=6, lobster=10, ant=6, spider=8, crab=10, snake=0, fish=0, bird=2, chicken=2, dog=4, cat=4, cow=4, pig=4, elephant=4, zebra=4, deer=4, fox=4, wolf=4, bear=4, lion=4, tiger=4, rabbit=4, hamster=4, mouse=4, rat=4, guinea pig=4, ferret=4, hedgehog=4, bat=0 (flying), eagle=2, hawk=2, owl=2, parrot=2, pigeon=2, dove=2, duck=2, goose=2, swan=2, flamingo=2, penguin=2, ostrich=2, emu=2, kiwi=2, peacock=2, peafowl=2, turkey=2, gull=2, tern=2, pelican=2, heron=2, stork=2, ibis=2, crane=2, bittern=2, rail=2, coot=2, grebe=2, loon=2, cormorant=2, darter=2, albatross=2, petrel=2, shearwater=2, puffin=2, auk=2, murre=2, guillemot=2, razorbill=2, fulmar=2, jaeger=2, skua=2, gannet=2, booby=2, frigatebird=2, tropicbird=2, noddy=2, tern=2, sandpiper=2, plover=2, snipe=2, woodcock=2, quail=2, partridge=2, grouse=2, ptarmigan=2, pheasant=2, partridge=2, quail=2, pigeon=2, dove=2, sparrow=2, finch=2, warbler=2, thrush=2, blackbird=2, starling=2, robin=2, wren=2, tit=2, chickadee=2, nuthatch=2, woodpecker=2, flicker=2, sapsucker=2, kingfisher=2, bee eater=2, roller=2, bee-eater=2, hornbill=2, toucan=2, aracari=2, puffin=2, auk=2, murre=2, guillemot=2, razorbill=2, fulmar=2, jaeger=2, skua=2, gannet=2, booby=2, frigatebird=2, tropicbird=2, noddy=2. Multiply each count by the number of that animal and sum.")
    if "hex" in task_lower or "0x" in task.lower() or "bit" in task_lower:
        hints.append("For hex/bit operations: convert hex to int with int(x, 16), do the operations, convert back with hex(). For right shift >>, use Python's >> operator. For left shift <<, use <<. Print in hex format like 0x... (lowercase, no leading zeros except 0x0).")
    
    hint_text = "\n".join(hints)
    if hint_text:
        hint_text = "\nImportant hints:\n" + hint_text + "\n"

    prompt = (
        "You write Python. Given a task, write a short program using ONLY the standard library "
        "that PRINTS exactly the final answer and nothing else (no explanation, no labels, no units).\n"
        "Rules:\n"
        "- Do ALL computation in code. Never hard-code the answer or guess it.\n"
        "- Use explicit, correct algorithms.\n"
        "- If the task asks for a list, format it exactly as requested.\n"
        "- For word problems, model every number and operation step by step in code.\n"
        "- Print ONLY the answer.\n"
        + hint_text +
        "\nTask:\n" + task + "\n\n"
        "Respond with ONLY the Python code in one 