
"""Version 5. Enhanced solve() with robust regex cleaning, improved Python-first strategy, and multi-step verification."""

import re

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

def solve(task, env):
    """
    A multi-stage solver that prioritizes Python execution for math/logic/counting
    and uses strict regex-based cleaning to handle conversational noise.
    """

    def run_python(code):
        """Executes code and returns stdout and stderr."""
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        code = code.strip()
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    def clean_answer(text):
        """
        Cleans the model output to extract a likely answer using aggressive regex.
        """
        # 1. Remove conversational prefixes/suffixes
        text = text.strip()
        
        # Remove common phrases like "The answer is 5" -> "5"
        text = re.sub(r'^(?i)(the answer is|result is|so, the answer is|it is|total number of|the result is|the probability is|the minimum number of swaps is|the answer is:)\s*', '', text)
        
        # Remove common units if they appear at the end (e.g., "134 minutes" -> "134")
        # But be careful not to strip valid parts of a string answer.
        # We only do this if the remaining part looks like a number.
        
        # 2. Look for explicit markers
        for marker in ["ANSWER:", "Result:", "Final Answer:", "Output:", "Decrypted text:"]:
            if marker in text:
                text = text.split(marker)[-1].strip()
                break

        # 3. Handle common noise like "bits", "minutes", "swaps" at the very end
        # If the text is "16 bits", we want "16".
        # We use a regex that looks for a number followed by common unit words.
        text = re.sub(r'(\d+(?:\.\d+)?|0x[0-9a-fA-F]+)\s+(minutes|bits|swaps|legs|friends|people|years|days|hours)\.?$', r'\1', text, flags=re.IGNORECASE)

        # 4. Final polish
        text = text.strip().rstrip('.').strip('"').strip("'").strip()
        return text

    def extract_last_numeric(text):
        """Fallback: if the model prints a sentence, try to find the last number/fraction/hex."""
        # Find hex
        hex_match = re.findall(r'0x[0-9a-fA-F]+', text)
        if hex_match: return hex_match[-1]
        # Find fraction
        frac_match = re.findall(r'\d+/\d+', text)
        if frac_match: return frac_match[-1]
        # Find decimal
        dec_match = re.findall(r'\d+\.\d+', text)
        if dec_match: return dec_match[-1]
        # Find integer
        int_match = re.findall(r'\d+', text)
        if int_match: return int_match[-1]
        return None

    # --- Stage 1: Python-First (Highest priority for math, logic, counting, hex, binary) ---
    # We refine the prompt to be extremely explicit about the output format.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. \n"
        "IMPORTANT RULES:\n"
        "1. Use the 'math' or 'collections' or 'itertools' modules if needed.\n"
        "2. If the task involves probability, use exact fractions or decimals as requested.\n"
        "3. If the task involves hex, print the result with '0x' prefix.\n"
        "4. If the task involves a list, print the items exactly as requested (e.g., 'a, b, c').\n"
        "5. The VERY LAST line of your output MUST be ONLY the final answer.\n"
        "6. Do not print any explanations, labels, or units. Just the value.\n"
        "Example: if the answer is 201, print: 201\n"
        "Example: if the answer is 'man, identify, and, most', print: man, identify, and, most\n"
    )
    
    script_resp = env.small(python_prompt, temperature=0.0)
    stdout, stderr = run_python(script_resp)
    
    if stderr == "" and stdout:
        lines = [l.strip() for l in stdout.splitlines() if l.strip()]
        if lines:
            candidate = lines[-1]
            # If the candidate is a sentence, try to clean it or extract number
            if len(candidate.split()) > 1 and not any(c in candidate for c in ",/"):
                cleaned = clean_answer(candidate)
                # If cleaning didn't reduce it to a single token/simple value, try numeric extraction
                if len(cleaned.split()) > 1:
                    num = extract_last_numeric(candidate)
                    if num: candidate = num
                    else: candidate = cleaned
                else:
                    candidate = cleaned
            return candidate

    # --- Stage 2: Reasoning + Extraction (For linguistics, decryption, relationships) ---
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "After your reasoning, write 'ANSWER: <answer>' where <answer> is the final result. "
        "Be extremely careful with the exact format. If the task asks for a single word, provide ONLY that word. "
        "If it asks for a comma-separated list, provide it exactly. If it asks for a fraction, use 'a/b'."
    )
    
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_resp:
        ans = reasoning_resp.split("ANSWER:")[-1].strip()
        ans = ans.rstrip('.').strip('"').strip("'")
        # Check if it's a single word/value or a sentence
        if len(ans.split()) > 1 and not any(c in ans for c in ",/"):
             # If it's a sentence, check if we can extract a single word or number
             # This is risky, so we only do it if it looks like "The answer is X"
             cleaned = clean_answer(ans)
             if len(cleaned.split()) <= 3: # Likely a valid short answer
                 return cleaned
        return ans

    # --- Stage 3: Fallback ---
    fallback_resp = env.small(f"Task: {task}\nProvide ONLY the final answer, nothing else.", temperature=0.0)
    return clean_answer(fallback_resp)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failures. Common failure modes:\n"
        "1. The small model outputted extra text (e.g., '134 minutes' instead of '134').\n"
        "2. The small model failed at math/logic (e.g., probability or complex counting).\n"
        "3. The small model failed at formatting (e.g., missing 0x in hex, or comma-separated list spacing).\n"
        "4. The small model provided conversational answers instead of the specific requested type.\n\n"
        "Improve the 'solve' logic. Strategies to consider:\n"
        "- Use Python for almost everything involving numbers, math, counting, hex, or binary.\n"
        "- Use regex in 'clean_answer' to strip units (minutes, bits, etc.) and common prefixes.\n"
        "- Implement a 'extract_last_numeric' helper to grab numbers/fractions/hex from messy strings.\n"
        "- In the Python prompt, be extremely strict: 'The VERY LAST line of your output MUST be ONLY the final answer'.\n"
        "- In Stage 2, emphasize that if a single word is requested, ONLY that word should be provided.\n"
        "\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
