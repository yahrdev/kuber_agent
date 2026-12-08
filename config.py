# config.py
import os
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class LLMSettings(BaseModel):
    provider: str = "Anthropic"
    simple_model: str = "claude-haiku-5-5"   # cheap steps (not used yet)
    strong_model: str = "claude-haiku-5-5"
    #strong_model: str = "claude-opus-5-5"    # the agent works with this model
    tools_max_tokens: int = 16000            # Opus "thinks" too, and thinking counts here
    max_agent_loop_number: int = 5           # how many tool rounds the agent can do
    # Prices of strong_model in dollars per 1 million tokens.
    # Used only to show the approximate cost in the run files (see StorageSettings).
    input_price_per_mtok: float = 4.0
    output_price_per_mtok: float = 20.0
    # Max length of ONE tool result that we send to the model (~4 chars = 1 token).
    # Longer results are cut: logs keep the last lines, JSON keeps the beginning.
    max_tool_result_chars: int = 20000


class KuberSettings(BaseModel):
    # Path to the kubeconfig file (the file with cluster address and credentials).
    # It lives in the project folder and is in .gitignore (it is a secret).
    # None = the standard place: ~/.kube/config
    kubeconfig_path: str | None = os.path.join(BASE_DIR, "cluster-readonly.kubeconfig")
    # Which cluster from the kubeconfig to use (a kubeconfig can have several).
    # None = the current one (the same one `kubectl` uses now).
    context: str | None = None
    # Where we read logs from. Now only "kubernetes" works. Later: "loki".
    logs_provider: str = "kubernetes"


class StorageSettings(BaseModel):
    logs_file: str = os.path.join(BASE_DIR, "agent.log")   # always next to main.py
    # True  = save every run of the agent into its own file in agent_runs_dir:
    #         the question, what we sent to the model, what it answered,
    #         what the tools returned, the final answer and the tokens.
    # False = save nothing.
    save_agent_runs: bool = True
    agent_runs_dir: str = os.path.join(BASE_DIR, "agent_runs")

class McpSettings(BaseModel):
    # The MCP server file that the agent starts and uses for tools.
    server_path: str = os.path.join(BASE_DIR, "mcp_server.py")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=os.path.join(BASE_DIR, ".env"), extra="allow")

    # Secrets come from the .env file (or from Windows environment variables).
    # The field name must match the name in .env: ANTHROPIC_API_KEY=sk-ant-...
    # (big or small letters do not matter).
    # It is here, not inside LLMSettings, because pydantic reads .env
    # only into the TOP-level fields of Settings.
    anthropic_api_key: str | None = None

    kuber: KuberSettings = KuberSettings()
    llm: LLMSettings = LLMSettings()
    storage: StorageSettings = StorageSettings()
    timeout: int = 20
    mcp: McpSettings = McpSettings()


settings = Settings()
