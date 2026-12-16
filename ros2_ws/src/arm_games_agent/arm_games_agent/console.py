"""Where the owner's answers come from: the keyboard, or the web page.

The game asks a question with read_line. While Claude is moving nothing is asked,
and only reset and quit get through, as interrupts.
"""
import queue
import sys
import threading
from dataclasses import dataclass

ASK_MOVE = "Your move. Play it on the page."
ASK_RETRY = "Claude stopped. Choose on the page: try again, or end the game."
ASK_NEW = "Game over. Start a new one on the page, or press Ctrl-C here to close."
ASK_SCRAMBLE = "Choose a scramble on the page."
QUESTIONS = {ASK_MOVE: "move", ASK_SCRAMBLE: "scramble", ASK_RETRY: "retry", ASK_NEW: "new"}
POLL_S = 0.5                    # so Ctrl-C is noticed while waiting


@dataclass
class Interrupt:
    active: bool = False        # True while Claude's turn is running
    reset: bool = False
    quit: bool = False


class Console:
    def __init__(self, interrupt: Interrupt, *, stream=None, write=print, end_means_quit: bool = True):
        self._interrupt, self._stream, self._write = interrupt, stream or sys.stdin, write
        self._end_means_quit = end_means_quit
        self._lines = queue.Queue()
        self._lock = threading.Lock()
        self._asking: str | None = None

    @property
    def asking(self) -> str | None:
        """What the game is waiting for: "move", "retry", "new", or None."""
        return self._asking

    def start(self) -> None:
        threading.Thread(target=self.pump, daemon=True).start()

    def pump(self) -> None:
        """Feed typed lines in until the input ends."""
        for line in self._stream:
            word = line.strip()
            if not self._interrupt.active:
                self._lines.put(word)
            elif not self._interrupt_with(word.lower()) and word:
                self._write("Claude is moving. Type reset or quit to interrupt.")
        if self._end_means_quit:
            self._interrupt.quit = self._interrupt.quit or self._interrupt.active
            self._lines.put("quit")

    def offer(self, word: str, to: str | None = None) -> bool:
        """An answer from the page. Taken only if it fits what is being asked right now."""
        if self._interrupt.active:
            return to is None and self._interrupt_with(word)
        with self._lock:
            fits = self._asking is not None and to in (None, self._asking)
            if not fits or (word == "reset" and self._asking != "move"):
                return False
            self._asking = None                 # one answer per question, even after a double click
            self._lines.put(word)
            return True

    def read_line(self, prompt: str) -> str:
        self._write(prompt)
        with self._lock:
            self._asking = QUESTIONS.get(prompt)
        try:
            while True:
                try:
                    return self._lines.get(timeout=POLL_S)
                except queue.Empty:
                    continue
        finally:
            self._asking = None

    def _interrupt_with(self, word: str) -> bool:
        if word == "reset":
            self._interrupt.reset = True
            self._write("Will reset at the next action.")
        elif word == "quit":
            self._interrupt.quit = True
            self._write("Will stop at the next action.")
        else:
            return False
        return True
