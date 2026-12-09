---
name: workbuddy-model-auto-setup
description: Automate configuration of WorkBuddy custom models from a model name, API endpoint URL and API key. Use when the user asks to add, register, update, remove, list or test a custom / third-party OpenAI-compatible model in WorkBuddy, or says phrases like "配置自定义模型", "添加模型", "接入模型", "换个模型接口". Writes ~/.workbuddy/models.json with automatic backup and never echoes full API keys.
version: 1.0.0
display_name: WorkBuddy基础大模型自动化配置
display_name_en: WorkBuddy Foundation Model Auto Setup
description_zh: 通过模型名称、接口地址和 API Key 自动配置 WorkBuddy 自定义模型，支持添加、修改、删除、列出与连通性测试。写入前自动备份配置文件，输出中始终对 API Key 打码。
description_en: Configure WorkBuddy custom models from a model name, API endpoint URL and API key. Supports add, update, remove, list and live connectivity tests, with automatic config backup and masked API key output.
agent_created: true
---

# Custom Model Setup

## Purpose

Configure WorkBuddy custom models without navigating the settings UI. This skill manages the client-side model registry at `~/.workbuddy/models.json` through a deterministic Python script, with automatic backups and optional live connectivity testing.

## When to use

- User provides a model name, API endpoint URL and API key and wants it usable in WorkBuddy.
- User asks to see, change or delete an already configured custom model.
- User wants to check whether a configured endpoint works.
- User wants to switch a model's endpoint/key or adjust tool-call, image and reasoning capabilities.

## Workflow

### 1. Collect parameters

Collect these three required values before touching any file:

| Parameter | Notes |
| --- | --- |
| Model name (`--name`) | Display name; also used to generate the model id when `--id` is omitted. |
| Endpoint URL (`--url`) | Base URL or full `/chat/completions` URL. Both work; the script tests several candidate paths. |
| API key | Pass via `--api-key-env VAR` when possible, otherwise `--api-key`, otherwise `--api-key-stdin`. |

Ask about optional settings only when the user mentions them or the endpoint is unusual:

- `--id`: explicit model id. Otherwise derived from the name; collisions get a numeric suffix.
- `--vendor`: defaults to `Custom`.
- `--max-input` / `--max-output`: default to `1000000` / `65536`, matching the existing client configuration.
- Capabilities: tool call, images and reasoning default to enabled. Use `--no-tool-call`, `--no-images`, `--no-reasoning` to disable.
- `--effort`: reasoning effort level (e.g. `medium` / `high`). Works independently; no need to also pass `--reasoning`.
- `--custom-protocol`: only when the provider uses a non-standard path that must be called verbatim.

### 2. Run the management script

Use the bundled script with Python (standard library only, no dependencies):

```bash
python "<skill-dir>/scripts/manage_models.py" list
python "<skill-dir>/scripts/manage_models.py" add --name "MODEL_NAME" --url "ENDPOINT_URL" --api-key-env "KEY_ENV_VAR" --test
python "<skill-dir>/scripts/manage_models.py" update --id "MODEL_ID" --url "NEW_ENDPOINT_URL" --test
python "<skill-dir>/scripts/manage_models.py" remove --id "MODEL_ID"
python "<skill-dir>/scripts/manage_models.py" test --id "MODEL_ID"
```

Always add `--test` for a new or updated model unless the user explicitly declines, because a live ping catches wrong keys and wrong URLs immediately. The test sends a single `ping` message with `max_tokens: 16`.

### 3. Report the result

Report the model id, name, endpoint, and whether the connectivity test passed. The script masks API keys in all output — never echo a full key in the reply or write it into any other file. If the model does not appear in the selector immediately, tell the user to refresh or restart WorkBuddy (the client hot-reloads this file in some versions but not all).

## Commands

| Command | Purpose | Key arguments |
| --- | --- | --- |
| `list` | Show all configured models with masked keys | — |
| `add` | Append a new model | `--name`, `--url`, key, optional `--id`, capabilities, `--test` |
| `update` | Modify an existing model in place | `--id` plus any field to change |
| `remove` | Delete a model by id | `--id` |
| `test` | Ping an endpoint without changing config | `--id` or `--url` + key |

## Safety rules

- Only write to `~/.workbuddy/models.json`. Do not touch other WorkBuddy configuration files.
- The script creates a timestamped `models.json.bak-*` next to the config before every write. On the very first add (no config file yet) there is nothing to back up, so `backup` is `null` — report the backup path only when one was created.
- Never print, log or store a full API key outside the config file. Prefer environment-variable input.
- Preserve existing model entries; `add` appends and generates a unique id instead of overwriting.
- If the config file has an unexpected structure, stop and report rather than guessing.

## Reference

Read `references/config-schema.md` when a field needs explanation, an endpoint fails, or the user asks about protocol compatibility.
