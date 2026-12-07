"""Ask Claude to explain a recommendation in plain language.

    python manage.py explain                       # built-in example, no server needed
    python manage.py explain --location Patna --soil alluvial --season rabi \
                             --rainfall 80 --irrigation full
    python manage.py explain --url http://127.0.0.1:5000   # use a running server
    python manage.py explain --dry-run             # show the prompt, no API call

Needs ANTHROPIC_API_KEY in the environment or .env (not needed for --dry-run).
ANTHROPIC_MODEL overrides the default model.

Note: the report (including the location you typed) is sent to Anthropic.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

DEFAULT_MODEL = "claude-sonnet-5-5"

SYSTEM_PROMPT = """You explain the output of a rule-based crop advisory system to a farmer.

Rules:
- Use only the facts in the report. Do not invent yields, prices, chemical products or doses.
- The scores come from the system's rules. Explain them; do not re-rank the crops.
- If weather.is_sample is true, say clearly that the forecast is demonstration data, not real weather.
- The forecast covers a few days only; do not present it as a seasonal outlook.
- If weather is null, say that no forecast was available.
- Use short, plain sentences. Finish by advising a check with the local extension service."""


def get_report(args: argparse.Namespace) -> dict:
    payload = {
        "location": args.location, "soil_type": args.soil, "season": args.season,
        "rainfall_mm": args.rainfall, "irrigation": args.irrigation, "top_n": 3,
    }
    if args.temperature is not None:
        payload["temperature_c"] = args.temperature

    if args.url:
        response = requests.post(f"{args.url.rstrip('/')}/api/v1/recommendations",
                                 json={**payload, "save": False}, timeout=30)
        if not response.ok:
            raise SystemExit(f"API error {response.status_code}: {response.text}")
        return response.json()

    # No server needed: call the same services the API uses.
    from app import create_app
    from app.errors import ValidationError
    from app.validation import parse_recommendation_input

    app = create_app({"LOG_LEVEL": "WARNING"})
    try:
        field, top_n = parse_recommendation_input(payload, app.extensions["reference"])
    except ValidationError as exc:
        raise SystemExit(f"Invalid input: {exc.details}") from None
    return app.extensions["advisory"].create_report(field, top_n=top_n, save=False)


def build_prompt(report: dict, question: str | None = None) -> str:
    # The full list of ruled-out crops adds tokens without helping the explanation.
    slim = {k: v for k, v in report.items() if k not in ("excluded", "id")}
    task = question or ("Explain the top crops and why they suit this field, "
                        "then say what to do about the weather in the coming days.")
    return f"<report>\n{json.dumps(slim, indent=2)}\n</report>\n\n{task}"


def ask_claude(prompt: str, client=None, model: str | None = None) -> str:
    import anthropic

    client = client or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    response = client.messages.create(
        model=model or os.getenv("ANTHROPIC_MODEL") or DEFAULT_MODEL,
        max_tokens=8000,                      # includes any thinking tokens
        output_config={"effort": "low"},      # a short explanation task
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    # Content can include non-text blocks (such as thinking), so filter by type.
    text = "\n".join(block.text for block in response.content if block.type == "text").strip()
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined to answer this request.")
    if not text:
        raise RuntimeError(f"Claude returned no text (stop reason: {response.stop_reason}).")
    if response.stop_reason == "max_tokens":
        text += "\n\n[Answer cut off at the token limit.]"
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--location", default="Pune")
    parser.add_argument("--soil", default="black")
    parser.add_argument("--season", default="kharif")
    parser.add_argument("--rainfall", type=float, default=700)
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--irrigation", default="limited")
    parser.add_argument("--question", help="ask something specific about the report")
    parser.add_argument("--url", help="base URL of a running server")
    parser.add_argument("--dry-run", action="store_true", help="print the prompt and exit")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    if not args.dry_run and not os.getenv("ANTHROPIC_API_KEY"):
        print("Set ANTHROPIC_API_KEY (in your shell or .env), or use --dry-run.", file=sys.stderr)
        return 2

    try:
        prompt = build_prompt(get_report(args), args.question)
    except requests.RequestException as exc:
        print(f"Could not reach the server: {type(exc).__name__}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"--- SYSTEM ---\n{SYSTEM_PROMPT}\n\n--- USER ---\n{prompt}")
        return 0

    import anthropic

    try:
        print(ask_claude(prompt))
    except anthropic.AuthenticationError:
        print("Anthropic rejected the API key.", file=sys.stderr)
        return 1
    except anthropic.APIStatusError as exc:
        print(f"Anthropic API error {exc.status_code}: {exc.message}", file=sys.stderr)
        return 1
    except anthropic.APIConnectionError:
        print("Could not connect to the Anthropic API.", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
