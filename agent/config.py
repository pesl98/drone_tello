"""Settings from environment variables or a .env file (never committed)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass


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
