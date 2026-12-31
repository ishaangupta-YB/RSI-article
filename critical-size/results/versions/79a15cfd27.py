 ... ``` blocks
    import re
    # Find all code blocks
    blocks = re.findall(r'```(?:python)?\s*\n(.*?)```', reply, re.DOTALL)
    if not blocks:
        # Try without newline after tag
        blocks = re.findall(r'```(?:python)?\s*(.*?)```', reply, re.DOTALL)
    
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        try:
            compile(block, "code", "exec")
            return block
        except (SyntaxError, ValueError):
            continue
    
    # No valid code block found - try to find any python-looking lines
    lines = reply.strip().split("\n")
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if "```" in stripped:
            in_code = not in_code
            continue
        if in_code:
            code_lines.append(line)
        elif any(kw in stripped for kw in ["import ", "def ", "print(", "= ", "for ", "while ", "if ", "return "]) or (stripped and stripped[0].isdigit()):
            code_lines.append(line)
    
    if code_lines:
        candidate = "\n".join(code_lines)
        try:
            compile(candidate, "code", "exec")
            return candidate
        except (SyntaxError, ValueError):
            pass
    
    return None


def extract_file(reply):
    """Find the complete agent file in a reply for improve()."""
    parts = reply.split(FENCE + "python")
    if len(parts) >= 2:
        # Get everything after the first 