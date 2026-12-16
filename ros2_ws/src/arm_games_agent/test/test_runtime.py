import signal
import subprocess
import sys
import time

import pytest

PROGRAM = """
import sys, time
from arm_games_agent.console import Console, Interrupt, ASK_MOVE
from arm_games_agent.runtime import start_node
start_node("closing_test")
print("ready", flush=True)
try:
    Console(Interrupt(), end_means_quit=False).read_line(ASK_MOVE)
except KeyboardInterrupt:
    print("closed by the keyboard", flush=True)
"""


@pytest.mark.parametrize("how", [signal.SIGINT, signal.SIGTERM])
def test_the_program_closes_when_told_to(how):
    program = subprocess.Popen([sys.executable, "-c", PROGRAM], stdout=subprocess.PIPE, text=True)
    try:
        assert program.stdout.readline() == "ready\n"
        time.sleep(0.5)
        program.send_signal(how)
        program.wait(timeout=5)
        if how == signal.SIGINT:
            assert "closed by the keyboard" in program.stdout.read()
    finally:
        program.kill()


def test_a_dropped_network_is_noticed_quickly(monkeypatch):
    """A long answer may take minutes, but opening the connection may not."""
    from arm_games_agent.runtime import claude_client
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    client = claude_client()
    assert client.timeout.connect <= 10 and client.timeout.read >= 200 and client.max_retries >= 2
