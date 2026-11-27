import os
import shutil
import subprocess
import json
import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "opencode/deepseek-v4.1-flash-free"

COMMON_MODELS = [
    {"id": "auto", "name": "Automatic (OpenCode)", "is_default": True, "provider": "OpenCode"},
    {"id": "opencode/deepseek-v4.1-flash-free", "name": "DeepSeek v4.1 Flash (Free)", "is_default": False, "provider": "OpenCode"},
    {"id": "opencode/beam-free", "name": "Beam (Free)", "is_default": False, "provider": "OpenCode"},
    {"id": "opencode/flint-40b-free", "name": "Flint 40B (Free)", "is_default": False, "provider": "OpenCode"},
    {"id": "opencode/mimo-v2.6-flash-free", "name": "Mimo v2.6 Flash (Free)", "is_default": False, "provider": "OpenCode"},
    {"id": "opencode/nemotron-3.5-lightning-free", "name": "Nemotron 3.5 Lightning (Free)", "is_default": False, "provider": "OpenCode"},
]


class OpenCodeService:
    """
    Adapter service for OpenCode CLI (v2.x).
    Allows executing prompts, generating emails, qualifying leads,
    and powering the chatbot using any OpenCode model.
    """

    _cached_models: Optional[List[Dict]] = None
    _last_error: str = ""

    @classmethod
    def get_binary_path(cls) -> Optional[str]:
        # 1. Standard PATH
        which_path = shutil.which("opencode")
        if which_path and os.path.exists(which_path) and os.access(which_path, os.X_OK):
            return which_path

        # 2. Known common locations
        candidates = [
            os.path.expanduser("~/.npm-global/bin/opencode"),
            "/usr/local/bin/opencode",
            "/usr/bin/opencode",
            os.path.expanduser("~/.opencode/bin/opencode"),
        ]
        for path in candidates:
            if os.path.exists(path) and os.access(path, os.X_OK):
                return path

        return None

    @classmethod
    def is_available(cls) -> bool:
        return cls.get_binary_path() is not None

    @classmethod
    def list_models(cls) -> List[Dict]:
        """
        Queries `opencode models` CLI or returns structured list of available models.
        """
        if cls._cached_models:
            return cls._cached_models

        binary = cls.get_binary_path()
        if not binary:
            return COMMON_MODELS

        try:
            res = subprocess.run(
                [binary, "models"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if res.returncode == 0 and res.stdout.strip():
                lines = [line.strip() for line in res.stdout.strip().splitlines() if line.strip()]
                models_list = [
                    {"id": "auto", "name": "Automatic (OpenCode)", "is_default": True, "provider": "OpenCode"}
                ]
                for line in lines:
                    # Clean display name
                    display = line.replace("opencode/", "").replace("-free", " (Free)").replace("-", " ").title()
                    models_list.append({
                        "id": line,
                        "name": display,
                        "is_default": False,
                        "provider": "OpenCode"
                    })
                cls._cached_models = models_list
                return models_list
        except Exception as e:
            logger.debug("Failed to query opencode models: %s", e)

        cls._cached_models = COMMON_MODELS
        return COMMON_MODELS

    @classmethod
    def get_last_error(cls) -> str:
        return cls._last_error

    @classmethod
    def generate_completion(
        cls,
        prompt: str,
        model: Optional[str] = None,
        variant: Optional[str] = None,
        system_instruction: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 500,
        timeout: int = 60
    ) -> str:
        """
        Runs `opencode run --model <model> --format json "<prompt>"` in /tmp
        with variant and thinking block support, and extracts the generated response.
        """
        cls._last_error = ""
        binary = cls.get_binary_path()
        if not binary:
            cls._last_error = "OpenCode CLI binary not found on system PATH."
            logger.warning(cls._last_error)
            return ""

        # Normalize model selection
        chosen_model = model
        if not chosen_model or chosen_model in ("auto", "Automatic (OpenCode)", "OpenCode"):
            chosen_model = DEFAULT_MODEL

        # Apply variant styling instructions into the prompt context
        style_hints = []
        if variant == "fast":
            style_hints.append("Tone & Constraints: Ultra-concise, direct to the point, minimal fluff, under 80 words.")
        elif variant == "creative":
            style_hints.append("Tone & Constraints: Highly creative, persuasive copywriting with an intriguing psychological hook.")
        elif variant == "precise":
            style_hints.append("Tone & Constraints: Strict, factual, analytical tone with high data accuracy.")
        elif variant == "thinking":
            style_hints.append("Tone & Constraints: Think carefully and deliver a thorough, structured, high-conversion response.")

        combined_system = []
        if system_instruction:
            combined_system.append(system_instruction.strip())
        if style_hints:
            combined_system.append(" ".join(style_hints))

        full_message = prompt.strip()
        if combined_system:
            full_message = f"{full_message}\n\n({' '.join(combined_system)})"

        cmd = [
            binary,
            "run",
            "--model", chosen_model,
            "--format", "json",
            "--archived",
        ]

        # Only pass --thinking if requested
        if variant == "thinking":
            cmd.append("--thinking")

        cmd.append(full_message)

        try:
            # Run in /tmp to prevent OpenCode from indexing the repository workspace or firing local file tools
            res = subprocess.run(
                cmd,
                cwd="/tmp",
                capture_output=True,
                text=True,
                timeout=timeout
            )
            if res.returncode != 0:
                err_msg = (res.stderr or res.stdout or "").strip()
                cls._last_error = f"OpenCode returned exit code {res.returncode}: {err_msg}"
                logger.warning(cls._last_error)
                return ""

            # Parse JSON stream
            output_parts = []
            for line in res.stdout.splitlines():
                line = line.strip()
                if not line or not line.startswith("{"):
                    continue
                try:
                    data = json.loads(line)
                    if data.get("type") == "text":
                        part = data.get("part", {})
                        text_chunk = part.get("text", "") or data.get("text", "")
                        if text_chunk:
                            output_parts.append(text_chunk)
                except Exception:
                    continue

            result = "".join(output_parts).strip()
            if not result and res.stdout.strip():
                # Fallback if text wasn't in type:text chunks
                clean_lines = [l for l in res.stdout.splitlines() if not l.startswith("{")]
                result = "\n".join(clean_lines).strip()

            if not result:
                cls._last_error = "OpenCode completed successfully but returned an empty response body."

            return result

        except subprocess.TimeoutExpired:
            cls._last_error = f"OpenCode timed out after {timeout} seconds."
            logger.warning(cls._last_error)
            return ""
        except Exception as e:
            cls._last_error = f"OpenCode execution error: {str(e)}"
            logger.error(cls._last_error)
            return ""

    @classmethod
    def predict_decision(
        cls,
        state: str,
        question: str,
        options: list,
        model: Optional[str] = None,
        fallback: Optional[str] = None
    ) -> str:
        """
        Uses OpenCode to select the best option from `options`.
        """
        options_str = ", ".join(f'"{opt}"' for opt in options)
        prompt = (
            f"Context: {state[:600]}\n"
            f"Question: {question}\n"
            f"Options: [{options_str}]\n"
            "Return ONLY the exact matching option from the options list, nothing else."
        )

        response = cls.generate_completion(prompt, model=model, timeout=20)
        clean_resp = response.strip().strip('"').strip("'").lower()

        for opt in options:
            if opt.lower() == clean_resp or opt.lower() in clean_resp:
                return opt

        return fallback or (options[0] if options else "unknown")
