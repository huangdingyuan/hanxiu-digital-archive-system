"""多媒体资源接口：列表 / 上传 / Range 流式播放 / 删除 + 口述转录分句"""
import mimetypes
import os
import re
import shutil
import struct
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, File, Form
from fastapi.responses import StreamingResponse, PlainTextResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import MediaResource, User, OralTranscript
from ..response import ok, page
from ..schemas import MediaUpdate
from ..security import get_current_user, require_role
from ..utils import log_action, serialize_media
from ..upload_guard import AUDIO_TYPES, IMAGE_TYPES, VIDEO_TYPES, guess_real_type

router = APIRouter(prefix="/api/media", tags=["media"])

UPLOAD_ROOT = Path(settings.UPLOAD_DIR).resolve()

ALLOWED_EXT = {".mp4", ".webm", ".jpg", ".jpeg", ".png", ".gif", ".webp",
               ".mp3", ".wav", ".m4a", ".pdf"}

# 声明的媒体类型 → 允许的真实魔数白名单（oral 为口述音频，与 audio 一致）
# m4a 与 mp4 同为 ftyp 容器，audio/oral 因此包含 mp4 魔数；
# webm（EBML 头）/pdf（%PDF）不在魔数白名单内，识别为 None 时放行，仍由扩展名把关
MEDIA_REAL_TYPES = {
    "image": IMAGE_TYPES,
    "audio": AUDIO_TYPES | VIDEO_TYPES,
    "oral": AUDIO_TYPES | VIDEO_TYPES,
    "video": VIDEO_TYPES,
}


# -------------------------- 音频时长自动解析 --------------------------
def _guess_duration(path: Path) -> float:
    """解析 mp3 / wav / m4a 时长（无需 ffmpeg，纯标准库）；失败返回 0"""
    ext = path.suffix.lower()
    try:
        if ext == ".mp3":
            # 先找 Xing header（VBR/ABR 都有），没找到用 CBR frame 估算
            with open(path, "rb") as f:
                data = f.read(4096)
            # 跳过 ID3v2 tag
            idx = 0
            if data[:3] == b"ID3":
                size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
                idx = 10 + size
            # Xing / Info header
            header = data[idx:idx + 8]
            if len(header) >= 8 and header[:2] == b"\xff\xfb":
                info = data[idx + 4:idx + 32]
                frame_count = 0
                bytes_per_frame = 0
                for i in range(0, len(info) - 8, 4):
                    tag = info[i:i + 4]
                    val = struct.unpack(">I", info[i + 4:i + 8])[0]
                    if tag == b"Xing" and val & 0x01:
                        frame_count = val
                    if tag == b"Info":
                        break
                if frame_count and val & 0x02:
                    bytes_per_frame = val
                    # 用文件大小 / bytes_per_frame * 每帧时长（MPEG1 = 0.02612s）
                    total_bytes = path.stat().st_size
                    return round(total_bytes / bytes_per_frame * 0.02612, 1)
                # CBR 兜底
                rate_byte = header[4] if len(header) > 4 else 0
                idx2 = 0xFFFF0000
                rate = ((rate_byte >> 4) & 0x0F)
                vbr = (rate_byte >> 3) & 0x01
                if rate == 0xF or vbr:
                    return 0.0
                rates = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
                br = rates[rate] * 1000
                if br == 0:
                    return 0.0
                total_bits = path.stat().st_size * 8
                return round(total_bits / br, 1)
            return 0.0
        elif ext == ".wav":
            with open(path, "rb") as f:
                data = f.read(64)
            # 找 fmt chunk
            pos = 12
            while pos + 8 <= len(data):
                ctype = data[pos:pos + 4]
                clen = struct.unpack("<I", data[pos + 4:pos + 8])[0]
                if ctype == b"fmt ":
                    channels = struct.unpack("<H", data[pos + 10:pos + 12])[0]
                    sample_rate = struct.unpack("<I", data[pos + 12:pos + 16])[0]
                    bits = struct.unpack("<H", data[pos + 22:pos + 24])[0]
                    bytes_per_sec = sample_rate * channels * bits // 8
                    total = path.stat().st_size - 44
                    return round(total / bytes_per_sec, 1) if bytes_per_sec else 0.0
                pos += 8 + clen
            return 0.0
        elif ext == ".m4a":
            # QuickTime mvhd box
            with open(path, "rb") as f:
                filesize = path.stat().st_size
                pos = 0
                while pos < filesize - 8:
                    f.seek(pos)
                    h = f.read(8)
                    if len(h) < 8:
                        break
                    bsize = struct.unpack(">I", h[:4])[0]
                    btype = h[4:8]
                    if bsize < 8:
                        break
                    data_start = pos + 8
                    if btype == b"moov":
                        # 往里找 mvhd
                        inner_pos = data_start
                        moov_end = min(pos + bsize, filesize)
                        while inner_pos < moov_end - 8:
                            f.seek(inner_pos)
                            h2 = f.read(8)
                            bs = struct.unpack(">I", h2[:4])[0]
                            bt = h2[4:8]
                            if bs < 8:
                                break
                            if bt == b"mvhd":
                                f.seek(inner_pos + 12)
                                v = f.read(1)[0]
                                f.read(3)  # flags
                                if v == 0:
                                    f.read(4)  # creation
                                    f.read(4)  # mod
                                    timescale = struct.unpack(">I", f.read(4))[0]
                                    duration = struct.unpack(">I", f.read(4))[0]
                                else:
                                    f.read(8); f.read(8)
                                    timescale = struct.unpack(">I", f.read(4))[0]
                                    duration = struct.unpack(">Q", f.read(8))[0]
                                return round(duration / timescale, 1) if timescale else 0.0
                            inner_pos += bs
                        break
                    pos += bsize
            return 0.0
    except Exception:
        return 0.0
    return 0.0


# -------------------------- 列表 / 详情 --------------------------
def _next_code(db: Session) -> str:
    n = (db.query(MediaResource).count() or 0) + 1
    while db.query(MediaResource).filter(MediaResource.code == f"HX-MT-{n:03d}").count():
        n += 1
    return f"HX-MT-{n:03d}"


@router.get("")
def list_media(
    page_no: int = Query(1, alias="page"), page_size: int = Query(10, alias="page_size"),
    keyword: str = "", media_type: str = "", process_id: int | None = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    q = db.query(MediaResource).filter(MediaResource.deleted == 0)
    if keyword:
        q = q.filter(or_(MediaResource.title.contains(keyword),
                         MediaResource.code.contains(keyword)))
    if media_type:
        q = q.filter(MediaResource.media_type == media_type)
    if process_id is not None:
        q = q.filter(MediaResource.process_id == process_id)
    total = q.count()
    rows = (q.order_by(MediaResource.id.desc())
             .offset((page_no - 1) * page_size).limit(page_size).all())
    return page([serialize_media(r, db) for r in rows], total)


@router.get("/types")
def media_type_counts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(MediaResource.media_type, MediaResource.id)\
             .filter(MediaResource.deleted == 0).all()
    counts: dict[str, int] = {}
    for t, _ in rows:
        counts[t] = counts.get(t, 0) + 1
    return ok(counts)


@router.get("/{mid}")
def get_media(mid: int, transcripts: bool = Query(False),
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = db.get(MediaResource, mid)
    if not m or m.deleted:
        raise HTTPException(404, "资源不存在")
    return ok(serialize_media(m, db, with_transcripts=transcripts))


# -------------------------- 上传 --------------------------
@router.post("/upload")
async def upload_media(
    file: UploadFile = File(...),
    title: str = Form(""),
    media_type: str = Form("image"),
    duration: float = Form(0),
    resolution: str = Form(""),
    device: str = Form(""),
    shot_date: str = Form(""),
    shot_place: str = Form(""),
    tags: str = Form(""),
    oral_text: str = Form(""),
    process_id: int | None = Form(None),
    inheritor_id: int | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "editor")),
    request: Request = None,
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"不支持的文件类型：{ext}")

    # 魔数校验：文件头可识别时必须与声明的媒体类型相符，防止伪装扩展名上传
    head = await file.read(32)
    real = guess_real_type(head)
    if real is not None and real not in MEDIA_REAL_TYPES.get(media_type, set()):
        raise HTTPException(400, "文件内容与媒体类型不符")

    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    m = MediaResource(
        code=_next_code(db), title=title or file.filename, media_type=media_type,
        duration=duration, resolution=resolution, device=device, tags=tags,
        oral_text=oral_text, process_id=process_id, inheritor_id=inheritor_id,
        shot_place=shot_place, uploader_id=user.id, filename="", filesize=0,
    )
    if shot_date:
        try:
            from datetime import date
            y, mo, d = map(int, shot_date.split("-"))
            m.shot_date = date(y, mo, d)
        except (ValueError, TypeError):
            pass
    db.add(m)
    db.flush()
    safe_name = f"{m.code}{ext}"
    dest = UPLOAD_ROOT / safe_name
    size = 0
    with dest.open("wb") as out:
        out.write(head)
        size += len(head)
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.MEDIA_MAX_MB * 1024 * 1024:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(400, f"文件超过 {settings.MEDIA_MAX_MB}MB 限制")
            out.write(chunk)
    m.filename = safe_name
    m.filesize = size

    # 自动解析音频时长（管理员没填才解析）
    audio_exts = {".mp3", ".wav", ".m4a"}
    if ext in audio_exts and (not m.duration or m.duration <= 0):
        auto = _guess_duration(dest)
        if auto > 0:
            m.duration = auto

    log_action(db, request, user, "upload_media", f"上传资源 {m.code} {m.title}")
    db.commit()
    return ok(serialize_media(m, db), message="上传成功")


# -------------------------- 流式播放 --------------------------
@router.get("/{mid}/stream")
def stream_media(
    mid: int, request: Request, db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    m = db.get(MediaResource, mid)
    if not m or m.deleted or not m.filename:
        raise HTTPException(404, "资源文件不存在")
    path = UPLOAD_ROOT / m.filename
    if not path.exists():
        raise HTTPException(404, "文件已丢失，请重新上传")
    mime = mimetypes.guess_type(m.filename)[0] or "application/octet-stream"
    file_size = path.stat().st_size
    range_header = request.headers.get("range")
    if not range_header:
        return StreamingResponse(
            path.open("rb"), media_type=mime,
            headers={"Accept-Ranges": "bytes", "Content-Length": str(file_size)},
        )
    match = re.search(r"bytes=(\d*)-(\d*)", range_header)
    start = int(match.group(1) or 0)
    end = int(match.group(2) or file_size - 1)
    end = min(end, file_size - 1)
    length = end - start + 1

    def iter_file():
        with path.open("rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(
        iter_file(), media_type=mime, status_code=206,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(length),
        },
    )


# -------------------------- 修改 --------------------------
@router.patch("/{mid}")
def update_media(mid: int, body: MediaUpdate, db: Session = Depends(get_db),
                 user: User = Depends(require_role("admin", "editor")),
                 request: Request = None):
    m = db.get(MediaResource, mid)
    if not m or m.deleted:
        raise HTTPException(404, "资源不存在")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(m, k, v)
    log_action(db, request, user, "update_media", f"修改资源 {m.code}")
    db.commit()
    return ok(serialize_media(m, db), message="更新成功")


# -------------------------- 逻辑删除 --------------------------
@router.delete("/{mid}")
def delete_media(mid: int, db: Session = Depends(get_db),
                 user: User = Depends(require_role("admin")), request: Request = None):
    m = db.get(MediaResource, mid)
    if not m:
        raise HTTPException(404, "资源不存在")
    m.deleted = 1
    m.status = 0
    log_action(db, request, user, "delete_media", f"删除资源 {m.code}（逻辑删除）")
    db.commit()
    return ok(message="已删除")


# =============================================================
# 口述转录分句接口
# =============================================================

@router.get("/{mid}/transcripts")
def list_transcripts(mid: int, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    m = db.get(MediaResource, mid)
    if not m or m.deleted:
        raise HTTPException(404, "资源不存在")
    rows = db.query(OralTranscript).filter(OralTranscript.media_id == mid)\
               .order_by(OralTranscript.start_sec.asc()).all()
    return ok([
        {"id": t.id, "seq": t.seq, "start_sec": t.start_sec,
         "end_sec": t.end_sec, "text": t.text or ""} for t in rows
    ])


@router.post("/{mid}/transcripts")
def save_transcripts(
    mid: int,
    body: dict,        # { transcripts: [{start_sec, end_sec, text}, ...] }
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "editor")),
    request: Request = None,
):
    m = db.get(MediaResource, mid)
    if not m or m.deleted:
        raise HTTPException(404, "资源不存在")
    items = body.get("transcripts") or []
    if not isinstance(items, list):
        raise HTTPException(400, "transcripts 必须是数组")

    # 清理旧的
    db.query(OralTranscript).filter(OralTranscript.media_id == mid).delete()
    # 写入新的
    for i, it in enumerate(items):
        t = OralTranscript(
            media_id=mid, seq=i + 1,
            start_sec=float(it.get("start_sec") or 0),
            end_sec=float(it.get("end_sec") or 0),
            text=(it.get("text") or "").strip(),
        )
        db.add(t)

    # 自动汇总回填 oral_text
    sorted_items = sorted(items, key=lambda x: float(x.get("start_sec") or 0))
    full = "\n".join([(it.get("text") or "").strip() for it in sorted_items if (it.get("text") or "").strip()])
    if full:
        m.oral_text = full

    # 自动用最后一句 end 更新 duration（如果原 duration 是 0）
    if sorted_items and (not m.duration or m.duration <= 0):
        last_end = max(float(it.get("end_sec") or 0) for it in sorted_items)
        if last_end > 0:
            m.duration = round(last_end, 1)

    log_action(db, request, user, "save_transcripts", f"更新口述分句 {m.code} 共 {len(items)} 句")
    db.commit()

    # ★ 自动重建知识库（分句入向量化，支撑 RAG 引用原话）
    try:
        from ..rag import kb as rag_kb
        rag_kb.rebuild()
    except Exception as e:
        log_action(db, request, user, "rag_rebuild_skip", f"重建失败：{e}")

    return ok(message=f"已保存 {len(items)} 条分句")


@router.get("/{mid}/export")
def export_transcripts(mid: int, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    """导出口述实录文本（含时间戳），供归档"""
    m = db.get(MediaResource, mid)
    if not m or m.deleted:
        raise HTTPException(404, "资源不存在")
    rows = db.query(OralTranscript).filter(OralTranscript.media_id == mid)\
               .order_by(OralTranscript.start_sec.asc()).all()

    def fmt(sec: float) -> str:
        mm = int(sec // 60); ss = int(sec % 60)
        return f"{mm:02d}:{ss:02d}"

    lines = [f"# {m.title}（{m.code}）", ""]
    if m.process_id:
        lines.append(f"关联工序：{m.process_name or m.process_id}")
    if m.device:
        lines.append(f"录制设备：{m.device}")
    if m.shot_place:
        lines.append(f"采集地点：{m.shot_place}")
    if m.shot_date:
        lines.append(f"采集日期：{m.shot_date}")
    lines.append(f"总时长：{fmt(m.duration or 0)}")
    lines.append("")
    lines.append("=" * 40)
    lines.append("")
    for t in rows:
        lines.append(f"[{fmt(t.start_sec)} - {fmt(t.end_sec)}]")
        lines.append(t.text or "")
        lines.append("")

    return PlainTextResponse(
        "\n".join(lines),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{m.code}_transcript.txt"'},
    )
