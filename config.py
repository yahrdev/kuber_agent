import os

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class LLMSettings(BaseModel):
    model: str = "claude-haiku-5-5"
    max_tokens: int = 16000
    # How many tool rounds the agent can do before it must give an answer.
    max_steps: int = 5
    # Prices in USD per 1 million tokens. Used only to show the approximate
    # cost of a run in agent_runs/.
    input_price_per_mtok: float = 4.0
    output_price_per_mtok: float = 20.0
    # Max length of one tool result sent to the model (about 4 chars = 1 token).
    # Longer results are cut: logs keep the last lines, JSON keeps the beginning.
    max_tool_result_chars: int = 20000


class KubernetesSettings(BaseModel):
    # None means the default file: ~/.kube/config
    kubeconfig_path: str | None = os.path.join(BASE_DIR, "cluster-readonly.kubeconfig")
    # None means the current context from the kubeconfig.
    context: str | None = None
    # Where logs are read from. Only "kubernetes" is supported now.
    logs_provider: str = "kubernetes"


class StorageSettings(BaseModel):
    log_file: str = os.path.join(BASE_DIR, "agent.log")
    # Save every agent run (question, model answers, tool results, tokens)
    # to a Markdown file in agent_runs_dir.
    save_agent_runs: bool = True
    agent_runs_dir: str = os.path.join(BASE_DIR, "agent_runs")


class McpSettings(BaseModel):
    # The MCP server that the agent starts to get its tools.
    server_path: str = os.path.join(BASE_DIR, "mcp_server.py")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=os.path.join(BASE_DIR, ".env"), extra="ignore")

    # Read from .env or from an environment variable: ANTHROPIC_API_KEY=...
    # It must be a top-level field: pydantic-settings does not read .env
    # values into nested models.
    anthropic_api_key: str | None = None

    llm: LLMSettings = LLMSettings()
    kubernetes: KubernetesSettings = KubernetesSettings()
    storage: StorageSettings = StorageSettings()
    mcp: McpSettings = McpSettings()


settings = Settings()
