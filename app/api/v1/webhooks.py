"""
Platform Webhook Endpoints

Provides webhook endpoints for messaging platform integrations.
Supports Telegram, WhatsApp, and other messaging platforms.

Features:
- Webhook signature verification
- Asynchronous message processing
- Platform-specific payload parsing
- Error handling and logging

Requirements: 18.2, 18.3, 18.6
"""

import logging
import asyncio
from typing import Dict, Any, Optional

from fastapi import APIRouter, Depends, Request, Response, HTTPException, status, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.errors import (
    ResourceNotFoundException,
    ValidationException,
    PlatformError,
)
from app.models.project import Project
from app.repositories.project_repository import ProjectRepository
from app.services.platforms.telegram_adapter import TelegramAdapter
from app.services.platforms.whatsapp_adapter import WhatsAppAdapter
from app.services.platforms.message_handler import MessageHandler
from app.services.platforms.base import PlatformMessage
from app.services.llm.factory import get_llm_service
from app.services.retrieval_service import VectorRetrievalService
from app.services.conversation_service import ConversationService
from app.services.generation_service import GenerationService
from app.core.rate_limit import limiter, rate_limit_webhook

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


# ============================================================================
# Helper Functions
# ============================================================================

async def get_project_by_id(
    project_id: int,
    db: AsyncSession
) -> Project:
    """
    Get project by ID.
    
    Args:
        project_id: Project ID
        db: Database session
    
    Returns:
        Project: Project instance
    
    Raises:
        ResourceNotFoundException: If project not found
        ValidationException: If project is inactive
    """
    project_repo = ProjectRepository(db)
    project = await project_repo.get_by_id(project_id)
    
    if not project:
        raise ResourceNotFoundException(
            resource="Project",
            resource_id=str(project_id)
        )
    
    if not project.is_active:
        raise ValidationException(
            message="Project is not active",
            details={"project_id": project_id}
        )
    
    return project


def get_telegram_adapter(project: Project) -> TelegramAdapter:
    """
    Create Telegram adapter from project configuration.
    
    Args:
        project: Project instance
    
    Returns:
        TelegramAdapter: Configured Telegram adapter
    
    Raises:
        ValidationException: If Telegram credentials not configured
    """
    # Get Telegram configuration from project config
    telegram_config = project.config.get("telegram", {})
    
    bot_token = telegram_config.get("bot_token")
    webhook_secret = telegram_config.get("webhook_secret")
    
    if not bot_token:
        raise ValidationException(
            message="Telegram bot token not configured for this project",
            details={
                "project_id": project.id,
                "project_slug": project.slug,
                "help": "Configure Telegram credentials in project settings"
            }
        )
    
    return TelegramAdapter(
        bot_token=bot_token,
        webhook_secret=webhook_secret
    )


def get_whatsapp_adapter(project: Project) -> WhatsAppAdapter:
    """
    Create WhatsApp adapter from project configuration.
    
    Args:
        project: Project instance
    
    Returns:
        WhatsAppAdapter: Configured WhatsApp adapter
    
    Raises:
        ValidationException: If WhatsApp credentials not configured
        NotImplementedError: WhatsApp adapter not yet implemented
    """
    # Get WhatsApp configuration from project config
    whatsapp_config = project.config.get("whatsapp", {})
    
    phone_number_id = whatsapp_config.get("phone_number_id")
    access_token = whatsapp_config.get("access_token")
    verify_token = whatsapp_config.get("verify_token")
    
    if not phone_number_id or not access_token:
        raise ValidationException(
            message="WhatsApp credentials not configured for this project",
            details={
                "project_id": project.id,
                "project_slug": project.slug,
                "help": "Configure WhatsApp credentials in project settings"
            }
        )
    
    # WhatsApp adapter not yet implemented
    raise NotImplementedError(
        "WhatsApp adapter is not yet implemented. "
        "This is a placeholder for future implementation."
    )


async def get_message_handler_dependency(
    db: AsyncSession = Depends(get_async_session)
) -> MessageHandler:
    """
    Create message handler instance.
    
    Args:
        db: Database session
    
    Returns:
        MessageHandler: Message handler instance
    """
    llm_service = get_llm_service()
    retrieval_service = VectorRetrievalService(db)
    conversation_service = ConversationService(db)
    generation_service = GenerationService(
        session=db,
        llm_service=llm_service,
        retrieval_service=retrieval_service,
        conversation_service=conversation_service
    )
    
    return MessageHandler(
        session=db,
        llm_service=llm_service,
        retrieval_service=retrieval_service,
        conversation_service=conversation_service,
        generation_service=generation_service
    )


# ============================================================================
# Telegram Webhook Endpoints
# ============================================================================

@router.post(
    "/telegram/{project_id}",
    status_code=status.HTTP_200_OK,
    summary="Telegram webhook endpoint",
    description="""
    Receive incoming messages from Telegram Bot API.
    
    ## Setup Instructions
    
    1. Create a bot via @BotFather on Telegram
    2. Get the bot token
    3. Configure the bot token in your project settings
    4. Set webhook URL using Telegram API:
       ```
       curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \\
         -H "Content-Type: application/json" \\
         -d '{
           "url": "https://your-domain.com/api/v1/webhooks/telegram/<PROJECT_ID>",
           "secret_token": "your-secret-token"
         }'
       ```
    
    ## Webhook Verification
    
    Telegram sends a secret token in the `X-Telegram-Bot-Api-Secret-Token` header.
    This endpoint verifies the token matches the configured webhook secret.
    
    ## Message Processing
    
    1. Webhook payload is validated and parsed
    2. Message is extracted and normalized
    3. Message is processed asynchronously (non-blocking)
    4. RAG response is generated
    5. Response is sent back to Telegram
    
    ## Supported Message Types
    
    - Text messages
    - Commands (/start, /help, /clear, /status)
    
    ## Response Format
    
    Returns `{"ok": true}` immediately to acknowledge receipt.
    Actual message processing happens asynchronously.
    
    ## Error Handling
    
    - Invalid webhook signature: 401 Unauthorized
    - Project not found: 404 Not Found
    - Project inactive: 400 Bad Request
    - Telegram not configured: 400 Bad Request
    - Processing errors: Logged, error message sent to user
    
    ## Rate Limiting
    
    Telegram webhooks are not rate-limited by this API.
    However, Telegram itself has rate limits on bot API calls.
    """,
    responses={
        200: {
            "description": "Webhook received successfully",
            "content": {
                "application/json": {
                    "example": {"ok": True}
                }
            }
        },
        401: {
            "description": "Invalid webhook signature",
            "content": {
                "application/json": {
                    "example": {
                        "error": "WEBHOOK_VERIFICATION_FAILED",
                        "message": "Invalid webhook signature"
                    }
                }
            }
        },
        404: {
            "description": "Project not found",
            "content": {
                "application/json": {
                    "example": {
                        "error": "PROJECT_NOT_FOUND",
                        "message": "Project with ID 123 not found"
                    }
                }
            }
        }
    }
)
async def telegram_webhook(
    project_id: int,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    message_handler: MessageHandler = Depends(get_message_handler_dependency),
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
):
    """
    Handle incoming Telegram webhook.
    
    This endpoint receives webhook updates from Telegram Bot API,
    validates the webhook signature, parses the message, and
    processes it asynchronously through the RAG pipeline.
    
    Args:
        project_id: Project ID for this webhook
        request: FastAPI request
        db: Database session
        message_handler: Message handler instance
        x_telegram_bot_api_secret_token: Webhook secret token from header
    
    Returns:
        dict: {"ok": True} to acknowledge receipt
    
    Raises:
        HTTPException: If webhook verification fails or project not found
    """
    logger.info(f"Received Telegram webhook for project {project_id}")
    
    try:
        # Get project
        project = await get_project_by_id(project_id, db)
        
        # Get Telegram adapter
        telegram_adapter = get_telegram_adapter(project)
        
        # Parse webhook payload
        payload = await request.json()
        
        # Verify webhook signature
        signature = x_telegram_bot_api_secret_token or ""
        is_valid = await telegram_adapter.verify_webhook(payload, signature)
        
        if not is_valid:
            logger.warning(
                f"Invalid Telegram webhook signature for project {project_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature"
            )
        
        # Parse incoming message
        platform_message = await telegram_adapter.handle_webhook(payload)
        
        if not platform_message:
            # Not a message update (e.g., status update, callback query)
            logger.debug(
                f"Telegram webhook for project {project_id} does not contain a message"
            )
            return {"ok": True}
        
        logger.info(
            f"Telegram message received: project={project_id}, "
            f"user={platform_message.platform_user_id}, "
            f"text={platform_message.text[:50]}..."
        )
        
        # Check if this is a command
        if message_handler.is_command(platform_message):
            # Handle command synchronously (fast)
            asyncio.create_task(
                message_handler.handle_command(
                    message=platform_message,
                    adapter=telegram_adapter,
                    project_id=project.id
                )
            )
        else:
            # Process message asynchronously (non-blocking)
            asyncio.create_task(
                message_handler.handle_message(
                    message=platform_message,
                    adapter=telegram_adapter,
                    project_id=project.id
                )
            )
        
        # Return immediately to acknowledge receipt
        return {"ok": True}
        
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except ResourceNotFoundException as e:
        logger.error(f"Project not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ValidationException as e:
        logger.error(f"Validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except PlatformError as e:
        logger.error(f"Platform error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Platform error: {str(e)}"
        )
    except Exception as e:
        logger.error(
            f"Unexpected error processing Telegram webhook: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error processing webhook"
        )


# ============================================================================
# WhatsApp Webhook Endpoints
# ============================================================================

@router.get(
    "/whatsapp/{project_id}",
    status_code=status.HTTP_200_OK,
    summary="WhatsApp webhook verification",
    description="""
    Verify WhatsApp webhook endpoint.
    
    ## Webhook Verification Flow
    
    When you configure a webhook URL in WhatsApp Business API,
    WhatsApp sends a GET request to verify the endpoint:
    
    1. WhatsApp sends GET request with query parameters:
       - hub.mode=subscribe
       - hub.challenge=<random_string>
       - hub.verify_token=<your_verify_token>
    
    2. This endpoint verifies the verify_token matches configuration
    
    3. If valid, returns the hub.challenge value
    
    4. WhatsApp confirms the webhook is verified
    
    ## Setup Instructions
    
    1. Get WhatsApp Business API credentials
    2. Configure credentials in project settings
    3. Set webhook URL in WhatsApp Business Manager:
       ```
       https://your-domain.com/api/v1/webhooks/whatsapp/<PROJECT_ID>
       ```
    4. WhatsApp will call this GET endpoint to verify
    5. Once verified, WhatsApp will send POST requests for messages
    
    ## Query Parameters
    
    - hub.mode: Should be "subscribe"
    - hub.challenge: Random string to echo back
    - hub.verify_token: Your verification token
    
    ## Response
    
    Returns the hub.challenge value as plain text if verification succeeds.
    """,
    responses={
        200: {
            "description": "Webhook verified successfully",
            "content": {
                "text/plain": {
                    "example": "1234567890"
                }
            }
        },
        403: {
            "description": "Verification failed",
            "content": {
                "application/json": {
                    "example": {
                        "error": "WEBHOOK_VERIFICATION_FAILED",
                        "message": "Invalid verify token"
                    }
                }
            }
        }
    }
)
async def whatsapp_webhook_verification(
    project_id: int,
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    db: AsyncSession = Depends(get_async_session),
):
    """
    Verify WhatsApp webhook endpoint.
    
    WhatsApp sends a GET request to verify the webhook endpoint
    before sending actual message updates. This endpoint validates
    the verify token and returns the challenge string.
    
    Args:
        project_id: Project ID for this webhook
        hub_mode: Should be "subscribe"
        hub_challenge: Challenge string to echo back
        hub_verify_token: Verification token to validate
        db: Database session
    
    Returns:
        str: Challenge string (plain text)
    
    Raises:
        HTTPException: If verification fails
    """
    logger.info(f"WhatsApp webhook verification for project {project_id}")
    
    try:
        # Get project
        project = await get_project_by_id(project_id, db)
        
        # Get WhatsApp configuration
        whatsapp_config = project.config.get("whatsapp", {})
        configured_verify_token = whatsapp_config.get("verify_token")
        
        if not configured_verify_token:
            logger.error(
                f"WhatsApp verify token not configured for project {project_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="WhatsApp verify token not configured for this project"
            )
        
        # Verify mode is "subscribe"
        if hub_mode != "subscribe":
            logger.warning(
                f"Invalid hub.mode for project {project_id}: {hub_mode}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid hub.mode"
            )
        
        # Verify token matches
        if hub_verify_token != configured_verify_token:
            logger.warning(
                f"Invalid verify token for project {project_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid verify token"
            )
        
        # Return challenge
        logger.info(
            f"WhatsApp webhook verified successfully for project {project_id}"
        )
        return Response(content=hub_challenge, media_type="text/plain")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Error verifying WhatsApp webhook: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.post(
    "/whatsapp/{project_id}",
    status_code=status.HTTP_200_OK,
    summary="WhatsApp webhook endpoint",
    description="""
    Receive incoming messages from WhatsApp Business API.
    
    ## Setup Instructions
    
    1. Get WhatsApp Business API credentials from Meta
    2. Configure credentials in project settings:
       - phone_number_id: Your WhatsApp phone number ID
       - access_token: Your WhatsApp Business API access token
       - verify_token: Your custom verification token
    3. Set webhook URL in WhatsApp Business Manager
    4. Complete webhook verification (GET endpoint)
    5. Start receiving messages (POST endpoint)
    
    ## Webhook Verification
    
    WhatsApp sends a signature in the `X-Hub-Signature-256` header.
    This endpoint verifies the signature using your app secret.
    
    ## Message Processing
    
    1. Webhook payload is validated and parsed
    2. Message is extracted and normalized
    3. Message is processed asynchronously (non-blocking)
    4. RAG response is generated
    5. Response is sent back to WhatsApp
    
    ## Supported Message Types
    
    - Text messages
    - (Future: Media messages, location, contacts)
    
    ## Response Format
    
    Returns `{"ok": true}` immediately to acknowledge receipt.
    Actual message processing happens asynchronously.
    
    ## Error Handling
    
    - Invalid webhook signature: 401 Unauthorized
    - Project not found: 404 Not Found
    - Project inactive: 400 Bad Request
    - WhatsApp not configured: 400 Bad Request
    - Processing errors: Logged, error message sent to user
    
    ## Note
    
    WhatsApp adapter is not yet fully implemented.
    This endpoint is a placeholder for future implementation.
    """,
    responses={
        200: {
            "description": "Webhook received successfully",
            "content": {
                "application/json": {
                    "example": {"ok": True}
                }
            }
        },
        501: {
            "description": "WhatsApp adapter not implemented",
            "content": {
                "application/json": {
                    "example": {
                        "error": "NOT_IMPLEMENTED",
                        "message": "WhatsApp adapter is not yet implemented"
                    }
                }
            }
        }
    }
)
async def whatsapp_webhook(
    project_id: int,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    message_handler: MessageHandler = Depends(get_message_handler_dependency),
    x_hub_signature_256: Optional[str] = Header(None),
):
    """
    Handle incoming WhatsApp webhook.
    
    This endpoint receives webhook updates from WhatsApp Business API,
    validates the webhook signature, parses the message, and
    processes it asynchronously through the RAG pipeline.
    
    Note: WhatsApp adapter is not yet fully implemented.
    This is a placeholder for future implementation.
    
    Args:
        project_id: Project ID for this webhook
        request: FastAPI request
        db: Database session
        message_handler: Message handler instance
        x_hub_signature_256: Webhook signature from header
    
    Returns:
        dict: {"ok": True} to acknowledge receipt
    
    Raises:
        HTTPException: If webhook verification fails or not implemented
    """
    logger.info(f"Received WhatsApp webhook for project {project_id}")
    
    try:
        # Get project
        project = await get_project_by_id(project_id, db)
        
        # Get WhatsApp adapter (will raise NotImplementedError)
        whatsapp_adapter = get_whatsapp_adapter(project)
        
        # Parse webhook payload
        payload = await request.json()
        
        # Verify webhook signature
        signature = x_hub_signature_256 or ""
        is_valid = await whatsapp_adapter.verify_webhook(payload, signature)
        
        if not is_valid:
            logger.warning(
                f"Invalid WhatsApp webhook signature for project {project_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature"
            )
        
        # Parse incoming message
        platform_message = await whatsapp_adapter.handle_webhook(payload)
        
        if not platform_message:
            # Not a message update (e.g., status update, read receipt)
            logger.debug(
                f"WhatsApp webhook for project {project_id} does not contain a message"
            )
            return {"ok": True}
        
        logger.info(
            f"WhatsApp message received: project={project_id}, "
            f"user={platform_message.platform_user_id}, "
            f"text={platform_message.text[:50]}..."
        )
        
        # Process message asynchronously (non-blocking)
        asyncio.create_task(
            message_handler.handle_message(
                message=platform_message,
                adapter=whatsapp_adapter,
                project_id=project.id
            )
        )
        
        # Return immediately to acknowledge receipt
        return {"ok": True}
        
    except NotImplementedError as e:
        logger.warning(f"WhatsApp adapter not implemented: {e}")
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=str(e)
        )
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        logger.error(f"Project not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ValidationException as e:
        logger.error(f"Validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except PlatformError as e:
        logger.error(f"Platform error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Platform error: {str(e)}"
        )
    except Exception as e:
        logger.error(
            f"Unexpected error processing WhatsApp webhook: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error processing webhook"
        )


# Export router
__all__ = ["router"]
