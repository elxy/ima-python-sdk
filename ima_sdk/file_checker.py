"""文件预检模块。

在上传文件到知识库前，校验文件类型和大小是否符合要求。
完整移植自 preflight-check.cjs 的逻辑。
"""

from __future__ import annotations

import os
from typing import Optional

from .types import FileCheckResult, MediaType
from . import logger

# ── 扩展名 → media_type + content_type 映射 ──────────────────────────────────

EXT_MAP: dict[str, dict] = {
    "pdf": {"media_type": MediaType.PDF, "content_type": "application/pdf"},
    "doc": {"media_type": MediaType.WORD, "content_type": "application/msword"},
    "docx": {
        "media_type": MediaType.WORD,
        "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
    "ppt": {
        "media_type": MediaType.PPT,
        "content_type": "application/vnd.ms-powerpoint",
    },
    "pptx": {
        "media_type": MediaType.PPT,
        "content_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    },
    "xls": {
        "media_type": MediaType.EXCEL,
        "content_type": "application/vnd.ms-excel",
    },
    "xlsx": {
        "media_type": MediaType.EXCEL,
        "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
    "csv": {"media_type": MediaType.EXCEL, "content_type": "text/csv"},
    "md": {"media_type": MediaType.MARKDOWN, "content_type": "text/markdown"},
    "markdown": {"media_type": MediaType.MARKDOWN, "content_type": "text/markdown"},
    "png": {"media_type": MediaType.IMAGE, "content_type": "image/png"},
    "jpg": {"media_type": MediaType.IMAGE, "content_type": "image/jpeg"},
    "jpeg": {"media_type": MediaType.IMAGE, "content_type": "image/jpeg"},
    "webp": {"media_type": MediaType.IMAGE, "content_type": "image/webp"},
    "txt": {"media_type": MediaType.TXT, "content_type": "text/plain"},
    "xmind": {"media_type": MediaType.XMIND, "content_type": "application/x-xmind"},
    "mp3": {"media_type": MediaType.AUDIO, "content_type": "audio/mpeg"},
    "m4a": {"media_type": MediaType.AUDIO, "content_type": "audio/x-m4a"},
    "wav": {"media_type": MediaType.AUDIO, "content_type": "audio/wav"},
    "aac": {"media_type": MediaType.AUDIO, "content_type": "audio/aac"},
}

# ── content_type → media_type 反向映射 ────────────────────────────────────────

CONTENT_TYPE_MAP: dict[str, int] = {}
for _info in EXT_MAP.values():
    ct = _info["content_type"]
    if ct not in CONTENT_TYPE_MAP:
        CONTENT_TYPE_MAP[ct] = _info["media_type"]

# 额外 content_type 别名
CONTENT_TYPE_MAP.update(
    {
        "text/x-markdown": MediaType.MARKDOWN,
        "application/md": MediaType.MARKDOWN,
        "application/markdown": MediaType.MARKDOWN,
        "application/vnd.xmind.workbook": MediaType.XMIND,
        "application/zip": MediaType.XMIND,  # xmind 可能为 zip
    }
)

# ── 文件大小限制（字节）────────────────────────────────────────────────────────

MB = 1024 * 1024

SIZE_LIMITS: dict[int, int] = {
    MediaType.EXCEL: 10 * MB,
    MediaType.MARKDOWN: 10 * MB,
    MediaType.TXT: 10 * MB,
    MediaType.XMIND: 10 * MB,
    MediaType.IMAGE: 30 * MB,
}
DEFAULT_SIZE_LIMIT = 200 * MB

# ── 不支持的视频类型 ─────────────────────────────────────────────────────────

UNSUPPORTED_VIDEO_EXTS = {
    "mp4", "avi", "mov", "mkv", "wmv", "flv", "webm", "m4v", "rmvb", "rm", "3gp"
}

UNSUPPORTED_VIDEO_CONTENT_TYPES = {
    "video/mp4",
    "video/x-msvideo",
    "video/quicktime",
    "video/x-matroska",
    "video/x-ms-wmv",
    "video/x-flv",
    "video/webm",
}


def _format_size(size_bytes: int) -> str:
    """格式化文件大小。"""
    if size_bytes < MB:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / MB:.1f} MB"


def check_file(
    file_path: str, content_type: Optional[str] = None
) -> FileCheckResult:
    """对上传文件进行预检。

    检查文件是否存在、是否为支持的类型、是否超过大小限制。

    解析优先级：
    1. 若 content_type 可识别 → 使用 content_type
    2. 若 content_type 不可识别 → 回退到扩展名
    3. 若无 content_type → 使用扩展名
    4. 两者都无法识别 → 检查失败

    Args:
        file_path: 文件绝对路径
        content_type: 可选的 MIME 类型

    Returns:
        FileCheckResult 对象，passed=True 表示通过预检
    """
    abs_path = os.path.abspath(file_path)
    file_name = os.path.basename(abs_path)
    logger.log_step("文件预检", f"{file_name}")

    # 提取扩展名
    _, ext_with_dot = os.path.splitext(file_name)
    ext = ext_with_dot.lstrip(".").lower() if ext_with_dot else ""

    base_result = FileCheckResult(
        file_path=abs_path, file_name=file_name, file_ext=ext
    )

    # 1. 检查文件存在
    if not os.path.isfile(abs_path):
        base_result.reason = f"文件不存在: {abs_path}"
        logger.log_error(base_result.reason)
        return base_result

    # 2. 检查不支持的视频类型
    if ext in UNSUPPORTED_VIDEO_EXTS:
        base_result.reason = (
            f"不支持视频文件 (.{ext})，视频仅支持在 IMA 桌面端添加。"
        )
        logger.log_error(base_result.reason)
        return base_result

    if content_type and content_type in UNSUPPORTED_VIDEO_CONTENT_TYPES:
        base_result.reason = (
            f"不支持视频文件 ({content_type})，视频仅支持在 IMA 桌面端添加。"
        )
        logger.log_error(base_result.reason)
        return base_result

    # 3. 解析 media_type 和 content_type
    media_type: Optional[int] = None
    resolved_ct: Optional[str] = None

    ct_media_type = CONTENT_TYPE_MAP.get(content_type) if content_type else None
    ext_mapping = EXT_MAP.get(ext) if ext else None

    if ct_media_type is not None:
        # content_type 可识别
        media_type = ct_media_type
        resolved_ct = content_type
    elif content_type:
        # content_type 提供了但不可识别，回退到扩展名
        if ext_mapping:
            media_type = ext_mapping["media_type"]
            resolved_ct = ext_mapping["content_type"]
        else:
            ext_hint = f"和文件扩展名 .{ext}" if ext else ""
            base_result.reason = (
                f"无法识别的 content_type: {content_type}{ext_hint}，"
                "该文件类型不受支持。"
            )
            return base_result
    else:
        # 无 content_type，使用扩展名
        if ext_mapping:
            media_type = ext_mapping["media_type"]
            resolved_ct = ext_mapping["content_type"]
        elif ext:
            base_result.reason = f"无法识别的文件扩展名 .{ext}，该文件类型不受支持。"
            return base_result
        else:
            base_result.reason = (
                "文件没有扩展名且未提供 content_type，无法判断文件类型。"
            )
            return base_result

    # 4. 检查文件大小
    file_size = os.path.getsize(abs_path)
    size_limit = SIZE_LIMITS.get(media_type, DEFAULT_SIZE_LIMIT)

    if file_size > size_limit:
        base_result.file_size = file_size
        base_result.media_type = media_type
        base_result.content_type = resolved_ct
        base_result.reason = (
            f"文件大小 {_format_size(file_size)} "
            f"超过此类型的限制 {_format_size(size_limit)}。"
        )
        return base_result

    # 5. 全部通过
    logger.log(f"  预检通过: ext={ext} media_type={media_type} "
               f"content_type={resolved_ct} size={_format_size(file_size)}")
    return FileCheckResult(
        passed=True,
        file_path=abs_path,
        file_name=file_name,
        file_ext=ext,
        file_size=file_size,
        media_type=media_type,
        content_type=resolved_ct,
    )
