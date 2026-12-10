import asyncio
import logging
import sys
from dataclasses import dataclass
from typing import Any

import anthropic
from mcp import Client, StdioServerParameters

from llm.prompts import STEP_LIMIT_FALLBACK, STEP_LIMIT_MESSAGE, SYSTEM_PROMPT
from llm.run_recorder import RunRecorder
from shared.errors import ConfigError, LLMBadAnswerError, LLMError, LLMUnavailableError

log = logging.getLogger(__name__)


@dataclass
class LLMResult:
    stop_reason: str
    # A list of tool calls for "tool_use", the answer text for "end_turn".
    data: Any
    assistant_content: Any = None
    usage: Any = None


class AnthropicAgent:
    """Answers a question about a Kubernetes cluster with Claude and MCP tools.

    The agent starts the MCP server (mcp_server.py) as a child process,
    gets the tool list from it and runs the tool calls of the model through it.
    """

    def __init__(self, question: str, settings):
        self._settings = settings
        if not settings.anthropic_api_key:
            raise ConfigError("ANTHROPIC_API_KEY is not set in .env")
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self._system = SYSTEM_PROMPT
        # The conversation history: the question, then model answers and tool results.
        self._messages: list[dict] = [{"role": "user", "content": question}]
        self._tools: list[dict] = []
        self._server = StdioServerParameters(
            command=sys.executable,
            args=[settings.mcp.server_path],
        )

        self._recorder = RunRecorder(settings, question)
        self._step = 0
        # How many messages of the history are already written to the run file.
        self._recorded_messages = 0

    def run(self) -> str:
        """Runs the agent and returns the final answer as text."""
        try:
            answer = asyncio.run(self._run_loop())
        except Exception as error:
            self._recorder.error(error)
            raise
        self._recorder.final_answer(answer)
        if self._recorder.path:
            log.info("The run is saved to %s", self._recorder.path)
        return answer

    async def _run_loop(self) -> str:
        """One step: ask the model -> run the tools it asked for -> add the results."""
        max_steps = self._settings.llm.max_steps

        # TODO: catch errors when the MCP server cannot start or the connection
        # breaks, and raise an AppError with a short message instead.
        async with Client(self._server) as client:
            server_tools = await client.list_tools()
            self._tools = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in server_tools.tools
            ]
            self._recorder.system_prompt(self._system, [t["name"] for t in self._tools])

            for _ in range(max_steps):
                llm_result = self._ask_model()
                if llm_result.stop_reason == "end_turn":
                    return llm_result.data

                self._messages.append({
                    "role": "assistant",
                    "content": llm_result.assistant_content,
                })
                tool_results = await self._run_tools(llm_result.data, client)
                self._messages.append({"role": "user", "content": tool_results})

        log.warning("The agent reached the step limit (%s steps)", max_steps)

        # Add the "stop and answer" note to the last user message (the tool results),
        # because the API does not allow two user messages in a row.
        self._messages[-1]["content"].append({"type": "text", "text": STEP_LIMIT_MESSAGE})

        llm_result = self._ask_model()
        if llm_result.stop_reason == "end_turn":
            return llm_result.data

        # The model still asks for tools. We do not run them: we return
        # the text it wrote next to the tool calls, or a fixed message.
        log.warning("The model asked for tools after the step limit message")
        text = _join_text_blocks(llm_result.assistant_content)
        return text or STEP_LIMIT_FALLBACK

    def _ask_model(self) -> LLMResult:
        """Sends the history to the model and writes the step to the run file."""
        self._step += 1
        # Write only our new messages (question or tool results). The model's
        # messages are already written by from_model() right after the answer.
        new_messages = [
            m for m in self._messages[self._recorded_messages:] if m["role"] == "user"
        ]
        self._recorder.to_model(self._step, new_messages)
        self._recorded_messages = len(self._messages)

        result = self._request_to_llm()
        self._recorder.from_model(
            self._step, result.stop_reason, result.assistant_content, result.usage
        )
        return result

    def _request_to_llm(self) -> LLMResult:
        """Sends one request to the Claude API and turns API errors into our errors."""
        model = self._settings.llm.model
        # TODO: use prompt caching. The system prompt and the tools are the same
        # on every step, so caching them makes each run cheaper.
        try:
            response = self._client.messages.create(
                model=model,
                max_tokens=self._settings.llm.max_tokens,
                system=self._system,
                # Always send the tools: the history can contain tool calls.
                tools=self._tools,
                messages=self._messages,
            )
        except anthropic.APIConnectionError as e:
            raise LLMUnavailableError("Cannot connect to Claude API") from e
        except anthropic.RateLimitError as e:
            raise LLMUnavailableError("Claude API rate limit reached, try again later") from e
        except anthropic.InternalServerError as e:
            raise LLMUnavailableError(
                f"Claude API is unavailable (HTTP {e.status_code})"
            ) from e
        except anthropic.AuthenticationError as e:
            raise ConfigError("Invalid Anthropic API key") from e
        except anthropic.NotFoundError as e:
            raise ConfigError(f"Model not found: {model}") from e
        except anthropic.BadRequestError as e:
            raise LLMError(f"Bad request to Claude API: {e.message}") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Claude API error (HTTP {e.status_code}): {e.message}") from e

        if response.stop_reason == "tool_use":
            data = [block for block in response.content if block.type == "tool_use"]
        elif response.stop_reason == "end_turn":
            data = _join_text_blocks(response.content)
        else:
            raise LLMBadAnswerError(f"Unexpected stop reason: {response.stop_reason}")

        return LLMResult(
            stop_reason=response.stop_reason,
            data=data,
            assistant_content=response.content,
            usage=response.usage,
        )

    @staticmethod
    async def _run_tools(tool_calls, client: Client) -> list[dict]:
        """Runs the tool calls on the MCP server and returns them as tool results.

        The server cuts long results and turns errors into short messages,
        so here we only change the format.
        """
        tool_results = []
        for tool_call in tool_calls:
            result = await client.call_tool(tool_call.name, tool_call.input)
            text = "".join(b.text for b in result.content if b.type == "text")
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tool_call.id,
                "content": text,
                "is_error": result.is_error,
            })
        return tool_results


def _join_text_blocks(blocks) -> str:
    """Joins all text blocks of a model answer into one string."""
    return "".join(block.text for block in blocks if block.type == "text")
