import uuid
import hashlib
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.db import get_db
from app import models

router = APIRouter()


class PartnerRegisterRequest(BaseModel):
    name: str


@router.post("/partners/register")
def register_partner(body: PartnerRegisterRequest, db: Session = Depends(get_db)):
    raw_token = f"vybd_pk_{uuid.uuid4().hex}"
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

    partner = models.Partner(name=body.name, token_hash=token_hash)
    db.add(partner)
    db.commit()
    db.refresh(partner)

    return {
        "partner_id": partner.id,
        "name": partner.name,
        "token": raw_token,
        "created_at": partner.created_at.isoformat(),
    }


def resolve_partner_from_token(authorization: str, db: Session) -> models.Partner:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    raw_token = authorization.removeprefix("Bearer ").strip()
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    partner = db.query(models.Partner).filter(models.Partner.token_hash == token_hash).first()
    if not partner:
        raise HTTPException(status_code=401, detail="Invalid token")
    return partner
