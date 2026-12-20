from typing import Literal

from pydantic import BaseModel, model_validator

from app.models.graph.interrupts import InterruptPolicy


class ChatModelSettings(BaseModel):
    provider: Literal[
        "auto",
        "gemini",
        "groq",
        "openrouter",
        "ollama",
        "demo",
    ] = "auto"
    primary_model: str = "gemini-3.5-flash-lite"
    secondary_model: str = "gemini-3.5-flash-lite-lite"
    llm_api_key: str | None = None
    max_tokens: int = 8_192


class ChatbotRequest(BaseModel):
    content: str
    interrupt_policy: InterruptPolicy = "never"
    tables_schema_xml: str | None = None
    connection_id: str | None = None
    mode: Literal[
        "generate", "explain", "optimize"
    ] = "generate"
    chat_model_settings: ChatModelSettings = (
        ChatModelSettings()
    )

    @model_validator(mode="after")
    def check_schema_source(self) -> "ChatbotRequest":
        if (
            not self.tables_schema_xml
            and not self.connection_id
        ):
            raise ValueError(
                "Either tables_schema_xml or "
                "connection_id must be provided"
            )
        return self


class ChatbotResumeRequest(BaseModel):
    query: str
    reason: str | None = None
    tables_schema_xml: str | None = None
    connection_id: str | None = None
    chat_model_settings: ChatModelSettings = (
        ChatModelSettings()
    )
