"""Lo que se le manda a Gemini. No sale a la red."""

import pytest
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from telemetry_agent.llm import GeminiLLM
from telemetry_agent.models import ToolSynthesis


class Plain(BaseModel):
    x: int = 0


@pytest.mark.parametrize("schema,level", [(ToolSynthesis, "MEDIUM"), (Plain, None)])
def test_only_the_step_that_writes_the_answer_reasons(monkeypatch, schema, level):
    sent = []

    def generate(self, messages, *args, **kwargs):
        # El pedido ya armado: un campo mal escrito no da error, se ignora.
        sent.append(self._prepare_request(messages, **kwargs)["config"].thinking_config)
        raise RuntimeError("hasta aca")

    monkeypatch.setattr(ChatGoogleGenerativeAI, "_generate", generate)
    llm = object.__new__(GeminiLLM)
    llm._chat = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", google_api_key="falsa")
    with pytest.raises(RuntimeError, match="hasta aca"):
        llm.structured("s", "u", schema)
    assert (sent[0].thinking_level.name if sent[0] else None) == level
