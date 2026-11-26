"""序列化与日志辅助"""
from fastapi import Request
from sqlalchemy.orm import Session

from .models import (
    CraftProcess, NeedleTechnique, Pattern, Inheritor, MediaResource,
    OperationLog, ProcessNeedle, NeedlePattern,
)


def log_action(db: Session, request: Request, user, action: str, detail: str = ""):
    db.add(OperationLog(
        user_id=user.id if user else None,
        username=user.username if user else "",
        action=action, detail=detail,
        ip=request.client.host if request.client else "",
    ))


def serialize_process(p: CraftProcess, db: Session) -> dict:
    recorder = db.get(Inheritor, p.recorder_id) if p.recorder_id else None
    needles = (
        db.query(NeedleTechnique)
        .join(ProcessNeedle, ProcessNeedle.needle_id == NeedleTechnique.id)
        .filter(ProcessNeedle.process_id == p.id)
        .all()
    )
    return {
        "id": p.id, "code": p.code, "name": p.name, "category": p.category,
        "seq_order": p.seq_order, "sub_seq": p.sub_seq or 0,
        "seq_display": f"{p.seq_order}-{p.sub_seq}" if p.sub_seq else str(p.seq_order),
        "branch": p.branch, "est_hours": p.est_hours,
        "description": p.description,
        "tools_materials": p.tools_materials or "",
        "operation_points": p.operation_points or "",
        "notes": p.notes or "",
        "status": p.status,
        "recorder_id": p.recorder_id,
        "recorder_name": recorder.name if recorder else "",
        "needle_ids": [n.id for n in needles],
        "needle_names": [n.name for n in needles],
        "created_at": str(p.created_at or ""), "updated_at": str(p.updated_at or ""),
    }


def serialize_needle(n: NeedleTechnique, db: Session) -> dict:
    patterns = (
        db.query(Pattern)
        .join(NeedlePattern, NeedlePattern.pattern_id == Pattern.id)
        .filter(NeedlePattern.needle_id == n.id)
        .all()
    )
    return {
        "id": n.id, "code": n.code, "name": n.name, "type": n.type,
        "stitch_desc": n.stitch_desc, "difficulty": n.difficulty, "status": n.status,
        "pattern_ids": [pt.id for pt in patterns],
        "pattern_names": [pt.name for pt in patterns],
        "created_at": str(n.created_at or ""), "updated_at": str(n.updated_at or ""),
    }


def serialize_pattern(p: Pattern) -> dict:
    return {
        "id": p.id, "code": p.code, "name": p.name, "motif": p.motif,
        "era": p.era, "size_spec": p.size_spec, "color_scheme": p.color_scheme,
        "image_url": p.image_url, "status": p.status,
        "created_at": str(p.created_at or ""), "updated_at": str(p.updated_at or ""),
    }


def serialize_inheritor(it: Inheritor) -> dict:
    return {
        "id": it.id, "code": it.code, "name": it.name, "gender": it.gender,
        "lineage": it.lineage, "title": it.title, "bio": it.bio,
        "photo_url": it.photo_url,
        "created_at": str(it.created_at or ""), "updated_at": str(it.updated_at or ""),
    }


def serialize_media(m: MediaResource, db: Session, with_transcripts: bool = False) -> dict:
    from .models import Inheritor, OralTranscript
    proc = db.get(CraftProcess, m.process_id) if m.process_id else None
    inh = db.get(Inheritor, m.inheritor_id) if m.inheritor_id else None
    result = {
        "id": m.id, "code": m.code, "title": m.title, "media_type": m.media_type,
        "filename": m.filename, "filesize": m.filesize, "duration": m.duration,
        "resolution": m.resolution, "device": m.device,
        "shot_date": str(m.shot_date or ""), "shot_place": m.shot_place or "",
        "oral_text": m.oral_text, "tags": m.tags, "process_id": m.process_id,
        "process_name": proc.name if proc else "",
        "inheritor_id": m.inheritor_id,
        "inheritor_name": inh.name if inh else "",
        "status": m.status,
        "created_at": str(m.created_at or ""), "updated_at": str(m.updated_at or ""),
    }
    if with_transcripts:
        rows = db.query(OralTranscript).filter(OralTranscript.media_id == m.id)\
                   .order_by(OralTranscript.start_sec.asc()).all()
        result["transcripts"] = [
            {"id": t.id, "seq": t.seq, "start_sec": t.start_sec,
             "end_sec": t.end_sec, "text": t.text or ""} for t in rows
        ]
    return result
