from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import verify_workspace_access
from ..database import get_db

router = APIRouter(prefix="/api/v1/vault/{workspace_id}/alerts", tags=["Alerts"])


@router.get("", response_model=schemas.NotificationListResponse)
def list_alerts(
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    items = (
        db.query(models.Notification)
        .filter(models.Notification.user_id == current_user.id)
        .order_by(models.Notification.created_at.desc(), models.Notification.id.desc())
        .all()
    )
    unread_count = sum(1 for item in items if not item.is_read)
    return {
        "unread_count": unread_count,
        "items": items,
    }


@router.patch("/read-all", response_model=schemas.MessageResponse)
def mark_all_alerts_read(
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    (
        db.query(models.Notification)
        .filter(
            models.Notification.user_id == current_user.id,
            models.Notification.is_read.is_(False),
        )
        .update({"is_read": True}, synchronize_session=False)
    )
    db.commit()
    return {"detail": "All alerts marked as read"}


@router.patch("/{alert_id}/read", response_model=schemas.NotificationResponse)
def mark_alert_read(
    alert_id: int,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    alert = (
        db.query(models.Notification)
        .filter(
            models.Notification.id == alert_id,
            models.Notification.user_id == current_user.id,
        )
        .first()
    )
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found",
        )

    alert.is_read = True
    db.commit()
    db.refresh(alert)
    return alert


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert(
    alert_id: int,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    alert = (
        db.query(models.Notification)
        .filter(
            models.Notification.id == alert_id,
            models.Notification.user_id == current_user.id,
        )
        .first()
    )
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found",
        )

    db.delete(alert)
    db.commit()
    return None


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def clear_all_alerts(
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    (
        db.query(models.Notification)
        .filter(models.Notification.user_id == current_user.id)
        .delete(synchronize_session=False)
    )
    db.commit()
    return None
