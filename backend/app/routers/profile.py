from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import hash_password, verify_password, verify_workspace_access
from ..database import get_db

router = APIRouter(prefix="/api/v1/vault/{workspace_id}", tags=["Profile & Security"])


@router.patch("/profile", response_model=schemas.UserResponse)
def update_profile(
    payload: schemas.UserProfileUpdate,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    update_data = payload.model_dump(exclude_unset=True)

    if "full_name" in update_data and update_data["full_name"] is not None:
        update_data["full_name"] = update_data["full_name"].strip()

    if "email" in update_data and update_data["email"] is not None:
        normalized_email = update_data["email"].lower()
        if normalized_email != current_user.email:
            existing = (
                db.query(models.User)
                .filter(models.User.email == normalized_email, models.User.id != current_user.id)
                .first()
            )
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email is already in use by another account",
                )
        update_data["email"] = normalized_email

    for field, value in update_data.items():
        setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)
    return current_user


@router.patch("/security/password", response_model=schemas.MessageResponse)
def change_password(
    payload: schemas.PasswordChangeRequest,
    current_user: models.User = Depends(verify_workspace_access),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    return {"detail": "Password updated successfully"}
