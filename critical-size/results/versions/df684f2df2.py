
source = (
    "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
    "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
    "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
    + env.doc
    + "\n\nYOUR CURRENT FILE:\n" + source
    + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
    + "\n\nReply with the complete new file in one " + FENCE + "python code block."
)
