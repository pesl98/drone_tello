"""Settings from environment variables or a .env file (never committed)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"

try:
    from dotenv import load_dotenv
    load_dotenv(ENV_FILE, override=True)
except ImportError:
    pass

KEY_VARS = {"anthropic": "ANTHROPIC_API_KEY", "openrouter": "OPENROUTER_API_KEY"}


def get_key(provider):
    """The API key for a provider, or a clear error saying how to set it."""
    var = KEY_VARS.get(provider)
    if var is None:
        return None
    val = (os.getenv(var) or "").strip().strip('"').strip("'")
    if val:
        return val
    hint = ""
    if not ENV_FILE.exists():
        if (ROOT / ".env.txt").exists():
            hint = " Your file is named .env.txt (Notepad adds .txt): rename it to .env."
        else:
            hint = f" No .env file found in {ROOT}."
    raise RuntimeError(f"{var} is empty. Put {var}=your-key in {ENV_FILE} and restart app.py.{hint}")


def key_status():
    """Which keys are set (never the values)."""
    return {p: bool((os.getenv(v) or "").strip()) for p, v in KEY_VARS.items()}


def _bool(name, default=False):
    v = os.getenv(name)
    return default if v is None else v.strip().lower() in {"1", "true", "yes", "on"}


DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-5",
    "openrouter": "anthropic/claude-opus-5.5",
    "ollama": "qwen2.5vl:7b",
    "mock": "mock",
}


@dataclass
class Settings:
    provider: str = field(default_factory=lambda: os.getenv("PROVIDER", "anthropic"))
    model: str = field(default_factory=lambda: os.getenv("MODEL", ""))
    effort: str = field(default_factory=lambda: os.getenv("EFFORT", "low"))
    verify: str = field(default_factory=lambda: os.getenv("VERIFY", "any"))  # matcher | model | any
    max_steps: int = field(default_factory=lambda: int(os.getenv("MAX_STEPS", "40")))
    dry_run: bool = field(default_factory=lambda: _bool("DRY_RUN", False))
    use_depth: bool = field(default_factory=lambda: _bool("USE_DEPTH", True))
    fake_drone: bool = field(default_factory=lambda: _bool("FAKE_DRONE", False))
    min_clearance_m: float = field(default_factory=lambda: float(os.getenv("MIN_CLEARANCE_M", "0.35")))
    max_height_cm: int = field(default_factory=lambda: int(os.getenv("MAX_HEIGHT_CM", "200")))
    min_battery: int = field(default_factory=lambda: int(os.getenv("MIN_BATTERY", "20")))
    openrouter_base: str = field(default_factory=lambda: os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"))
    ollama_base: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"))

    def model_name(self):
        return self.model or DEFAULT_MODELS.get(self.provider, "")
