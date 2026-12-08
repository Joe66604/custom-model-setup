# models.json Field Reference

## Location and format

The WorkBuddy client stores custom models in `~/.workbuddy/models.json`. On the current Windows client this file is a **top-level JSON array**. Older backups may be an object with a `models` key; the management script reads both and always writes the array form.

Path resolution on Windows: `C:\Users\<user>\.workbuddy\models.json`.

## Model fields

| Field | Type | Default in script | Meaning |
| --- | --- | --- | --- |
| `id` | string | derived from `--name` | Unique identifier; also sent as the `model` field in requests. |
| `name` | string | required | Display name in the model selector. |
| `vendor` | string | `Custom` | Provider label shown in the UI. |
| `apiKey` | string | required | API key. Supports `${ENV_VAR}` references in the CLI spec, but the desktop client currently stores literal values. |
| `url` | string | required | API endpoint. Accepts a base URL or a full `/chat/completions` URL. |
| `maxInputTokens` | number | `1000000` | Context window budget. |
| `maxOutputTokens` | number | `65536` | Output token budget. |
| `supportsToolCall` | boolean | `true` | Enables function/tool calling. Keep `true` for agent use. |
| `supportsImages` | boolean | `true` | Enables image inputs. Disable for text-only endpoints. |
| `supportsReasoning` | boolean | `true` | Enables thinking/reasoning mode. |
| `useCustomProtocol` | boolean | `false` | When `true`, the client calls the exact URL without path validation or auto-completion. |
| `reasoning` | object | — | Optional, e.g. `{"supportedEfforts": ["medium"]}`. |

Only OpenAI-compatible Chat Completions APIs are supported. Responses API and Anthropic-style protocols are not handled by this skill.

## URL handling

The desktop client accepts either form:

- Full path: `https://api.deepseek.com/chat/completions`
- Base URL: `https://example.com/v1`

The script's `--test` tries, in order: the URL verbatim, the URL plus `/chat/completions`, and the URL plus `/v1/chat/completions`. This avoids guessing wrong for gateways that use different path conventions.

Use `--custom-protocol` only when the provider's path is non-standard and the client's auto-completion breaks it.

## Hot reload

The CLI spec documents a 1-second debounce watcher on `models.json`. Desktop client versions vary; if a newly added model is missing from the selector, restart WorkBuddy.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| HTTP 401 / 403 | Wrong API key or key sent to the wrong region/endpoint. |
| HTTP 404 | Wrong URL path; try the base URL instead of a full path, or enable `--custom-protocol`. |
| Model not in selector | Model id missing, file not saved, or client needs a restart. |
| Tool calls fail | Endpoint does not support function calling; set `--no-tool-call`. |
| Garbled / no reasoning | Endpoint does not implement reasoning fields; set `--no-reasoning`. |
| Script reports unexpected structure | File is neither an array nor `{"models": [...]}`; inspect manually before editing. |

## Backup behavior

Every write creates `models.json.bak-YYYYMMDD-HHMMSS` beside the config. Backups are never deleted automatically.
