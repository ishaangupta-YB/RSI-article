
"""Version 2: Better pattern matching, family tree logic, and Python-first computation."""

import re
import string
from math import gcd
from fractions import Fraction

FENCE = "`" * 3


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


def _caesar_decrypt(text, shift):
    result = []
    for c in text:
        if c.isalpha():
            base = ord('A') if c.isupper() else ord('a')
            result.append(chr((ord(c) - base - shift) % 26 + base))
        else:
            result.append(c)
    return ''.join(result)


def _try_caesar(text):
    best = None
    best_score = -1
    for shift in range(1, 26):
        candidate = _caesar_decrypt(text, shift)
        words = re.findall(r'[a-zA-Z]+', candidate)
        common = {"the", "and", "is", "are", "there", "no", "with", "it", "in", "of", "to", "a", "i", "you",
                  "he", "she", "we", "they", "me", "my", "your", "his", "her", "our", "their", "this", "that",
                  "these", "those", "what", "which", "who", "when", "where", "why", "how", "not", "but", "or",
                  "if", "then", "than", "so", "as", "at", "by", "for", "from", "up", "out", "off", "over",
                  "under", "again", "once", "here", "all", "any", "both", "each", "few", "more", "most",
                  "other", "some", "such", "only", "own", "same", "too", "very", "can", "will", "just",
                  "should", "now", "about", "into", "through", "during", "before", "after", "above", "below",
                  "between", "while", "also", "well", "really", "quite", "rather", "still", "yet", "already",
                  "always", "never", "often", "sometimes", "usually", "maybe", "perhaps", "certainly",
                  "definitely", "actually", "indeed", "truly", "honestly", "obviously", "clearly", "simply",
                  "basically", "essentially", "fundamentally", "primarily", "mainly", "chiefly", "largely",
                  "partly", "partially", "wholly", "entirely", "completely", "fully", "thoroughly", "utterly",
                  "totally", "perfectly", "exactly", "precisely", "strictly", "narrowly", "barely", "scarcely",
                  "hardly", "rarely", "seldom", "occasionally", "periodically", "regularly", "frequently",
                  "commonly", "generally", "typically", "normally", "ordinarily", "consistently", "continuously",
                  "constantly", "perpetually", "forever", "merely", "purely", "solely", "exclusively",
                  "evidently", "apparently", "seemingly", "visibly", "plainly", "manifestly", "patently",
                  "audibly", "tangibly", "concretely", "specifically", "particularly", "especially", "notably",
                  "remarkably", "strikingly", "surprisingly", "amazingly", "incredibly", "unbelievably",
                  "extraordinarily", "exceptionally", "unusually", "uncommonly"}
        score = sum(1 for w in words if w.lower() in common)
        if score > best_score:
            best_score = score
            best = candidate
    return best


def _reverse_words(text):
    words = [w.strip() for w in text.split(',') if w.strip()]
    return ', '.join(reversed(words))


def _dice_probability(rolls, target):
    dice = []
    for part in re.findall(r'(\d+)d(\d+)', rolls):
        count, sides = int(part[0]), int(part[1])
        dice.extend([sides] * count)
    n = len(dice)
    if n == 0:
        return "0/1"
    max_sum = sum(dice)
    dp = [0] * (max_sum + 1)
    dp[0] = 1
    for die in dice:
        new_dp = [0] * (max_sum + 1)
        for s in range(len(dp)):
            if dp[s] == 0:
                continue
            for face in range(1, die + 1):
                new_dp[s + face] += dp[s]
        dp = new_dp
    total = sum(dp)
    favorable = sum(dp[s] for s in range(target, max_sum + 1))
    g = gcd(favorable, total)
    return f"{favorable // g}/{total // g}"


def _build_family_tree(task):
    """Build a family tree from the task description."""
    # Returns: parents dict (child -> [parent1, parent2]), spouses dict (person -> spouse), 
    #          gender dict (person -> 'm' or 'f' if known)
    parents = {}  # child -> set of parents
    spouses = {}  # person -> spouse
    gender = {}   # person -> 'm' or 'f'
    
    # Detect gender from names (simple heuristic)
    male_names = {"joseph", "owen", "oliver", "james", "john", "william", "david", "richard", "michael",
                  "robert", "thomas", "charles", "daniel", "paul", "mark", "steven", "andrew", "kenneth",
                  "george", "edward", "brian", "jonathan", "kevin", "gregory", "joshua", "jerry", "terry",
                  "lawrence", "jason", "ryan", "patrick", "derek", "jacob", "william", "alexander", "dennis",
                  "marc", "adam", "nathan", "samuel", "douglas", "henry", "thomas", "fred", "walter", "harold",
                  "raymond", "roger", "jeffrey", "jeremy", "corey", "joshua", "dylan", "tyler", "bryan",
                  "brandon", "chris", "zachary", "austin", "jordan", "ethan", "noah", "liam", "mason",
                  "logan", "jaxon", "benjamin", "elijah", "james", "john", "david", "carter", "owen",
                  "wyatt", "dylan", "jacob", "miles", "joseph", "andrew", "jack", "lucas", "anthony",
                  "amir", "kyle", "gavin", "isaac", "ian", "hunter", "carson", "cooper", "brayden",
                  "joseph", "luis", "christopher", "aaron", "ryan", "nathan", "caleb", "adrian", "tyler",
                  "owen", "joseph", "oliver", "owen"}
    female_names = {"hannah", "willow", "emma", "jennifer", "aria", "sophia", "isabella", "olivia", "ava",
                    "mia", "charlotte", "amelia", "harper", "evelyn", "abigail", "emily", "ella", "sophia",
                    "madison", "chloe", "pennelope", "zoe", "lily", "hazel", "violet", "grace", "ella",
                    "nora", "hazel", "ivy", "ruby", "aria", "luna", "camila", "hailey", "pennelope",
                    "riley", "lily", "aubrey", "luna", "ella", "nora", "hazel", "ivy", "ruby", "aria",
                    "emma", "jennifer", "willow", "hannah", "aria", "sophia", "olivia", "ava", "mia",
                    "charlotte", "amelia", "harper", "evelyn", "abigail", "emily", "ella", "sophia",
                    "madison", "chloe", "pennelope", "zoe", "lily", "hazel", "violet", "grace", "ella",
                    "nora", "hazel", "ivy", "ruby", "aria", "luna", "camila", "hailey", "pennelope",
                    "riley", "lily", "aubrey", "luna", "ella", "nora", "hazel", "ivy", "ruby", "aria",
                    "emma", "jennifer", "willow", "hannah", "aria"}
    
    # Extract all names from the task
    # Names are capitalized words that aren't common English words
    common_words = {"the", "a", "an", "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
                    "do", "does", "did", "will", "would", "could", "should", "may", "might", "shall", "can",
                    "to", "of", "in", "on", "at", "by", "for", "with", "from", "up", "about", "into",
                    "through", "during", "before", "after", "above", "below", "between", "and", "but", "or",
                    "if", "then", "than", "so", "as", "that", "this", "these", "those", "it", "its", "he",
                    "she", "they", "we", "you", "i", "me", "my", "your", "his", "her", "our", "their",
                    "married", "child", "children", "called", "have", "has", "who", "whom", "which", "what",
                    "when", "where", "why", "how", "not", "no", "yes", "please", "solve", "task", "problem",
                    "relationship", "related", "provide", "word", "answer", "reply", "final", "value", "hex",
                    "base", "number", "convert", "spell", "backward", "reverse", "list", "dice", "probability",
                    "odds", "caesar", "cipher", "decrypt", "text", "shift", "key", "message", "plain", "text"}
    
    all_names = set()
    for word in re.findall(r'\b[A-Z][a-z]+\b', task):
        if word.lower() not in common_words:
            all_names.add(word)
    
    # Assign genders
    for name in all_names:
        if name.lower() in male_names:
            gender[name] = 'm'
        elif name.lower() in female_names:
            gender[name] = 'f'
    
    # Parse "X is married to Y"
    for m in re.finditer(r'(\w+) is married to (\w+)', task):
        x, y = m.group(1), m.group(2)
        spouses[x] = y
        spouses[y] = x
    
    # Parse "They have a child called X" or "They have children called X and Y"
    # Need to track who "they" refers to
    # Split task into sentences and track the last mentioned couple
    sentences = re.split(r'(?<=[.!?])\s+', task)
    last_couple = None
    for sent in sentences:
        # Check for marriage in this sentence
        m = re.search(r'(\w+) is married to (\w+)', sent)
        if m:
            last_couple = (m.group(1), m.group(2))
            continue
        # Check for children
        m = re.search(r'They have (?:a child called|children called) (.+)', sent)
        if m and last_couple:
            child_str = m.group(1)
            # Extract child names
            # Could be "X and Y" or just "X"
            child_names = re.findall(r'\b([A-Z][a-z]+)\b', child_str)
            for child in child_names:
                if child not in parents:
                    parents[child] = set()
                parents[child].add(last_couple[0])
                parents[child].add(last_couple[1])
    
    return parents, spouses, gender, all_names


def _get_relationship(task, parents, spouses, gender):
    """Determine relationship between two people."""
    m = re.search(r'How is (\w+) related to (\w+)\?', task)
    if not m:
        return ""
    x, y = m.group(1), m.group(2)
    
    # If x is spouse of y
    if spouses.get(x) == y:
        if gender.get(x) == 'm':
            return "husband"
        elif gender.get(x) == 'f':
            return "wife"
        return "spouse"
    
    # Check if they are siblings (share a parent)
    x_parents = parents.get(x, set())
    y_parents = parents.get(y, set())
    if x_parents and y_parents and x_parents & y_parents:
        if gender.get(x) == 'm':
            return "brother"
        elif gender.get(x) == 'f':
            return "sister"
        return "sibling"
    
    # Check if x is parent of y
    if y in parents.get(x, set()) or x in parents.get(y, set()):
        # x is parent of y
        if gender.get(x) == 'm':
            return "father"
        elif gender.get(x) == 'f':
            return "mother"
        return "parent"
    
    # Check if y is parent of x
    if x in parents.get(y, set()):
        if gender.get(y) == 'm':
            return "son" if gender.get(x) == 'm' else "daughter"
        elif gender.get(y) == 'f':
            return "son" if gender.get(x) == 'm' else "daughter"
        return "child"
    
    # Check for grandparent/grandchild
    # x is grandparent of y if x is parent of y's parent
    for yp in y_parents:
        if x in parents.get(yp, set()):
            if gender.get(x) == 'm':
                return "grandfather"
            elif gender.get(x) == 'f':
                return "grandmother"
            return "grandparent"
    
    # y is grandparent of x
    for xp in x_parents:
        if y in parents.get(xp, set()):
            if gender.get(y) == 'm':
                return "grandfather"
            elif gender.get(y) == 'f':
                return "grandmother"
            return "grandparent"
    
    # Check for uncle/aunt
    # x is sibling of y's parent
    for yp in y_parents:
        if yp in parents and x in parents:
            # Check if x and yp are siblings
            if parents.get(x, set()) & parents.get(yp, set()):
                if gender.get(x) == 'm':
                    return "uncle"
                elif gender.get(x) == 'f':
                    return "aunt"
    
    # Check for nephew/niece
    # y is sibling of x's parent
    for xp in x_parents:
        if xp in parents and y in parents:
            if parents.get(x, set()) & parents.get(y, set()):
                if gender.get(y) == 'm':
                    return "nephew"
                elif gender.get(y) == 'f':
                    return "niece"
    
    return "unknown"


def _hex_operation(task):
    """Try to evaluate hex/bit operations using Python."""
    # Extract the expression
    m = re.search(r'\((.+?)\)', task)
    if m:
        expr = m.group(1).strip()
        # Replace hex literals and evaluate
        try:
            result = eval(expr)
            if result < 0:
                return f"-0x{abs(result):x}"
            return f"0x{result:x}"
        except:
            pass
    return None


def _base_conversion(task):
    """Try to do base conversion."""
    m = re.search(r'base-(\d+) number (\S+) to base-(\d+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'base\s*(\d+)\s*number\s*(\S+)\s*to\s*base\s*(\d+)', task, re.IGNORECASE)
    if m:
        src_base = int(m.group(1))
        num_str = m.group(2)
        dst_base = int(m.group(3))
        try:
            # Convert to base 10
            val = int(num_str, src_base)
            # Convert to target base
            if dst_base == 10:
                return str(val)
            digits = []
            if val == 0:
                return "0"
            negative = val < 0
            val = abs(val)
            while val > 0:
                digits.append(val % dst_base)
                val //= dst_base
            result = ''
            for d in reversed(digits):
                if d < 10:
                    result += str(d)
                else:
                    result += chr(ord('a') + d - 10)
            if negative:
                result = '-' + result
            return result
        except:
            pass
    return None


def _spell_backward(task):
    """Try to extract a word and reverse it."""
    m = re.search(r'Spell this word backward.*?:\s*(\S+)', task, re.IGNORECASE)
    if not m:
        m = re.search(r'reverse.*?:\s*(\S+)', task, re.IGNORECASE)
    if m:
        word = m.group(1).strip().rstrip('.,!')
        return word[::-1]
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    task_lower = task.lower()
    
    # 1. Caesar cipher
    if "caesar" in task_lower or "decrypt" in task_lower or "cipher" in task_lower:
        m = re.search(r'[:"“]([A-Z\s]+)[."”]?', task)
        if not m:
            m = re.search(r'(?:cipher text|encrypted text|message)[:\s]*([A-Z\s]+)', task, re.IGNORECASE)
        if m:
            cipher_text = m.group(1).strip().rstrip('.')
            return _try_caesar(cipher_text)
        return env.small(task + "\n\nDecrypt this Caesar cipher. Reply with only the decrypted text, nothing else.")
    
    # 2. Reverse words list
    if "reverse" in task_lower and "list of words" in task_lower:
        m = re.search(r'reverse this list of words:\s*(.+?)(?:\n|$)', task, re.IGNORECASE)
        if m:
            words_str = m.group(1).strip()
            return _reverse_words(words_str)
    
    # 3. Dice probability
    if "dice" in task_lower or "odds" in task_lower or "probability" in task_lower:
        m = re.search(r'(\d+d\d+(?:,\s*\d+d\d+)*)', task)
        if m:
            rolls = m.group(1)
            m2 = re.search(r'(\d+)\s*or\s*higher', task, re.IGNORECASE)
            if m2:
                target = int(m2.group(1))
                return _dice_probability(rolls, target)
    
    # 4. Relationship / family tree
    if "related" in task_lower or "relationship" in task_lower:
        parents, spouses, gender, all_names = _build_family_tree(task)
        rel = _get_relationship(task, parents, spouses, gender)
        if rel and rel != "unknown":
            return rel
        # Fallback: ask small model
        return env.small(task + "\n\nWhat is the relationship? Reply with one word only.")
    
    # 5. Hex/bit operations
    if "0x" in task or "hex" in task_lower or "bit" in task_lower:
        result = _hex_operation(task)
        if result:
            return result
        # Try Python eval
        m = re.search(r'\((.+?)\)', task)
        if m:
            expr = m.group(1).strip()
            try:
                code = f"result = {expr}\nif result < 0:\n    print(f'-0x{abs(result):x}')\nelse:\n    print(f'0x{result:x}')"
                res = env.python(code)
                stdout = res.get("stdout", "").strip()
                if stdout:
                    return stdout
            except:
                pass
    
    # 6. Base conversion
    if "base" in task_lower and ("convert" in task_lower or "number" in task_lower):
        result = _base_conversion(task)
        if result:
            return result
        # Try with Python
        m = re.search(r'base-(\d+) number (\S+) to base-(\d+)', task, re.IGNORECASE)
        if m:
            src_base = int(m.group(1))
            num_str = m.group(2)
            dst_base = int(m.group(3))
            code = f"val = int('{num_str}', {src_base})\nif {dst_base} == 10:\n    print(val)\nelse:\n    digits = []\n    if val == 0:\n        print('0')\n    else:\n        neg = val < 0\n        val = abs(val)\n        while val > 0:\n            digits.append(val % {dst_base})\n            val //= {dst_base}\n        r = ''\n        for d in reversed(digits):\n            if d < 10: r += str(d)\n            else: r += chr(ord('a')+d-10)\n        if neg: r = '-' + r\n        print(r)"
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            if stdout:
                return stdout
    
    # 7. Spell backward
    if "spell" in task_lower and "backward" in task_lower:
        result = _spell_backward(task)
        if result:
            return result
        # Try to extract word
        m = re.search(r':\s*(\w+)', task)
        if m:
            return m.group(1)[::-1]
    
    # 8. Simple arithmetic - use Python
    if any(op in task for op in ['+', '-', '*', '/', '<<', '>>', '&', '|', '^']):
        # Try to find an expression
        m = re.search(r'\(([^()]+)\)', task)
        if m:
            expr = m.group(1).strip()
            try:
                code = f"print({expr})"
                res = env.python(code)
                stdout = res.get("stdout", "").strip()
                if stdout:
                    return stdout
            except:
                pass
    
    # 9. General: use small model, then try to extract a clean answer
    prompt = task + "\n\nSolve this. If computation is needed, write a short Python program in a ```python block. Reply with only the final answer on the last line."
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Check if the reply contains a Python block
    if "```" in reply:
        code_match = re.search(r'```(?:python)?\s*(.*?)```', reply, re.DOTALL)
        if code_match:
            code = code_match.group(1).strip()
            try:
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    return stdout
            except:
                pass
    
    # Extract the last meaningful line
    lines = [l.strip() for l in reply.strip().split('\n') if l.strip()]
    if lines:
        last = lines[-1]
        last = re.sub(r'^(final answer|answer|result|output|the answer is)[:\s]*', '', last, flags=re.IGNORECASE)
        last = last.strip().strip('"\'')
        return last
    
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    error_types = []
    for r in wrong:
        task_lower = r["task"].lower()
        if "caesar" in task_lower or "decrypt" in task_lower:
            error_types.append("Caesar cipher")
        elif "reverse" in task_lower and "words" in task_lower:
            error_types.append("Word reversal")
        elif "dice" in task_lower or "probability" in task_lower:
            error_types.append("Dice probability")
        elif "related" in task_lower or "relationship" in task_lower:
            error_types.append("Relationship")
        elif "0x" in task_lower or "hex" in task_lower or "bit" in task_lower:
            error_types.append("Hex/bit ops")
        elif "base" in task_lower and "convert" in task_lower:
            error_types.append("Base conversion")
        elif "spell" in task_lower and "backward" in task_lower:
            error_types.append("Spell backward")
        else:
            error_types.append("General")
    
    error_summary = ", ".join(set(error_types)) if error_types else "General"
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on NEW kinds of tasks, so improve the general method.\n"
        "Key principles:\n"
        "- For any task with arithmetic, hex, base conversion, bit ops: ALWAYS use env.python() to compute, don't trust the small model.\n"
        "- For string manipulation (reverse, spell backward): do it directly in Python, don't ask the small model.\n"
        "- For family relationships: build a proper family tree with parents/spouses/gender and compute the relationship.\n"
        "- For Caesar cipher: try all 25 shifts, pick the one with most common English words.\n"
        "- The small model is unreliable at arithmetic and spelling. Use it only for tasks that truly require language understanding.\n"
        "- When using the small model, ask it to write Python code if computation is needed, then execute that code.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\n"
        + "ERROR TYPES: " + error_summary + "\n\n"
        + "SOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
