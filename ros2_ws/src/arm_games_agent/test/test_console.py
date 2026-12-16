import io
import threading

from arm_games_agent.console import ASK_MOVE, ASK_NEW, ASK_RETRY, Console, Interrupt


def make(lines="", **kw):
    said = []
    interrupt = Interrupt()
    return Console(interrupt, stream=io.StringIO(lines), write=said.append, **kw), interrupt, said


def ask(console, prompt):
    """Start read_line in the background; returns (thread, answers)."""
    answers = []
    thread = threading.Thread(target=lambda: answers.append(console.read_line(prompt)), daemon=True)
    thread.start()
    while console.asking is None:
        pass
    return thread, answers


def test_typed_lines_are_answers_when_nobody_is_moving():
    console, interrupt, said = make("e4\nreset\n")
    console.pump()
    assert [console.read_line(ASK_MOVE), console.read_line(ASK_MOVE)] == ["e4", "reset"]
    assert said == [ASK_MOVE, ASK_MOVE] and not interrupt.reset


def test_typed_reset_and_quit_interrupt_a_running_turn():
    console, interrupt, said = make("reset\nnonsense\nquit\n")
    interrupt.active = True
    console.pump()
    assert interrupt.reset and interrupt.quit
    assert any("reset" in s and "quit" in s for s in said)      # nonsense gets a hint


def test_end_of_typed_input_means_quit_unless_the_page_is_in_charge():
    console, _, _ = make("")
    console.pump()
    assert console.read_line("> ") == "quit"
    console, interrupt, _ = make("", end_means_quit=False)
    interrupt.active = True
    console.pump()
    assert not interrupt.quit


def test_an_offer_answers_the_open_question_once():
    console, _, _ = make()
    thread, answers = ask(console, ASK_MOVE)
    assert console.asking == "move"
    assert console.offer("e2e4", to="move") is True
    assert console.offer("d2d4", to="move") is False            # a double click does not queue a second move
    thread.join(2)
    assert answers == ["e2e4"] and console.asking is None


def test_an_offer_must_fit_the_question():
    console, _, _ = make()
    assert console.offer("e2e4", to="move") is False            # nobody asked
    thread, answers = ask(console, ASK_RETRY)
    assert console.offer("e2e4", to="move") is False
    assert console.offer("reset") is False                      # the choice here is retry or quit
    assert console.offer("retry", to="retry") is True
    thread.join(2)
    assert answers == ["retry"]
    _, _ = ask(console, ASK_NEW)
    assert console.asking == "new"


def test_offers_while_claude_moves_only_interrupt():
    console, interrupt, _ = make()
    interrupt.active = True
    assert console.offer("e2e4", to="move") is False and console.offer("reset") is True
    assert interrupt.reset and not interrupt.quit
    assert console.offer("quit") is True and interrupt.quit
