 code block."
    )

    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)

    # First run
    stdout, stderr, ok = run_code(code, env)
    if ok and looks_suspicious(stdout, task_type):
        # Re-prompt with feedback about the suspicious output
        prompt2 = (
            "You are a Python programming assistant. Your previous program gave a wrong or suspicious output. "
            "Here is the task and the wrong output. Write a CORRECTED short Python program that prints ONLY the final answer.\n"
            + hint + "\n"
            "Previous (wrong) output: " + repr(stdout) + "\n"
            "Re-check your logic carefully. Use only the standard library.\n\n"
            "Task:\n" + task + "\n\n"
            "Write the corrected Python program in a 