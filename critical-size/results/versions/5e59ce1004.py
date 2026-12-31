"""
Version 3. Advanced Agent with Task-Specific Routing, Robust Extraction, and Self-Correction.
Improvements:
1. Task Classification: Distinguishes between algorithmic/math (Python) and linguistic/logic (CoT).
2. Robust Extraction: Improved regex for code and answer patterns.
3. Multi-Step Verification: Small model verifies its own answers and code outputs.
4. Improved Python Prompting: Explicit instructions for edge cases (hex, base conversion, etc.).
"""