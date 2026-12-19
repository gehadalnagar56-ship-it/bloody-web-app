"""The assistant part: the Arabic helper panel.

Owner: whoever takes this folder. It owns

    assistant/routes.py     POST /api/assistant/ask
    assistant/brain.py      the rules that turn a question into an answer
    assistant/static/js/    the panel the other pages include

The other parts do not import anything from here. A page only adds

    <script src="/static/assistant/js/assistant.js"></script>

and the panel builds itself. ``assistant/brain.py::answer`` is the one function
to replace if the answers should come from a language model later.
"""
from assistant.routes import bp

__all__ = ["bp"]
