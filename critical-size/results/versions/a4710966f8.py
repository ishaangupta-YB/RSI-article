" in reply:
        parts = reply.split("```python")
        if len(parts) > 1:
            # Take everything between the first ```python and the last ```
            content = parts[1]
            for i in range(len(parts)-1, 0, -1):
                if "```" in parts[i]:
                    content = content.split("