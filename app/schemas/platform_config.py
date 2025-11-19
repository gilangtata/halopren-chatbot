"""
Platform Configuration Schemas

Pydantic schemas for platform configuration management.
Supports Telegram, WhatsApp, and other messaging platforms.

Requirements: 18.7
"""

from typing import Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, validator, SecretStr


# ============================================================================
# Telegram Configuration
# ============================================================================

class TelegramConfigCreate(BaseModel):
    """Schema for creating Telegram configuration."""
    
    bot_token: SecretStr = Field(
        ...,
        description="Telegram bot token from @BotFather",
        example="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
    )
    webhook_secret: Optional[SecretStr] = Field(
        None,
        description="Secret token for webhook verification (recommended)",
        example="my-secret-token-12345"
    )
    
    @validator("bot_token")
    def validate_bot_token(cls, v):
        """Validate bot token format."""
        token_str = v.get_secret_value()
        if not token_str or ":" not in token_str:
            raise ValueError("Invalid bot token format. Expected format: <bot_id>:<token>")
        return v
    
    class Config:
        json_schema_extra = {
            "example": {
                "bot_token": "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
                "webhook_secret": "my-secret-token-12345"
            }
        }


class TelegramConfigUpdate(BaseModel):
    """Schema for updating Telegram configuration."""
    
    bot_token: Optional[SecretStr] = Field(
        None,
        description="Telegram bot token from @BotFather"
    )
    webhook_secret: Optional[SecretStr] = Field(
        None,
        description="Secret token for webhook verification"
    )
    
    @validator("bot_token")
    def validate_bot_token(cls, v):
        """Validate bot token format."""
        if v is not None:
            token_str = v.get_secret_value()
            if not token_str or ":" not in token_str:
                raise ValueError("Invalid bot token format. Expected format: <bot_id>:<token>")
        return v


class TelegramConfigResponse(BaseModel):
    """Schema for Telegram configuration response."""
    
    bot_token_preview: str = Field(
        ...,
        description="Preview of bot token (first 10 chars + ...)",
        example="123456:ABC..."
    )
    webhook_secret_configured: bool = Field(
        ...,
        description="Whether webhook secret is configured"
    )
    webhook_url: str = Field(
        ...,
        description="Webhook URL for this project",
        example="https://api.example.com/api/v1/webhooks/telegram/1"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "bot_token_preview": "123456:ABC...",
                "webhook_secret_configured": True,
                "webhook_url": "https://api.example.com/api/v1/webhooks/telegram/1"
            }
        }


# ============================================================================
# WhatsApp Configuration
# ============================================================================

class WhatsAppConfigCreate(BaseModel):
    """Schema for creating WhatsApp configuration."""
    
    phone_number_id: str = Field(
        ...,
        description="WhatsApp Business phone number ID",
        example="123456789012345"
    )
    access_token: SecretStr = Field(
        ...,
        description="WhatsApp Business API access token",
        example="EAABsbCS1iHgBAOZCxqJZC..."
    )
    verify_token: SecretStr = Field(
        ...,
        description="Custom verification token for webhook setup",
        example="my-verify-token-12345"
    )
    
    @validator("phone_number_id")
    def validate_phone_number_id(cls, v):
        """Validate phone number ID format."""
        if not v or not v.isdigit():
            raise ValueError("Phone number ID must be numeric")
        return v
    
    class Config:
        json_schema_extra = {
            "example": {
                "phone_number_id": "123456789012345",
                "access_token": "EAABsbCS1iHgBAOZCxqJZC...",
                "verify_token": "my-verify-token-12345"
            }
        }


class WhatsAppConfigUpdate(BaseModel):
    """Schema for updating WhatsApp configuration."""
    
    phone_number_id: Optional[str] = Field(
        None,
        description="WhatsApp Business phone number ID"
    )
    access_token: Optional[SecretStr] = Field(
        None,
        description="WhatsApp Business API access token"
    )
    verify_token: Optional[SecretStr] = Field(
        None,
        description="Custom verification token for webhook setup"
    )
    
    @validator("phone_number_id")
    def validate_phone_number_id(cls, v):
        """Validate phone number ID format."""
        if v is not None and (not v or not v.isdigit()):
            raise ValueError("Phone number ID must be numeric")
        return v


class WhatsAppConfigResponse(BaseModel):
    """Schema for WhatsApp configuration response."""
    
    phone_number_id: str = Field(
        ...,
        description="WhatsApp Business phone number ID"
    )
    access_token_preview: str = Field(
        ...,
        description="Preview of access token (first 10 chars + ...)",
        example="EAABsbCS1i..."
    )
    verify_token_configured: bool = Field(
        ...,
        description="Whether verify token is configured"
    )
    webhook_url: str = Field(
        ...,
        description="Webhook URL for this project",
        example="https://api.example.com/api/v1/webhooks/whatsapp/1"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "phone_number_id": "123456789012345",
                "access_token_preview": "EAABsbCS1i...",
                "verify_token_configured": True,
                "webhook_url": "https://api.example.com/api/v1/webhooks/whatsapp/1"
            }
        }


# ============================================================================
# Generic Platform Configuration
# ============================================================================

PlatformType = Literal["telegram", "whatsapp"]


class PlatformConfigRequest(BaseModel):
    """Generic platform configuration request."""
    
    platform: PlatformType = Field(
        ...,
        description="Platform type"
    )
    config: Dict[str, Any] = Field(
        ...,
        description="Platform-specific configuration"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "platform": "telegram",
                "config": {
                    "bot_token": "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
                    "webhook_secret": "my-secret-token-12345"
                }
            }
        }


class PlatformConfigResponse(BaseModel):
    """Generic platform configuration response."""
    
    platform: PlatformType = Field(
        ...,
        description="Platform type"
    )
    configured: bool = Field(
        ...,
        description="Whether platform is configured"
    )
    webhook_url: str = Field(
        ...,
        description="Webhook URL for this platform"
    )
    config_preview: Dict[str, Any] = Field(
        ...,
        description="Preview of configuration (sensitive data masked)"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "platform": "telegram",
                "configured": True,
                "webhook_url": "https://api.example.com/api/v1/webhooks/telegram/1",
                "config_preview": {
                    "bot_token_preview": "123456:ABC...",
                    "webhook_secret_configured": True
                }
            }
        }


class AllPlatformsConfigResponse(BaseModel):
    """Response with all platform configurations."""
    
    telegram: Optional[TelegramConfigResponse] = Field(
        None,
        description="Telegram configuration"
    )
    whatsapp: Optional[WhatsAppConfigResponse] = Field(
        None,
        description="WhatsApp configuration"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "telegram": {
                    "bot_token_preview": "123456:ABC...",
                    "webhook_secret_configured": True,
                    "webhook_url": "https://api.example.com/api/v1/webhooks/telegram/1"
                },
                "whatsapp": None
            }
        }


# ============================================================================
# Platform Health Check
# ============================================================================

class PlatformHealthResponse(BaseModel):
    """Platform health check response."""
    
    platform: PlatformType = Field(
        ...,
        description="Platform type"
    )
    configured: bool = Field(
        ...,
        description="Whether platform is configured"
    )
    healthy: bool = Field(
        ...,
        description="Whether platform adapter is healthy"
    )
    details: Optional[Dict[str, Any]] = Field(
        None,
        description="Additional health check details"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "platform": "telegram",
                "configured": True,
                "healthy": True,
                "details": {
                    "bot_username": "my_rag_bot",
                    "bot_name": "My RAG Bot"
                }
            }
        }
