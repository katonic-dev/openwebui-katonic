# Katonic Agents for Open WebUI

An Open WebUI Function (type Pipe) that lets you chat with the agents published on your Katonic AI platform. Each agent the API key can see appears in Open WebUI's model selector as `Katonic: <agent name>`.

To use Katonic's language models directly (not agents), you do not need this function: add your platform as an OpenAI-compatible connection in **Admin Settings > Connections** with the URL `https://<your Katonic host>/public/v1` and your API key.

> **Status.** Run on 13 December 2026 in Open WebUI 0.14.0 against a live Katonic platform: the agent appears in the model selector, answers, keeps the conversation within a chat, and the key is masked in the Valves screen. Setting `AGENT_IDS` shows only those agents; leaving it empty showed all 365 agents our key could see. A wrong agent ID and a wrong key each show a clear error on the message. Not yet run with an Open WebUI that has user sign-in switched on, or with several users.

Also listed in the Open WebUI community library: https://openwebui.com/posts/4667429d-4dbb-4523-8f07-aac2879b61e9

## Setup

1. In Open WebUI, go to **Settings > Functions** (admins only), click **+** (or **Import**), paste the contents of `katonic_agents_pipe.py` and save.
2. Switch the function on, open its **Valves** (gear icon) and set the three values below.
3. Start a new chat and pick a `Katonic:` model.

| Valve | What to enter |
| :--- | :--- |
| `KATONIC_BASE_URL` | Your Katonic platform address, for example `https://ai.example.com`. Every organization has its own host. |
| `KATONIC_API_KEY` | An API key from your Katonic platform. To list agents automatically it needs the `agents:read` scope. |
| `AGENT_IDS` | Optional. Comma-separated agent ids. When set, only these agents are shown; leave empty to show every agent the key can see. |

`TIMEOUT_SECONDS` (default 120) sets how long to wait for an agent's answer.

No extra packages are needed: the function uses `httpx`, which Open WebUI already ships.

## How it works

- The model list comes from `GET /public/v1/agents`. If that fails, the ids in `AGENT_IDS` are listed instead.
- Each user turn sends the latest user message to `POST /public/v1/chat`. The agent keeps the conversation on the Katonic side: the function stores one Katonic session per Open WebUI chat and agent, so a follow-up in the same chat continues the same conversation and a new chat starts fresh.
- Title, tag and follow-up generation calls are not sent to the agent, so they do not enter its conversation. Set a separate task model under **Settings > System Model** if you want generated titles.
- Errors (wrong key, agent not found or not allowed, rate limit, timeout) are shown on the message with what to check.

## Limits

- **Text only.** Images and files attached in Open WebUI are not sent to the agent.
- **Answers arrive whole**, not streamed token by token.
- **Every user reaches Katonic as the API key's owner.** Katonic sees one identity for all Open WebUI users of this function, so its access rules, audit trail and usage apply to that key, not to the individual user.
- **Sessions are kept in memory.** After Open WebUI restarts, or when it runs several workers, an existing chat starts a new Katonic session and the agent no longer remembers the earlier turns.
- Editing or regenerating an earlier message does not rewind the agent's memory; it continues the same session.

## License

Apache License 2.0. See [LICENSE](LICENSE).
