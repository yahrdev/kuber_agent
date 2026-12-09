import json
import os
from datetime import datetime


class RunRecorder:
    """
    Saves one agent run to one Markdown file that is easy to read:

        Question
        Step 1:  -> to the model    (what we sent)
                 <- from the model  (what it answered: text and tool calls)
        Step 2:  -> to the model    (tool results)
                 <- from the model
        ...
        Final answer
        Total tokens and approximate cost

    The file is written step by step, so if the program crashes,
    everything before the crash is saved.

    If saving is turned off (settings.storage.save_agent_runs), every method does nothing.
    """

    def __init__(self, settings, question: str):
        self.enabled = settings.storage.save_agent_runs
        self._input_price = settings.llm.input_price_per_mtok
        self._output_price = settings.llm.output_price_per_mtok

        # Tool results have only the call id, not the tool name,
        # so we remember id -> name to write "Result of list_pods".
        self._tool_names: dict[str, str] = {}
        self._tokens_in = 0
        self._tokens_out = 0
        self.path = None

        if not self.enabled:
            return

        os.makedirs(settings.storage.agent_runs_dir, exist_ok=True)
        started = datetime.now()
        # One file per run, named by the start time: 2026-12-07_14-30-05.md
        self.path = os.path.join(
            settings.storage.agent_runs_dir,
            started.strftime("%Y-%m-%d_%H-%M-%S") + ".md",
        )
        self._write(
            f"# Agent run {started:%Y-%m-%d %H:%M:%S}\n\n"
            f"Model: `{settings.llm.model}`, "
            f"step limit: {settings.llm.max_steps}\n\n"
            f"## Question\n\n{question}\n"
        )

    # ------------------------------------------------------------------
    # What the agent calls
    # ------------------------------------------------------------------

    def system_prompt(self, text: str, tool_names: list[str]) -> None:
        """Writes the system prompt and the tool names once, in a folded block."""
        if not self.enabled:
            return
        self._write(
            "\n<details><summary>System prompt and tools (the same on every step)</summary>\n\n"
            f"Tools: {', '.join(tool_names)}\n\n"
            f"```text\n{text}\n```\n</details>\n"
        )

    def to_model(self, step: int, new_messages: list[dict]) -> None:
        """Writes the messages added to the history before this request.

        The model gets the whole history every time, but the old part
        is already in the file, so only the new part is written.
        """
        if not self.enabled:
            return
        parts = [f"\n---\n\n## Step {step}\n\n### -> To the model\n"]
        for message in new_messages:
            content = message["content"]
            if isinstance(content, str):
                # The very first message: the user's question.
                parts.append("\nThe question (see above).\n")
                continue
            for block in content:
                parts.append(self._format_sent_block(block))
        self._write("".join(parts))

    def from_model(self, step: int, stop_reason: str, blocks, usage) -> None:
        """Writes the model answer: text, tool calls and token usage."""
        if not self.enabled:
            return
        tokens_in = getattr(usage, "input_tokens", 0) or 0
        tokens_out = getattr(usage, "output_tokens", 0) or 0
        self._tokens_in += tokens_in
        self._tokens_out += tokens_out

        parts = [
            f"\n### <- From the model\n\n"
            f"stop_reason: `{stop_reason}`, tokens: in {tokens_in}, out {tokens_out}\n"
        ]
        for block in blocks:
            if block.type == "text" and block.text.strip():
                parts.append(f"\n**Text:**\n\n{block.text}\n")
            elif block.type == "tool_use":
                self._tool_names[block.id] = block.name
                parts.append(
                    f"\n**Calls tool `{block.name}`** (id `{block.id}`):\n\n"
                    f"```json\n{_pretty_json(block.input)}\n```\n"
                )
            elif block.type == "thinking" and getattr(block, "thinking", ""):
                parts.append(f"\n*Thinking:* {block.thinking}\n")
        self._write("".join(parts))

    def final_answer(self, text: str) -> None:
        if not self.enabled:
            return
        self._write(f"\n---\n\n## Final answer\n\n{text}\n")
        self._write_totals()

    def error(self, error: Exception) -> None:
        if not self.enabled:
            return
        self._write(f"\n---\n\n## The agent stopped with an error\n\n"
                    f"```text\n{type(error).__name__}: {error}\n```\n")
        self._write_totals()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _format_sent_block(self, block: dict) -> str:
        if block.get("type") == "tool_result":
            name = self._tool_names.get(block["tool_use_id"], "unknown tool")
            if block.get("is_error"):
                title = f"**Result of `{name}`: ERROR**"
            else:
                title = f"**Result of `{name}`:**"
            return f"\n{title}\n\n{_as_code_block(block['content'])}\n"
        if block.get("type") == "text":
            # For example, the "step limit reached" message.
            return f"\n**Message from the program:** {block['text']}\n"
        return f"\n```json\n{_pretty_json(block)}\n```\n"

    def _write_totals(self) -> None:
        cost = (self._tokens_in * self._input_price
                + self._tokens_out * self._output_price) / 1_000_000
        self._write(
            f"\n## Totals\n\n"
            f"Tokens: in {self._tokens_in}, out {self._tokens_out}. "
            f"Approximate cost: ${cost:.3f}\n"
        )

    def _write(self, text: str) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(text)


def _pretty_json(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def _as_code_block(text: str) -> str:
    """Pretty-prints JSON results. Other text (for example logs) stays as it is."""
    try:
        return f"```json\n{_pretty_json(json.loads(text))}\n```"
    except (TypeError, ValueError):
        # Four backticks, because logs can contain ``` themselves.
        return f"````text\n{text}\n````"
