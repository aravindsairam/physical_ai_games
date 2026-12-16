"""A scripted stand-in for anthropic.Anthropic()."""
import copy
from types import SimpleNamespace

PNG = b"\x89PNG fake"


def usage(input_tokens=100, output_tokens=10, cache_read=0, cache_write=0):
    return SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                           cache_read_input_tokens=cache_read, cache_creation_input_tokens=cache_write)


def tool_use(id, name, input):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def text(t):
    return SimpleNamespace(type="text", text=t)


def response(blocks, stop_reason, usage_=None, model="claude-opus-5-5"):
    return SimpleNamespace(content=blocks, stop_reason=stop_reason, usage=usage_ or usage(), model=model)


class FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
