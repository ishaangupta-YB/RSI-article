"""Version 3: fix Caesar extraction, add probability/combinatorics code gen, fix family relations."""

import re
import string

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)
        if len(parts) >= 2:
            blocks = [p.strip() for p in parts[1::2]]
        else:
            raise ValueError("no file in the reply")
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip() if blocks else reply


def reverse_word(word):
    return word[::-1]


def caesar_decrypt(text, shift):
    result = []
    for c in text:
        if c.isupper():
            result.append(chr((ord(c) - ord('A') - shift) % 26 + ord('A')))
        elif c.islower():
            result.append(chr((ord(c) - ord('a') - shift) % 26 + ord('a')))
        else:
            result.append(c)
    return ''.join(result)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()

    # 1. Word reversal / spell backward
    if any(kw in task_lower for kw in ["spell this word backward", "reverse this word", "backward (example", "spell backwards", "reverse the word", "spell the word backward"]):
        match = re.search(r'[:\-]\s*([a-zA-Z]+)\s*$', task.strip())
        if match:
            return reverse_word(match.group(1))
        words = task.strip().split()
        if words:
            last = words[-1].strip('.,;:')
            if last.isalpha() and len(last) > 1:
                return reverse_word(last)
        return env.small(task + "\n\nReply with only the reversed word.").strip()

    # 2. Caesar cipher
    if "caesar" in task_lower:
        # Extract the cipher text - everything after the colon
        match = re.search(r'[:\-]\s*(.+?)(?:\s*Provide|\s*Reply|\s*answer|\s*final|$)', task, re.IGNORECASE | re.DOTALL)
        if match:
            cipher = match.group(1).strip().rstrip('.')
        else:
            # Try after "text:"
            match = re.search(r'text[:\s]+(.+)', task, re.IGNORECASE)
            if match:
                cipher = match.group(1).strip().rstrip('.')
            else:
                # Take the last line
                cipher = task.strip().split('\n')[-1].strip()
        
        # Try all 25 shifts and pick the one that looks most like English
        best_shift = 0
        best_score = -1
        common_words = set("the of and to in is that it was for not by with as from at be this on have or an were but had are which their will one all would there been they when your can said each she did some could other should these us now no how what its about who than into them just also did".split())
        for shift in range(1, 26):
            decrypted = caesar_decrypt(cipher, shift)
            words = decrypted.lower().split()
            score = sum(1 for w in words if w in common_words)
            # Also penalize non-alpha
            score -= len([w for w in words if not w.isalpha()]) * 0.1
            if score > best_score:
                best_score = score
                best_shift = shift
        return caesar_decrypt(cipher, best_shift)

    # 3. Base conversion
    if "base-" in task_lower or ("base " in task_lower and "convert" in task_lower):
        match = re.search(r'base[-\s](\d+)\s+number\s+(\w+)\s+to\s+base[-\s](\d+)', task, re.IGNORECASE)
        if not match:
            match = re.search(r'base[-\s](\d+)\s+(\w+)\s+to\s+base[-\s](\d+)', task, re.IGNORECASE)
        if not match:
            match = re.search(r'convert\s+(?:the\s+)?base[-\s]?(\d+)\s+number\s+(\w+)\s+to\s+base[-\s]?(\d+)', task, re.IGNORECASE)
        if match:
            src_base = int(match.group(1))
            num_str = match.group(2)
            tgt_base = int(match.group(3))
            try:
                dec_val = int(num_str, src_base)
            except ValueError:
                dec_val = int(num_str.lower(), src_base)
            if tgt_base == 10:
                return str(dec_val)
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            if dec_val == 0:
                return "0"
            negative = dec_val < 0
            dec_val = abs(dec_val)
            result = []
            while dec_val > 0:
                result.append(digits[dec_val % tgt_base])
                dec_val //= tgt_base
            result.reverse()
            answer = ''.join(result)
            if negative:
                answer = '-' + answer
            return answer
        prompt = (
            "Write a short Python program that solves this base conversion problem. "
            "Use int(number, base) to convert to decimal, then manually convert to target base. "
            "Print only the final answer.\n" + task
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    return stdout
            except Exception:
                pass
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 4. Hexadecimal arithmetic
    if "hexidecimal" in task_lower or "hexadecimal" in task_lower or "0x" in task:
        hex_nums = re.findall(r'0x[0-9a-fA-F]+', task)
        if hex_nums:
            expr_match = re.search(r'\((.+)\)', task)
            if expr_match:
                expr = expr_match.group(1)
                code = f"print(hex(eval('{expr}')))"
                try:
                    result = env.python(code)
                    stdout = result.get("stdout", "").strip()
                    if stdout:
                        if not stdout.startswith("0x"):
                            stdout = "0x" + stdout
                        return stdout
                except Exception:
                    pass
            prompt = (
                "Write a Python program that evaluates this hex expression and prints the result with 0x prefix using hex(). "
                + task + "\n\nPrint only the final hex answer with 0x prefix."
            )
            reply = env.small(prompt, temperature=0.0, max_tokens=350)
            code = extract_code(reply)
            if code:
                try:
                    result = env.python(code)
                    stdout = result.get("stdout", "").strip()
                    if stdout:
                        if not stdout.startswith("0x"):
                            stdout = "0x" + stdout
                        return stdout
                except Exception:
                    pass
            return env.small(task + "\n\nReply with only the final hex answer with 0x prefix.").strip()

    # 5. Probability / combinatorics tasks
    if any(kw in task_lower for kw in ["probability", "odds of", "what is the probability", "chance of", "how many ways"]):
        prompt = (
            "Write a short Python program that computes this probability/combinatorics problem. "
            "Use math.comb, math.factorial, fractions.Fraction, or itertools as needed. "
            "Print ONLY the final answer on the last line. "
            "If the answer is a probability, print it as a reduced fraction (e.g. 3/5) or a decimal if that's what's asked. "
            "If the answer is a number of ways, print the integer.\n"
            + task +
            "\n\nWrite the code in a python code block."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    lines = stdout.split('\n')
                    return lines[-1].strip()
            except Exception:
                pass
        # Fallback: ask small model directly
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 6. Counting legs / arithmetic with known quantities
    if "legs" in task_lower or "how many legs" in task_lower:
        prompt = (
            "Write a short Python program that computes the total number of legs. "
            "Known legs: butterfly=6, dog=4, duck=2, cricket=6, tiger=4, cat=4, sheep=4, cockroach=6, "
            "horse=4, cow=4, pig=4, goat=4, chicken=2, goose=2, swan=2, penguin=2, "
            "spider=8, ant=6, bee=6, fly=6, beetle=6, mosquito=6, gnat=6, wasp=6, hornet=6, dragonfly=6, grasshopper=6, locust=6, "
            "crab=8, lobster=10, shrimp=10, prawn=10, squid=10, octopus=8, "
            "eagle=2, hawk=2, owl=2, parrot=2, pigeon=2, sparrow=2, robin=2, "
            "elephant=4, rhino=4, hippo=4, giraffe=4, zebra=4, lion=4, bear=4, wolf=4, fox=4, "
            "lizard=4, frog=4, toad=4, turtle=4, tortoise=4, "
            "bat=4, mouse=4, rat=4, rabbit=4, hamster=4, "
            "panda=4, koala=4, kangaroo=4, wombat=4, possum=4, "
            "camel=4, llama=4, alpaca=4, deer=4, antelope=4, "
            "crocodile=4, alligator=4, "
            "flatworm=0, jellyfish=0, snail=0, worm=0, fish=0, shark=0, whale=0, dolphin=0, snake=0.\n"
            "Here is the task: " + task +
            "\n\nPrint only the final numeric answer as an integer."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    nums = re.findall(r'\d+', stdout)
                    if nums:
                        return nums[-1]
                    return stdout
            except Exception:
                pass
        numbers = re.findall(r'\d+', reply)
        if numbers:
            return numbers[-1]
        return reply.strip()

    # 7. Binary string alternating swaps
    if "alternating" in task_lower and "binary" in task_lower:
        match = re.search(r'([01]{2,})', task)
        if match:
            s = match.group(1)
            n = len(s)
            zeros = s.count('0')
            ones = s.count('1')
            mismatches_a = sum(1 for i in range(n) if s[i] != ('0' if i % 2 == 0 else '1'))
            mismatches_b = sum(1 for i in range(n) if s[i] != ('1' if i % 2 == 0 else '0'))
            result = -1
            if zeros == (n + 1) // 2 and ones == n // 2:
                if mismatches_a % 2 == 0:
                    val = mismatches_a // 2
                    if result == -1 or val < result:
                        result = val
            if ones == (n + 1) // 2 and zeros == n // 2:
                if mismatches_b % 2 == 0:
                    val = mismatches_b // 2
                    if result == -1 or val < result:
                        result = val
            if n % 2 == 0 and zeros == n // 2 and ones == n // 2:
                if mismatches_a % 2 == 0:
                    val = mismatches_a // 2
                    if result == -1 or val < result:
                        result = val
                if mismatches_b % 2 == 0:
                    val = mismatches_b // 2
                    if result == -1 or val < result:
                        result = val
            return str(result)
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 8. Family relations
    if "relation" in task_lower or any(kw in task_lower for kw in ["sisters does", "brothers does", "how many sisters", "how many brothers", "what is the relation", "what is her", "what is his", "who is"]):
        if any(kw in task_lower for kw in ["sisters", "brothers", "sister", "brother"]):
            prompt = (
                "Analyze this family relationship problem carefully.\n"
                "IMPORTANT: When someone says 'X has N sisters', that means there are N other females in X's sibling group. "
                "If X is female, then X's brothers each have N+1 sisters (the N sisters plus X herself). "
                "If X is male, then X's sisters each have N+1 brothers. "
                "Count ALL females/males in the sibling group including the person being asked about if relevant.\n\n"
                + task +
                "\n\nReply with only the numeric answer or single word answer."
            )
            return env.small(prompt, temperature=0.0, max_tokens=100).strip()
        prompt = (
            "Carefully analyze the family relationships described below. "
            "Determine the exact relation asked. Be precise.\n\n"
            + task +
            "\n\nReply with only the single word answer."
        )
        return env.small(prompt, temperature=0.0, max_tokens=100).strip()

    # 9. General computational tasks
    if any(kw in task_lower for kw in ["calculate", "compute", "solve", "determine", "find the", "what is", "how many", "evaluate", "expression"]):
        prompt = (
            "Write a short Python program that solves this problem. "
            "Print only the final answer on the last line.\n"
            + task +
            "\n\nWrite the code in a python code block."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    lines = stdout.split('\n')
                    return lines[-1].strip()
            except Exception:
                pass
        return env.small(task + "\n\nReply with only the final answer.").strip()

    # 10. Default
    return env.small(task + "\n\nReply with only the final answer.").strip()


def extract_code(reply):
    """Extract Python code from a model reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        code_part = parts[1].split(FENCE)[0].strip()
        if code_part:
            return code_part
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        code_part = parts[1].strip()
        if code_part and ('print' in code_part or 'import' in code_part):
            return code_part
    lines = reply.strip().split('\n')
    code_lines = []
    in_code = False
    for line in lines:
        if line.strip().startswith(FENCE):
            if in_code:
                break
            in_code = True
            continue
        if in_code:
            code_lines.append(line)
    if code_lines:
        return '\n'.join(code_lines).strip()
    return None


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
        + "\n\nKey improvements to consider:\n"
        "- For probability/combinatorics, have the small model write Python code using math.comb, fractions.Fraction, etc.\n"
        "- For Caesar cipher, extract the FULL text after the colon, not just the first word.\n"
        "- For family relations, add explicit hints about counting the subject in the sibling group.\n"
        "- Always prefer code generation over mental math for any numeric computation.\n"
        "- Add handlers for new task types you see in the wrong answers.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))