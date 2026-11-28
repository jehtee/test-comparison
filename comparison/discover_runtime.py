"""Discover only non-secret runtime capabilities; never performs inference."""
import json
import sys
from hermes_cli.runtime_provider import resolve_runtime_provider

runtime = resolve_runtime_provider(requested="adlerbot")
print(json.dumps({"python": sys.executable, "runtime": {
    k: v for k, v in runtime.items()
    if k in ("provider", "base_url", "api_mode", "source")
}}, default=str))
import openai
print("openai", openai.__version__)
