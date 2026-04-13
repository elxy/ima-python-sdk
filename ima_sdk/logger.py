"""日志工具模块。

提供结构化的日志打印功能，仅输出到终端（stderr）。
通过 enable() 函数或环境变量 IMA_SDK_VERBOSE=1 启用。
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Optional


# 全局开关
_enabled = os.environ.get("IMA_SDK_VERBOSE", "") == "1"


def enable() -> None:
    """启用日志输出。"""
    global _enabled
    _enabled = True


def is_enabled() -> bool:
    """返回日志是否启用。"""
    return _enabled


def _truncate(text: str, max_len: int = 500) -> str:
    """截断过长文本。"""
    if len(text) <= max_len:
        return text
    return text[:max_len] + f"... ({len(text)} chars)"


def log(message: str) -> None:
    """打印日志行到 stderr。"""
    if _enabled:
        print(f"[ima-sdk] {message}", file=sys.stderr)


def log_step(step: str, detail: str = "") -> None:
    """打印带步骤标记的日志。"""
    if _enabled:
        msg = f"[ima-sdk] >> {step}"
        if detail:
            msg += f"  {detail}"
        print(msg, file=sys.stderr)


def log_request(method: str, url: str, body: Optional[dict] = None) -> None:
    """打印 HTTP 请求信息。"""
    if not _enabled:
        return
    print(f"[ima-sdk] --> {method} {url}", file=sys.stderr)
    if body is not None:
        body_str = json.dumps(body, ensure_ascii=False)
        print(f"[ima-sdk]     body: {_truncate(body_str)}", file=sys.stderr)


def log_response(status: int, body_preview: str = "") -> None:
    """打印 HTTP 响应信息。"""
    if not _enabled:
        return
    msg = f"[ima-sdk] <-- {status}"
    if body_preview:
        msg += f"  {_truncate(body_preview, 300)}"
    print(msg, file=sys.stderr)


def log_result(label: str, value: Any) -> None:
    """打印结果摘要。"""
    if not _enabled:
        return
    if isinstance(value, list):
        print(f"[ima-sdk]     {label}: [{len(value)} items]", file=sys.stderr)
    elif isinstance(value, dict):
        keys = list(value.keys())
        print(f"[ima-sdk]     {label}: {{{', '.join(keys[:5])}}}", file=sys.stderr)
    else:
        text = str(value)
        print(f"[ima-sdk]     {label}: {_truncate(text, 200)}", file=sys.stderr)


def log_error(message: str) -> None:
    """打印错误日志。"""
    if _enabled:
        print(f"[ima-sdk] !! {message}", file=sys.stderr)
