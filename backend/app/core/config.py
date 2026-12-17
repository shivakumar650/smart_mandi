import re
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Smart Mandi API"
    app_env: str = "development"
    cors_origins: str = "http://localhost:5173"
    database_url: str = "postgresql+psycopg://mandi:mandi_dev_only@localhost:5432/smart_mandi"
    jwt_secret_key: str = "development-only-change-this-secret-before-deploying"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    upload_max_bytes: int = 4 * 1024 * 1024
    model_dir: str = str(Path(__file__).resolve().parent.parent / "ml_models")
    demo_tools: bool = False
    demo_farmer_mobile: str = "9000000001"
    login_attempt_limit: int = 5
    login_attempt_window_seconds: int = 900
    sms_provider: str = ""
    sms_api_key: str = ""
    whatsapp_enabled: bool = False
    whatsapp_test_mode: bool = False
    whatsapp_test_recipient: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_template_name: str = ""
    whatsapp_template_language: str = ""
    whatsapp_graph_api_version: str = "v27.0"
    whatsapp_default_country_code: str = "91"
    public_app_url: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def sqlalchemy_url(self) -> str:
        """Hosted Postgres providers hand out postgres:// URLs; SQLAlchemy needs the driver named."""
        for prefix in ("postgresql+psycopg://", "postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                return "postgresql+psycopg://" + self.database_url[len(prefix):]
        return self.database_url

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def whatsapp_configured(self) -> bool:
        if not self.whatsapp_enabled or not self.whatsapp_phone_number_id or not self.whatsapp_access_token:
            return False
        if self.whatsapp_test_mode:
            return bool(self.whatsapp_test_recipient)
        return bool(self.whatsapp_template_name and self.whatsapp_template_language)

    def validate_security_settings(self) -> None:
        if self.app_env.lower() == "production" and self.demo_tools:
            raise ValueError("DEMO_TOOLS must be false in production")
        if self.app_env.lower() == "production" and (
            self.jwt_secret_key.startswith("development-only") or self.jwt_secret_key.startswith("replace-this")
        ):
            raise ValueError("JWT_SECRET_KEY must be changed when APP_ENV=production")
        if len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 characters")
        if self.whatsapp_test_mode and self.app_env.lower() == "production":
            raise ValueError("WHATSAPP_TEST_MODE must be false in production")
        if self.whatsapp_test_mode and not self.whatsapp_enabled:
            raise ValueError("WHATSAPP_ENABLED must be true when WHATSAPP_TEST_MODE is enabled")
        if self.whatsapp_enabled:
            required = {
                "WHATSAPP_PHONE_NUMBER_ID": self.whatsapp_phone_number_id,
                "WHATSAPP_ACCESS_TOKEN": self.whatsapp_access_token,
            }
            if self.whatsapp_test_mode:
                required["WHATSAPP_TEST_RECIPIENT"] = self.whatsapp_test_recipient
                digits = "".join(character for character in self.whatsapp_test_recipient if character.isdigit())
                if self.whatsapp_test_recipient and (
                    not re.fullmatch(r"\+?[\d\s().-]+", self.whatsapp_test_recipient.strip())
                    or not 8 <= len(digits) <= 15
                ):
                    raise ValueError("WHATSAPP_TEST_RECIPIENT must be a valid phone number")
            else:
                required["WHATSAPP_TEMPLATE_NAME"] = self.whatsapp_template_name
                required["WHATSAPP_TEMPLATE_LANGUAGE"] = self.whatsapp_template_language
            missing = [name for name, value in required.items() if not value]
            if missing:
                raise ValueError(f"WhatsApp is enabled but required settings are missing: {', '.join(missing)}")
            if (
                not self.whatsapp_test_mode
                and self.app_env.lower() == "production"
                and not self.public_app_url.startswith("https://")
            ):
                raise ValueError("PUBLIC_APP_URL must use HTTPS when WhatsApp is enabled in production")


settings = Settings()

