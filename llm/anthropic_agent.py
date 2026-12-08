import logging
import anthropic
from llm.promts import SYSTEM_PROMPT, STEP_LIMIT_MESSAGE, STEP_LIMIT_FALLBACK
from llm.run_recorder import RunRecorder
from shared.errors import ConfigError, LLMError, LLMUnavailable
from dataclasses import dataclass
from typing import Any
import asyncio
import sys
from mcp import Client, StdioServerParameters

# Python's standard logger for THIS file. It writes messages for the developer.
# We call it "log", not "logger", so it is not mixed up with tools.logger
# (tools.logger reads Kubernetes logs - that is a different thing).
log = logging.getLogger(__name__)


@dataclass
class LLMResult:
    stop_reason: str
    data: Any
    assistant_content: Any = None
    usage: Any = None          # how many tokens the request used (response.usage)


class AnthropicAgent():


    def __init__(self, question: str, settings):
        """
        question: the user's question as plain text,
                  for example "Why does backend crash in production?".
        """
        self._settings = settings
        # The key comes from .env (ANTHROPIC_API_KEY), see config.py.
        if not settings.anthropic_api_key:
            raise ConfigError("ANTHROPIC_API_KEY is not set in .env")
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        # Instructions for the model (see llm/promts.py).
        self._system = SYSTEM_PROMPT
        # The conversation history. It starts with the user's question
        # and then grows: model answers and tool results are appended to it.
        self._message = self._build_first_message(question)

        # Saves this run into a file in agent_runs/ (if save_agent_runs is True).
        self._recorder = RunRecorder(settings, question)
        self._step = 0
        self._recorded_messages = 0
        self._server = StdioServerParameters(
            command=sys.executable,
            args=[self._settings.mcp.server_path],
        )
        self._tools: list[dict] = []

    @staticmethod
    def _build_first_message(question: str) -> list[dict]:
        """
        Turns the user's question (plain text) into the format the API needs.

        The API does not accept plain text in "messages". It needs a LIST
        of messages, and every message says WHO speaks (role) and WHAT (content).

        Example:
            "Why does backend crash?"
        becomes:
            [{"role": "user", "content": "Why does backend crash?"}]
        """
        return [{"role": "user", "content": question}]


    def request_to_LLM(self,
                   model: str = "claude-haiku-5-5",
                   max_tokens: int = 1024,
                   system: str | list[dict] | None = None,
                   tools: list[dict] | None = None,
                   tool_choice: dict | None = None,
                   output_config: dict | None = None,
                   thinking: dict | None = None,
                   stop_sequences: list[str] | None = None,
                   metadata: dict | None = None,
                   service_tier: str | None = None,
                   cache_control: dict | None = None) -> LLMResult:
        
        """Send one request to the model.
        system / tools / thinking ...: passed to the API as is, only if set.
        output_py_model: Pydantic model; the answer is parsed into it (response.parsed).
        """

          # from ANTHROPIC_API_KEY in .env

        # required parameters
        params = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": self._message,
        }

        # optional parameters
        optional = {
            "system": system,
            "tools": tools,
            "tool_choice": tool_choice,
            "output_config": output_config,
            "thinking": thinking,
            "stop_sequences": stop_sequences,
            "metadata": metadata,
            "service_tier": service_tier,
            "cache_control": cache_control,
        }
        for name, value in optional.items():
            if value is not None:          # pass only what is set
                params[name] = value
        try:
            response = self.client.messages.create(**params)
        except anthropic.APIConnectionError as e:
            raise LLMUnavailable("Cannot connect to Claude API") from e
        except anthropic.RateLimitError as e:
            raise LLMUnavailable("Claude API rate limit reached, try again later") from e
        except anthropic.InternalServerError as e:
            raise LLMUnavailable(f"Claude API is unavailable (HTTP {e.status_code})") from e
        except anthropic.AuthenticationError as e:
            raise ConfigError("Invalid Anthropic API key") from e
        except anthropic.NotFoundError as e:
            raise ConfigError(f"Model not found: {model}") from e
        except anthropic.BadRequestError as e:
            raise LLMError(f"Bad request to Claude API: {e.message}") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Claude API error (HTTP {e.status_code}): {e.message}") from e

        
        if response.stop_reason == "tool_use":
            return LLMResult(
                stop_reason="tool_use",
                data=self._parse_tool_calls(response),
                assistant_content=response.content,
                usage=response.usage,
            )

        elif response.stop_reason == "end_turn":
            return LLMResult(
                stop_reason="end_turn",
                data=self._parse_final_response(response),
                assistant_content=response.content,
                usage=response.usage,
            )

        else:
            raise LLMError(
                f"Unexpected stop reason: {response.stop_reason}"
            )


    def _ask_model(self) -> LLMResult:
        """
        One request with the agent's usual settings (model, tokens, prompt, tools).
        Before and after the request we write to the run file what went in
        and what came out.
        """
        self._step += 1
        #We take only "user" messages, meaning our own messages: the question 
        # or the tool results. We skip the model's messages ("assistant"), 
        # because from_model already wrote them right after the answer. 
        # Otherwise they would appear in the file twice.
        new_messages = [
            m for m in self._message[self._recorded_messages:] if m["role"] == "user"
        ]
        self._recorder.to_model(self._step, new_messages)
        self._recorded_messages = len(self._message)

        result = self.request_to_LLM(
            model=self._settings.llm.strong_model,
            max_tokens=self._settings.llm.tools_max_tokens,
            system=self._system,
            tools=self._tools,   # always send tools: the history has tool calls in it
        )
        self._recorder.from_model(
            self._step, result.stop_reason, result.assistant_content, result.usage
        )
        return result

    def run_agent(self) -> str:
        """
        Runs the agent and returns the final answer as plain text.
        Also writes the answer (or the error) to the run file.
        """
        try:
            answer = asyncio.run(self._run_loop())
        except Exception as error:
            # Save the error into the run file, then let main.py handle it as before.
            self._recorder.error(error)
            raise
        self._recorder.final_answer(answer)
        if self._recorder.path:
            log.info("The run is saved to %s", self._recorder.path)
        return answer

    async def _run_loop(self) -> str:
        """
        The agent loop. Returns the final answer as plain text.

        One step = ask the model -> it asks for tools -> we run them
        -> we add the results to the history.
        """
        max_steps = self._settings.llm.max_agent_loop_number

        async with Client(self._server) as client:
            # Ask the server for its tool list and convert it to the Anthropic format.
            server_tools = await client.list_tools()
            self._tools = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in server_tools.tools
            ]

            self._recorder.system_prompt(self._system, [t["name"] for t in self._tools])

            for step in range(max_steps):
                llm_result = self._ask_model()

                # The model has finished: return its answer.
                if llm_result.stop_reason == "end_turn":
                    return llm_result.data

                # The model asks for tools: save its request, run the tools,
                # and add the results to the history.
                self._message.append({
                    "role": "assistant",
                    "content": llm_result.assistant_content,
                })
                tools_results = await self._run_tools(llm_result.data, client)

                self._message.append({
                    "role": "user",
                    "content": tools_results,
                })

        # We are here only if the model used ALL steps and did not finish.
        # The cluster connection is already closed: we do not need tools anymore.
        log.warning("The agent reached the step limit (%s steps)", max_steps)

        # Add "stop and summarize" to OUR last message (the one with tool results),
        # at the END of its content list. So we do not create a second
        # "user" message in a row.
        self._message[-1]["content"].append({
            "type": "text",
            "text": STEP_LIMIT_MESSAGE,
        })

        llm_result = self._ask_model()
        if llm_result.stop_reason == "end_turn":
            return llm_result.data

        # The model did not listen and asks for tools again. We do not run them
        # and do not ask the model anymore. If it wrote some text next to
        # the tool request, we return it; otherwise a fixed message.
        log.warning("The model asked for tools after the step limit message")
        text = self._parse_final_response_blocks(llm_result.assistant_content)
        return text or STEP_LIMIT_FALLBACK

    @staticmethod
    def _parse_tool_calls(response):
        return [
            block for block in response.content
            if block.type == "tool_use"
        ]

    @staticmethod
    def _parse_final_response(response):
        return AnthropicAgent._parse_final_response_blocks(response.content)

    @staticmethod
    def _parse_final_response_blocks(blocks) -> str:
        """Joins all text blocks of an answer into one string."""
        return "".join(
            block.text for block in blocks
            if block.type == "text"
        )

    async def _run_tools(self, tool_calls, client):
        tool_results = []
        for tool_call in tool_calls:
            # Ask the server to run the tool. The server finds the function,
            # runs it, cuts long results and turns errors into short text.
            result = await client.call_tool(tool_call.name, tool_call.input)

            # The answer is a list of blocks. Our tools return one text block.
            text = "".join(b.text for b in result.content if b.type == "text")

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tool_call.id,
                "content": text,
                "is_error": result.is_error,   # True if the tool raised ToolError
            })
        return tool_results


