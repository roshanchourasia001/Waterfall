"""Interactive launcher and CLI entrypoint for the model-agnostic Waterfall PC Agent."""

import argparse
import asyncio
import getpass
import logging
import time

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("waterfall")

from waterfall.config import WaterfallConfig
from waterfall.overlay import GlowingCursorOverlay


def prompt_provider_settings(config: WaterfallConfig) -> tuple[str, str, str, str | None, bool]:
    """Let the user choose any LLM provider and enter their API key at startup."""
    print("\n=== Waterfall PC Agent — Model Setup ===")
    print("1. Gemini (Live Voice + Screen Stream)")
    print("2. Gemini (Text / Standard API)")
    print("3. OpenAI (GPT)")
    print("4. Groq (Fast Llama)")
    print("5. OpenRouter (Any Model)")
    print("6. Local Ollama (Llama / Qwen — Free, No API Key)")

    choice = input("Select provider [1-6] (default 1): ").strip() or "1"
    mapping = {
        "1": ("gemini", "gemini-3.5-flash", None, True),
        "2": ("gemini", "gemini-3.5-flash", None, False),
        "3": ("openai", "gpt-4o", None, False),
        "4": ("groq", "llama-3.3-70b-versatile", "https://api.groq.com/openai/v1", False),
        "5": ("openrouter", "meta-llama/llama-3.3-70b-instruct", "https://openrouter.ai/api/v1", False),
        "6": ("ollama", "llama3.1", "http://localhost:11434/v1", False),
    }
    provider, default_model, base_url, use_live = mapping.get(choice, mapping["1"])

    model = input(f"Model name (default '{default_model}'): ").strip() or default_model
    api_key = ""
    if provider != "ollama":
        entered = getpass.getpass(f"Enter {provider.upper()} API key (leave blank to use .env): ").strip()
        api_key = entered or config.api_key

    return provider, api_key, model, base_url, use_live


def main() -> None:
    parser = argparse.ArgumentParser(description="Waterfall — Model-Agnostic Jarvis PC Agent")
    parser.add_argument(
        "--demo-overlay",
        action="store_true",
        help="Preview the Skydive-style glowing, color-shifting cursor overlay without an API key.",
    )
    parser.add_argument("--provider", default="", help="Provider: gemini, openai, groq, openrouter, ollama")
    parser.add_argument("--model", default="", help="Model name override")
    parser.add_argument("--live", action="store_true", help="Use Gemini Live audio+screen streaming")
    args = parser.parse_args()

    if args.demo_overlay:
        logger.info("Starting Waterfall glowing cursor overlay demo (press Ctrl+C to stop)...")
        overlay = GlowingCursorOverlay()
        overlay.start()
        overlay.set_target(active=True)
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            overlay.stop()
        return

    from waterfall.agent import WaterfallAgent

    config = WaterfallConfig()
    if args.provider:
        provider, api_key, model, base_url, use_live = (
            args.provider,
            config.api_key,
            args.model or config.model,
            None,
            args.live,
        )
    else:
        provider, api_key, model, base_url, use_live = prompt_provider_settings(config)

    agent = WaterfallAgent(
        config=config,
        provider_name=provider,
        api_key=api_key,
        model=model,
        base_url=base_url,
    )

    try:
        if use_live and provider == "gemini":
            asyncio.run(agent.run_gemini_live())
        else:
            agent.run_text_loop()
    except KeyboardInterrupt:
        logger.info("Waterfall stopped by user.")


if __name__ == "__main__":
    main()
