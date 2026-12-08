#!/usr/bin/env python3
"""Manage WorkBuddy custom models in ~/.workbuddy/models.json.

Commands: list, add, update, remove, test
Uses only the Python standard library.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_PATH = Path.home() / ".workbuddy" / "models.json"

DEFAULTS = {
    "vendor": "Custom",
    "maxInputTokens": 1000000,
    "maxOutputTokens": 65536,
    "supportsToolCall": True,
    "supportsImages": True,
    "supportsReasoning": True,
    "useCustomProtocol": False,
}


def out(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload.get("ok", True) else 1


def fail(message):
    return out({"ok": False, "error": message})


def mask(secret):
    if not secret:
        return ""
    if len(secret) <= 12:
        return "*" * len(secret)
    return f"{secret[:4]}{'*' * 8}{secret[-4:]}"


def load_config():
    if not CONFIG_PATH.exists():
        return []
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to read {CONFIG_PATH}: {exc}") from exc
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("models"), list):
        return data["models"]
    raise RuntimeError(f"Unexpected structure in {CONFIG_PATH}; expected a list or {{'models': [...]}}")


def save_config(models):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    timestamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = None
    if CONFIG_PATH.exists():
        backup = CONFIG_PATH.with_name(f"models.json.bak-{timestamp}")
        backup.write_bytes(CONFIG_PATH.read_bytes())
    CONFIG_PATH.write_text(json.dumps(models, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(backup) if backup else None


def slugify(name):
    ascii_slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if ascii_slug:
        return ascii_slug
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return f"custom-model-{digest}"


def unique_id(base, models, current_id=None):
    existing = {m.get("id") for m in models if m.get("id") != current_id}
    if base not in existing:
        return base
    n = 2
    while f"{base}-{n}" in existing:
        n += 1
    return f"{base}-{n}"


def find_model(models, model_id):
    for m in models:
        if m.get("id") == model_id:
            return m
    return None


def candidate_urls(url):
    raw = url.rstrip("/")
    seen = []
    for candidate in (raw, raw + "/chat/completions", raw + "/v1/chat/completions"):
        if candidate not in seen:
            seen.append(candidate)
    return seen


def test_endpoint(url, api_key, model_id, timeout):
    errors = []
    raw = url.rstrip("/")
    for endpoint in candidate_urls(url):
        body = json.dumps(
            {
                "model": model_id,
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 16,
                "stream": False,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        started = dt.datetime.now()
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8", errors="replace"))
            return {
                "ok": True,
                "url": endpoint,
                "status": response.status,
                "latency_ms": int((dt.datetime.now() - started).total_seconds() * 1000),
                "response_model": payload.get("model"),
                "reply_preview": str(payload.get("choices", [{}])[0].get("message", {}).get("content", ""))[:120],
            }
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            errors.append(f"{endpoint} -> HTTP {exc.code}: {detail}")
            if exc.code in (400, 401, 403, 404, 422) and endpoint == raw:
                continue
        except Exception as exc:  # noqa: BLE001 - report any transport failure
            errors.append(f"{endpoint} -> {type(exc).__name__}: {exc}")
    return {"ok": False, "errors": errors}


def resolve_api_key(args):
    if args.api_key_env:
        value = os.environ.get(args.api_key_env)
        if not value:
            raise RuntimeError(f"Environment variable {args.api_key_env} is not set")
        return value
    if args.api_key_stdin:
        return sys.stdin.read().strip()
    return args.api_key or ""


def apply_capabilities(model, args):
    mapping = {
        "tool_call": "supportsToolCall",
        "images": "supportsImages",
        "reasoning": "supportsReasoning",
    }
    changed = []
    for flag, field in mapping.items():
        enabled = getattr(args, flag, None)
        if enabled is not None:
            if model.get(field) != enabled:
                model[field] = enabled
                changed.append(field)
        elif model.get(field) is None:
            model[field] = DEFAULTS[field]
            changed.append(field)
    return changed


def cmd_list(args):
    models = load_config()
    items = [
        {
            "id": m.get("id"),
            "name": m.get("name"),
            "vendor": m.get("vendor"),
            "url": m.get("url"),
            "apiKey": mask(m.get("apiKey")),
            "supportsToolCall": m.get("supportsToolCall"),
            "supportsImages": m.get("supportsImages"),
            "supportsReasoning": m.get("supportsReasoning"),
        }
        for m in models
    ]
    return out({"ok": True, "config": str(CONFIG_PATH), "count": len(items), "models": items})


def cmd_add(args):
    api_key = resolve_api_key(args)
    if not args.name or not args.url or not api_key:
        return fail("--name, --url and an API key (--api-key / --api-key-env / --api-key-stdin) are required")
    models = load_config()
    model_id = args.id or slugify(args.name)
    model_id = unique_id(model_id, models)
    model = {
        "id": model_id,
        "name": args.name,
        "vendor": args.vendor,
        "apiKey": api_key,
        "url": args.url,
        "maxInputTokens": args.max_input,
        "maxOutputTokens": args.max_output,
        "useCustomProtocol": args.custom_protocol,
    }
    apply_capabilities(model, args)
    if args.effort:
        model["reasoning"] = {"supportedEfforts": [args.effort]}
    models.append(model)
    backup = save_config(models)
    result = {
        "ok": True,
        "action": "added",
        "config": str(CONFIG_PATH),
        "backup": backup,
        "id": model_id,
        "name": args.name,
        "url": args.url,
        "apiKey": mask(api_key),
        "totalModels": len(models),
    }
    if args.test:
        result["test"] = test_endpoint(args.url, api_key, model_id, args.timeout)
    return out(result)


def cmd_update(args):
    models = load_config()
    model = find_model(models, args.id)
    if not model:
        return fail(f"Model '{args.id}' not found in {CONFIG_PATH}")
    changed = []
    simple_fields = {"name": args.name, "vendor": args.vendor, "url": args.url}
    for field, value in simple_fields.items():
        if value is not None and model.get(field) != value:
            model[field] = value
            changed.append(field)
    for arg_name, field in (("max_input", "maxInputTokens"), ("max_output", "maxOutputTokens")):
        value = getattr(args, arg_name)
        if value is not None and model.get(field) != value:
            model[field] = value
            changed.append(field)
    api_key = resolve_api_key(args) if (args.api_key or args.api_key_env or args.api_key_stdin) else None
    if api_key:
        model["apiKey"] = api_key
        changed.append("apiKey")
    if args.custom_protocol is not None:
        model["useCustomProtocol"] = args.custom_protocol
        changed.append("useCustomProtocol")
    changed.extend(apply_capabilities(model, args))
    backup = save_config(models) if changed else None
    result = {
        "ok": True,
        "action": "updated" if changed else "unchanged",
        "config": str(CONFIG_PATH),
        "backup": backup,
        "id": args.id,
        "changedFields": changed,
        "apiKey": mask(model.get("apiKey")),
        "url": model.get("url"),
    }
    if args.test:
        result["test"] = test_endpoint(model["url"], model["apiKey"], args.id, args.timeout)
    return out(result)


def cmd_remove(args):
    models = load_config()
    remaining = [m for m in models if m.get("id") != args.id]
    if len(remaining) == len(models):
        return fail(f"Model '{args.id}' not found in {CONFIG_PATH}")
    backup = save_config(remaining)
    return out(
        {
            "ok": True,
            "action": "removed",
            "config": str(CONFIG_PATH),
            "backup": backup,
            "id": args.id,
            "remainingModels": len(remaining),
        }
    )


def cmd_test(args):
    if args.id:
        models = load_config()
        model = find_model(models, args.id)
        if not model:
            return fail(f"Model '{args.id}' not found in {CONFIG_PATH}")
        url, key, model_id = model["url"], model["apiKey"], args.id
    else:
        key = resolve_api_key(args)
        if not args.url or not key:
            return fail("Provide --id, or provide --url plus an API key")
        url, model_id = args.url, args.name or "custom-model"
    return out(
        {
            "ok": True,
            "action": "tested",
            "id": model_id,
            "url": url,
            "apiKey": mask(key),
            "result": test_endpoint(url, key, model_id, args.timeout),
        }
    )


def build_parser():
    parser = argparse.ArgumentParser(description="Manage WorkBuddy custom models")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List configured models").set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="Add a custom model")
    add.add_argument("--name", required=True, help="Display name / model name")
    add.add_argument("--url", required=True, help="API base URL or full chat/completions URL")
    add.add_argument("--api-key", help="API key (prefer --api-key-env or --api-key-stdin)")
    add.add_argument("--api-key-env", help="Read the API key from this environment variable")
    add.add_argument("--api-key-stdin", action="store_true", help="Read the API key from stdin")
    add.add_argument("--id", help="Model id (auto-generated from name when omitted)")
    add.add_argument("--vendor", default=DEFAULTS["vendor"])
    add.add_argument("--max-input", type=int, default=DEFAULTS["maxInputTokens"])
    add.add_argument("--max-output", type=int, default=DEFAULTS["maxOutputTokens"])
    add.add_argument("--tool-call", dest="tool_call", action="store_true", default=None)
    add.add_argument("--no-tool-call", dest="tool_call", action="store_false", default=None)
    add.add_argument("--images", dest="images", action="store_true", default=None)
    add.add_argument("--no-images", dest="images", action="store_false", default=None)
    add.add_argument("--reasoning", dest="reasoning", action="store_true", default=None)
    add.add_argument("--no-reasoning", dest="reasoning", action="store_false", default=None)
    add.add_argument("--effort", help="Reasoning effort, e.g. medium / high")
    add.add_argument("--custom-protocol", action="store_true", help="Send requests to the exact URL as given")
    add.add_argument("--test", action="store_true", help="Send a live ping request after saving")
    add.add_argument("--timeout", type=int, default=20, help="Test timeout in seconds")
    add.set_defaults(func=cmd_add)

    update = sub.add_parser("update", help="Update an existing model")
    update.add_argument("--id", required=True)
    update.add_argument("--name")
    update.add_argument("--vendor")
    update.add_argument("--url")
    update.add_argument("--api-key")
    update.add_argument("--api-key-env")
    update.add_argument("--api-key-stdin", action="store_true")
    update.add_argument("--max-input", type=int)
    update.add_argument("--max-output", type=int)
    update.add_argument("--tool-call", dest="tool_call", action="store_true", default=None)
    update.add_argument("--no-tool-call", dest="tool_call", action="store_false", default=None)
    update.add_argument("--images", dest="images", action="store_true", default=None)
    update.add_argument("--no-images", dest="images", action="store_false", default=None)
    update.add_argument("--reasoning", dest="reasoning", action="store_true", default=None)
    update.add_argument("--no-reasoning", dest="reasoning", action="store_false", default=None)
    update.add_argument("--custom-protocol", dest="custom_protocol", action="store_true", default=None)
    update.add_argument("--no-custom-protocol", dest="custom_protocol", action="store_false", default=None)
    update.add_argument("--test", action="store_true")
    update.add_argument("--timeout", type=int, default=20)
    update.set_defaults(func=cmd_update)

    remove = sub.add_parser("remove", help="Remove a model by id")
    remove.add_argument("--id", required=True)
    remove.set_defaults(func=cmd_remove)

    test = sub.add_parser("test", help="Test connectivity of a model or endpoint")
    test.add_argument("--id")
    test.add_argument("--name")
    test.add_argument("--url")
    test.add_argument("--api-key")
    test.add_argument("--api-key-env")
    test.add_argument("--api-key-stdin", action="store_true")
    test.add_argument("--timeout", type=int, default=20)
    test.set_defaults(func=cmd_test)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001 - surface a clean JSON error
        return fail(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    sys.exit(main())
