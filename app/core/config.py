from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_ADMIN_NUMBER: str = ""
    WHATSAPP_ADMIN_TEMPLATE: str = ""
    WHATSAPP_CUSTOMER_TEMPLATE: str = ""
    WHATSAPP_TEMPLATE_LANGUAGE: str = "en_US"
    WHATSAPP_GRAPH_API_VERSION: str = "v27.0"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8"
    )


settings = Settings()
