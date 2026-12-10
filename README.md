# Kubernetes Troubleshooting Agent

An AI agent that finds out why something in a Kubernetes cluster does not work.
You ask a question in plain language, for example *"Why is Loki not working?"*,
and the agent investigates the cluster and explains the cause and the fix.

The agent uses the Claude API with tool calling. Its tools are served by an
**MCP server**, so the same tools work in this agent and in any MCP client,
for example Claude Desktop or Claude Code.

## Features

- **Read-only access.** The tools only read the cluster. The agent never changes
  anything: it suggests a fix, and you apply it yourself.
- **12 diagnostic tools:** find workloads in all namespaces, pods, pod status and
  configuration, events, nodes, deployments, application logs, control plane logs
  and node logs.
- **MCP server.** Tools are written once and shared by the agent and other MCP clients.
- **Limits:** max number of agent steps, max tokens per answer, and max size of
  one tool result (long logs are cut, the newest lines are kept).
- **Clear errors:** Kubernetes errors (404, 403) go back to the model as short
  messages with a hint, so the model can try another way.
- **Run reports:** every run is saved as a Markdown file with the question,
  every model step, tool calls and results, tokens and approximate cost.
- **No secrets to the model:** only the names of environment variables are
  sent, never their values.

## How it works

```
python main.py "question"
        │
   AnthropicAgent (agent loop, step limit, run report)
        │  ▲
        │  └── Claude API: the model decides which tools to call
        ▼
   MCP client ──stdio──► mcp_server.py ──► tools/ ──► Kubernetes API
                              ▲
   Claude Desktop ────────────┘   (or any other MCP client)
```

1. The agent starts `mcp_server.py` as a child process and gets the tool list from it.
2. It sends the question and the tools to Claude.
3. When the model asks for tools, the agent runs them through the MCP server
   and sends the results back.
4. The loop ends when the model gives the final answer or the step limit is reached.

## Project structure

```
main.py               CLI entry point
config.py             All settings
mcp_server.py         MCP server (stdio)
mcp_tools.py          MCP tool definitions (what the model sees)
llm/
  anthropic_agent.py  Agent loop and Claude API calls
  prompts.py          System prompt and other texts for the model
  run_recorder.py     Saves each run to agent_runs/
shared/
  tool_output.py      Cuts long results, turns errors into short messages
  errors.py           App error types
  logging_setup.py
tools/
  agent_tools.py      Opens the cluster connection and creates all tools
  kubernetes_provider.py
  cluster_state/      Pods, events, nodes, deployments, configuration, search
  logs/               Log providers (Kubernetes API now, others can be added)
```

## Requirements

- Python 3.13+
- An Anthropic API key
- Access to a Kubernetes cluster (a kubeconfig file). A read-only account is
  strongly recommended, see [Read-only access](#read-only-access).

## Setup

```bash
git clone https://github.com/yahrdev/kuber_agent.git
cd kuber_agent
python -m venv .venv
.venv\Scripts\activate          # Linux / macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file (see `.env.example`):

```
ANTHROPIC_API_KEY=your-key
```

Put your kubeconfig into the project folder as `cluster-readonly.kubeconfig`,
or change `kubeconfig_path` in `config.py`. Set it to `None` to use `~/.kube/config`.
`.env` and `*.kubeconfig` are in `.gitignore`.

## Usage

### Run the agent

```bash
python main.py "Why is Loki not working?"
```

The answer is printed in the terminal. The full report of the run is saved
to `agent_runs/`, and app logs go to `agent.log`.

### Test the MCP server

Use [MCP Inspector](https://github.com/modelcontextprotocol/inspector)
(needs Node.js) to call the tools by hand, without a model:

```bash
npx @modelcontextprotocol/inspector .venv/Scripts/python.exe mcp_server.py
```

### Use the tools in Claude Desktop

Add the server to `claude_desktop_config.json`
(Settings → Developer → Edit Config) and use full paths:

```json
{
  "mcpServers": {
    "kubernetes-diagnostics": {
      "command": "C:\\path\\to\\kuber_agent\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\kuber_agent\\mcp_server.py"]
    }
  }
}
```

Restart Claude Desktop fully. The tools appear in the connectors menu of the chat.

Note: in Claude Desktop the agent loop belongs to Claude Desktop, so the limits of
this agent (step limit, token limit, run reports) do not apply there. The server-side
rules (read-only tools, cut results, clear errors) still work.

## Configuration

All settings are in `config.py`:

| Setting | Default | Description |
|---|---|---|
| `llm.model` | `claude-haiku-5-5` | Claude model |
| `llm.max_tokens` | `16000` | Max tokens of one model answer |
| `llm.max_steps` | `5` | Max tool rounds before the agent must answer |
| `llm.max_tool_result_chars` | `20000` | Max length of one tool result |
| `llm.input_price_per_mtok` / `output_price_per_mtok` | | Prices for the cost estimate in run reports |
| `kubernetes.kubeconfig_path` | `cluster-readonly.kubeconfig` | Path to kubeconfig, `None` = `~/.kube/config` |
| `kubernetes.context` | `None` | Context from kubeconfig, `None` = current |
| `storage.save_agent_runs` | `True` | Save run reports to `agent_runs/` |

## Read-only access

The tools need only `get` and `list` permissions. An example ClusterRole:

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: troubleshooting-agent-readonly
rules:
  - apiGroups: [""]
    resources: ["pods", "pods/log", "events", "nodes"]
    verbs: ["get", "list"]
  - apiGroups: [""]
    resources: ["nodes/proxy"]   # only for node logs
    verbs: ["get"]
  - apiGroups: ["apps"]
    resources: ["deployments", "statefulsets", "daemonsets"]
    verbs: ["get", "list"]
```

Bind it to a ServiceAccount and create a kubeconfig for this account.

## Roadmap

- [ ] **Tests.** Unit tests for the tools with a fake Kubernetes client, tests for
  result cutting and error messages, and an agent loop test with a fake Claude API
  and a fake MCP server.
- [ ] **Kubernetes request timeout.** The Kubernetes Python client has no default
  timeout, so a call to an unreachable cluster can hang. Add a default timeout
  for every request and make it configurable in `config.py`.
- [ ] **Prompt caching.** The system prompt and the tool definitions are the same
  on every step, but they are sent again each time. Cache them to make runs cheaper.
- [ ] **MCP server errors in the agent.** If the MCP server cannot start or the
  connection breaks, the agent stops with a long traceback. Catch these errors
  and show a short message, like for other app errors.

## Privacy

Tool results (pod names, events, log lines) are sent to the Claude API.
Run reports and `agent.log` can contain real cluster data, so they are not committed.
