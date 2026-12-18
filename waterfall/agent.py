"""Model-agnostic Waterfall harness supporting both Gemini Live and any LLM provider."""

import asyncio
import inspect
import io
import json
from typing import Any, Callable

import mss
from PIL import Image
from loguru import logger

from waterfall.config import SYSTEM_PROMPT, WaterfallConfig
from waterfall.overlay import GlowingCursorOverlay
from waterfall.providers import build_provider
from waterfall.safety import SafetyGate
from waterfall.tools import WaterfallTools


def capture_screen_jpeg(max_width: int = 1280) -> bytes:
    """Capture the primary monitor as a resized JPEG byte payload."""
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.rgb)
        if img.width > max_width:
            ratio = max_width / float(img.width)
            img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=65)
        return buf.getvalue()


def _callable_to_openai_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    """Build an OpenAI-style JSON tool schema from a Python method signature."""
    sig = inspect.signature(fn)
    properties: dict[str, Any] = {}
    required: list[str] = []
    type_map = {int: "integer", float: "number", bool: "boolean", str: "string"}

    for param_name, param in sig.parameters.items():
        json_type = type_map.get(param.annotation, "string")
        properties[param_name] = {"type": json_type}
        if param.default is inspect.Parameter.empty:
            required.append(param_name)

    return {
        "type": "function",
        "function": {
            "name": fn.__name__,
            "description": (fn.__doc__ or "").strip(),
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


class WaterfallAgent:
    """Orchestrates any LLM backend with Waterfall's OS tools, safety gate, and glowing overlay."""

    def __init__(
        self,
        config: WaterfallConfig,
        provider_name: str = "gemini",
        api_key: str = "",
        model: str = "",
        base_url: str | None = None,
    ):
        self.config = config
        self.provider_name = provider_name.strip().lower()
        self.api_key = api_key or config.api_key
        self.model = model or config.model
        self.base_url = base_url

        self.overlay = GlowingCursorOverlay()
        self.safety = SafetyGate()
        self.tools = WaterfallTools(safety=self.safety, overlay=self.overlay)

        self._tool_map: dict[str, Callable[..., Any]] = {
            "open_app": self.tools.open_app,
            "open_folder": self.tools.open_folder,
            "write_and_open_note": self.tools.write_and_open_note,
            "delete_path": self.tools.delete_path,
            "click_at": self.tools.click_at,
            "type_text": self.tools.type_text,
            "set_volume": self.tools.set_volume,
            "set_brightness": self.tools.set_brightness,
            "disconnect_wifi": self.tools.disconnect_wifi,
            "power_action": self.tools.power_action,
        }
        self._tool_schemas = [_callable_to_openai_schema(fn) for fn in self._tool_map.values()]

    def _execute_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        fn = self._tool_map.get(name)
        if fn is None:
            return {"status": "error", "message": f"Unknown tool: {name}"}
        try:
            logger.info(f"Executing tool '{name}' with args={args}")
            return fn(**args)
        except Exception as exc:
            logger.exception(f"Tool '{name}' failed")
            return {"status": "error", "message": str(exc)}

    def run_text_loop(self) -> None:
        """Run Waterfall's model-agnostic agent loop in interactive CLI mode."""
        provider = build_provider(
            provider_name=self.provider_name,
            api_key=self.api_key,
            model=self.model,
            base_url=self.base_url,
            tool_callables=list(self._tool_map.values()),
        )
        self.overlay.start()
        self.overlay.set_target(active=True)

        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        print(f"\nWaterfall ready [{self.provider_name} / {self.model}]. Type 'exit' to quit.")

        try:
            while True:
                user_text = input("\nYou > ").strip()
                if not user_text:
                    continue
                if user_text.lower() in ("exit", "quit"):
                    break

                messages.append({"role": "user", "content": user_text})
                for _ in range(8):  # max tool steps per turn
                    reply = provider.chat_with_tools(messages, self._tool_schemas)
                    if not reply.tool_calls:
                        print(f"Waterfall > {reply.text}")
                        messages.append({"role": "assistant", "content": reply.text})
                        break

                    for call in reply.tool_calls:
                        result = self._execute_tool(call["name"], call["args"])
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call["id"],
                                "name": call["name"],
                                "content": json.dumps(result),
                            }
                        )
        finally:
            self.overlay.stop()

    async def run_gemini_live(self) -> None:
        """Start the glowing overlay and run a Gemini Live bidirectional audio + screen session."""
        from google import genai
        from google.genai import types
        import numpy as np
        import sounddevice as sd

        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is required for Gemini Live mode.")

        client = genai.Client(api_key=self.api_key)
        self.overlay.start()
        self.overlay.set_target(active=True)

        declarations = [
            types.FunctionDeclaration.from_callable(client=client, callable=fn)
            for fn in self._tool_map.values()
        ]
        live_config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=types.Content(parts=[types.Part(text=SYSTEM_PROMPT)]),
            tools=[types.Tool(function_declarations=declarations)],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self.config.voice_name)
                )
            ),
        )

        logger.info(f"Connecting to Gemini Live ({self.model})...")
        async with client.aio.live.connect(model=self.model, config=live_config) as session:
            loop = asyncio.get_running_loop()
            audio_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=32)

            def mic_callback(indata, frames, time_info, status):
                pcm = (indata[:, 0] * 32767).astype(np.int16).tobytes()
                loop.call_soon_threadsafe(audio_queue.put_nowait, pcm)

            async def send_audio_loop() -> None:
                with sd.InputStream(
                    samplerate=self.config.audio_sample_rate,
                    channels=self.config.audio_channels,
                    dtype="float32",
                    blocksize=1024,
                    callback=mic_callback,
                ):
                    while True:
                        chunk = await audio_queue.get()
                        await session.send(
                            input={"media_chunks": [types.Blob(data=chunk, mime_type="audio/pcm")]}
                        )

            async def send_screen_loop() -> None:
                interval = 1.0 / max(0.5, self.config.screen_fps)
                while True:
                    frame = await asyncio.to_thread(capture_screen_jpeg)
                    await session.send(
                        input={"media_chunks": [types.Blob(data=frame, mime_type="image/jpeg")]}
                    )
                    await asyncio.sleep(interval)

            async def receive_loop() -> None:
                out_stream = sd.OutputStream(samplerate=24000, channels=1, dtype="int16")
                out_stream.start()
                try:
                    async for response in session.receive():
                        sc = response.server_content
                        if sc and sc.model_turn:
                            for part in sc.model_turn.parts:
                                if part.inline_data and part.inline_data.data:
                                    samples = np.frombuffer(part.inline_data.data, dtype=np.int16)
                                    out_stream.write(samples)
                        if sc and sc.output_transcription:
                            logger.info(f"Waterfall: {sc.output_transcription.text}")

                        if response.tool_call:
                            replies = []
                            for fc in response.tool_call.function_calls:
                                result = await asyncio.to_thread(self._execute_tool, fc.name, dict(fc.args or {}))
                                replies.append(
                                    types.FunctionResponse(name=fc.name, id=fc.id, response={"result": result})
                                )
                            await session.send_tool_response(function_responses=replies)
                finally:
                    out_stream.stop()
                    out_stream.close()

            await asyncio.gather(send_audio_loop(), send_screen_loop(), receive_loop())
