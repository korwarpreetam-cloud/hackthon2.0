from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.api.deps import get_current_user_or_dev
from backend.app.product.schemas import (
    OverviewDashboardResponse,
    NotificationDTO,
    ChatConversationDTO,
    ChatMessageDTO,
)
from backend.app.product.product_service import ProductExperienceService

router = APIRouter(prefix="/product", tags=["Product Experiences - Layer 8"])


class CreateConversationRequest(BaseModel):
    title: Optional[str] = "New Conversation"


class PostMessageRequest(BaseModel):
    content: str


@router.get("/overview", response_model=OverviewDashboardResponse)
def get_product_overview(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Returns authentic organizational metrics, recent activities, knowledge health,
    and user-specific review tasks. Zero fabricated metrics.
    """
    service = ProductExperienceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub")
    return service.get_overview_dashboard(caller_role=caller_role, caller_user_id=caller_user_id)


@router.get("/notifications", response_model=List[NotificationDTO])
def get_notifications(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Returns permission-aware organizational notifications for decisions,
    reversals, contradictions, and pending reviews.
    """
    service = ProductExperienceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    return service.get_notifications(caller_role=caller_role)


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Marks a notification as read."""
    service = ProductExperienceService(db)
    service.mark_notification_read(notification_id)
    return {"status": "SUCCESS", "notification_id": notification_id, "is_read": True}


@router.get("/chat/conversations", response_model=List[ChatConversationDTO])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Lists active organizational AI chat conversations owned by current user."""
    service = ProductExperienceService(db)
    return service.list_chat_conversations(
        caller_user_id=current_user.get("sub"),
        organization_id=current_user.get("org_id", "org-acme"),
    )


@router.post("/chat/conversations", response_model=ChatConversationDTO)
def create_conversation(
    payload: CreateConversationRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Creates a new organizational AI conversation session."""
    service = ProductExperienceService(db)
    return service.create_chat_conversation(
        title=payload.title or "New Conversation",
        caller_user_id=current_user.get("sub"),
        organization_id=current_user.get("org_id", "org-acme"),
    )


@router.get("/chat/conversations/{conversation_id}", response_model=ChatConversationDTO)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Retrieves conversation history and citations with ownership verification."""
    service = ProductExperienceService(db)
    conv = service.get_chat_conversation(
        conversation_id=conversation_id,
        caller_user_id=current_user.get("sub"),
        organization_id=current_user.get("org_id", "org-acme"),
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conv


@router.post("/chat/conversations/{conversation_id}/messages", response_model=ChatMessageDTO)
def post_chat_message(
    conversation_id: str,
    payload: PostMessageRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Sends a message in the conversation, synthesizes evidence-grounded answer via Layer 7,
    and returns assistant response with citations and uncertainty calibration.
    """
    service = ProductExperienceService(db)
    caller_role = current_user.get("role", "INTERNAL_USER")
    caller_user_id = current_user.get("sub")
    return service.post_chat_message(
        conversation_id=conversation_id,
        content=payload.content,
        caller_role=caller_role,
        caller_user_id=caller_user_id,
        organization_id=current_user.get("org_id", "org-acme"),
    )
