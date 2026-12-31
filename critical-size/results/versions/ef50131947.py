 ... ``` blocks
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        for p in parts[1:]:
            code = p.split(FENCE)[0].strip()
            try:
                compile(code, "code", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    # Try any 