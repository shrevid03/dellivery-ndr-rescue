"""Settings come from environment variables. .env.example lists all of them."""
import os


def _flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


class Settings:
    def __init__(self) -> None:
        self.tms_base_url = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
        self.tms_api_key = os.getenv("TMS_API_KEY", "")
        # The documented limit is 30 a minute. Staying under it leaves room for clock differences.
        self.tms_rate_per_min = _int("TMS_RATE_PER_MIN", 28)
        self.tms_timeout_s = _int("TMS_TIMEOUT_S", 8)
        # How long a customer waits for a write before it moves to the background queue.
        self.tms_inline_budget_s = _int("TMS_INLINE_BUDGET_S", 40)

        self.database_url = os.getenv("DATABASE_URL", "sqlite:///data/ndr.db")

        self.eval_hooks = _flag("EVAL_HOOKS_ENABLED")
        self.console_password = os.getenv("CONSOLE_PASSWORD", "")
        self.session_secret = os.getenv("SESSION_SECRET", "")
        self.public_url = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
        self.webhook_token = os.getenv("WEBHOOK_TOKEN", "")

        self.poll_enabled = _flag("POLL_ENABLED", True)
        self.poll_interval_s = _int("POLL_INTERVAL_S", 300)
        # Chats we open in total. 40 keeps the public demo readable. A pilot sets 0, which means no total.
        self.auto_contact_limit = _int("AUTO_CONTACT_LIMIT", 40)
        # Chats waiting on a customer at one time. As they finish, the next failures are contacted.
        self.max_open_chats = _int("MAX_OPEN_CHATS", 300)

        self.reminder_after_min = _int("REMINDER_AFTER_MIN", 45)
        self.handoff_after_min = _int("HANDOFF_AFTER_MIN", 45)
        # After the reminder, ring the customer once before the desk takes over.
        self.voice_enabled = _flag("VOICE_ENABLED", True)
        self.call_rings_s = _int("CALL_RINGS_S", 60)
        self.quiet_from = _int("QUIET_FROM_HOUR", 21)
        self.quiet_to = _int("QUIET_TO_HOUR", 8)

        # none | gemini | anthropic | openai (any OpenAI-compatible endpoint, set LLM_BASE_URL)
        self.llm_provider = os.getenv("LLM_PROVIDER", "none").lower()
        self.llm_api_key = os.getenv("LLM_API_KEY", "")
        self.llm_base_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
        self.llm_model = os.getenv("LLM_MODEL", "")
        self.llm_usd_in = float(os.getenv("LLM_USD_PER_M_INPUT") or (0.3 if self.llm_provider == "gemini" else 4.0))
        self.llm_usd_out = float(os.getenv("LLM_USD_PER_M_OUTPUT") or (2.5 if self.llm_provider == "gemini" else 20.0))
        self.inr_per_usd = float(os.getenv("INR_PER_USD") or 90)
        self.whatsapp_inr_per_msg = float(os.getenv("WHATSAPP_INR_PER_MESSAGE") or 0.145)


settings = Settings()
