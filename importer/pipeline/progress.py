"""
Status lines: what `process` is doing right now, for the app to show.

With `--status-lines`, every stage and every file it starts on prints one line

    @@status {"stage": "upload", "label": "Uploading", "n": 3, "of": 8,
              "file": "nikon-f4-parts.pdf", "step": "compressing",
              "text": "Uploading 3 of 8: nikon-f4-parts.pdf — compressing"}

to stdout, between the normal report lines. The app's job runner (library_app/
jobs.py) picks them out with parse() and shows the latest; everything else is the
log. Without the flag nothing is printed, so the terminal report stays readable.
"""

import json

PREFIX = "@@status "


class Progress:
    def __init__(self, enabled: bool = False):
        self.enabled = enabled
        self.current = {"stage": "", "label": "", "n": 0, "of": 0, "file": "", "step": "",
                        "next": ""}

    def stage(self, stage: str, label: str, total: int = 0):
        """A stage begins. `total` is how many files it will work through."""
        self._emit(stage=stage, label=label, n=0, of=total, file="", step="", next="")

    def item(self, n: int, file: str, step: str = ""):
        """Starting on file `n` (1-based) of the current stage."""
        self._emit(n=n, file=file, step=step, next="")

    def step(self, step: str):
        """A slow file has moved on to its next step (compressing → uploading)."""
        self._emit(step=step)

    def ahead(self, text: str, emit: bool = True):
        """What's happening in the background to the file after this one
        ("compressing next: y.pdf"), or "" once it's done. With `emit` False it
        only changes what the next line will say."""
        if emit:
            self._emit(next=text)
        else:
            self.current["next"] = text

    def _emit(self, **fields):
        self.current.update(fields)
        if self.enabled:
            print(PREFIX + json.dumps({**self.current, "text": describe(self.current)},
                                      ensure_ascii=False), flush=True)


def describe(status: dict) -> str:
    """'Uploading 3 of 8: x.pdf — compressing', or just the label between files.
    While the next file is prepared in the background, that follows:
    'Uploading 3 of 8: x.pdf — uploading · compressing next: y.pdf'."""
    text = status.get("label") or status.get("stage") or ""
    if status.get("n"):
        text += f" {status['n']} of {status['of']}" if status.get("of") else f" {status['n']}"
    if status.get("file"):
        text += f": {status['file']}"
    if status.get("step"):
        text += f" — {status['step']}"
    if status.get("next"):
        text += f" · {status['next']}"
    return text


def parse(line: str):
    """The status dict a line carries, or None for an ordinary log line."""
    if not line.startswith(PREFIX):
        return None
    try:
        data = json.loads(line[len(PREFIX):])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None
