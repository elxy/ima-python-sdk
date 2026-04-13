"""腾讯云 COS 文件上传模块。

纯 Python 实现 COS PUT Object 操作，使用 HMAC-SHA1 签名。
参考: https://cloud.tencent.com/document/product/436/7778
"""

from __future__ import annotations

import hashlib
import hmac
import math
import time
import urllib.request
from typing import Optional

from .types import CosCredential
from . import logger


def _hmac_sha1(key: str, data: str) -> str:
    """HMAC-SHA1 签名，返回十六进制字符串。"""
    return hmac.new(
        key.encode("utf-8"), data.encode("utf-8"), hashlib.sha1
    ).hexdigest()


def _sha1(data: str) -> str:
    """SHA1 哈希，返回十六进制字符串。"""
    return hashlib.sha1(data.encode("utf-8")).hexdigest()


def _build_authorization(
    secret_id: str,
    secret_key: str,
    method: str,
    pathname: str,
    headers: dict[str, str],
    start_time: int,
    expired_time: int,
) -> str:
    """构建 COS Authorization header。

    算法步骤：
    1. SignKey = HMAC-SHA1(SecretKey, KeyTime)
    2. HttpString = method\\npathname\\nparams\\nheaders\\n
    3. StringToSign = sha1\\nKeyTime\\nSHA1(HttpString)\\n
    4. Signature = HMAC-SHA1(SignKey, StringToSign)
    """
    key_time = f"{start_time};{expired_time}"

    # 1. SignKey
    sign_key = _hmac_sha1(secret_key, key_time)

    # 2. HttpString — 对 PUT 请求，无 query params
    header_keys = sorted(headers.keys())
    http_headers = "&".join(
        f"{k.lower()}={urllib.request.quote(headers[k], safe='')}"
        for k in header_keys
    )
    http_string = f"{method.lower()}\n{pathname}\n\n{http_headers}\n"

    # 3. StringToSign
    string_to_sign = f"sha1\n{key_time}\n{_sha1(http_string)}\n"

    # 4. Signature
    signature = _hmac_sha1(sign_key, string_to_sign)

    # 5. 组装 Authorization
    header_list = ";".join(k.lower() for k in header_keys)
    return (
        f"q-sign-algorithm=sha1"
        f"&q-ak={secret_id}"
        f"&q-sign-time={key_time}"
        f"&q-key-time={key_time}"
        f"&q-header-list={header_list}"
        f"&q-url-param-list="
        f"&q-signature={signature}"
    )


def cos_upload(
    file_path: str,
    credential: CosCredential,
    content_type: str = "application/octet-stream",
    start_time: Optional[int] = None,
    expired_time: Optional[int] = None,
) -> None:
    """上传文件到腾讯云 COS。

    Args:
        file_path: 本地文件路径
        credential: COS 上传凭证（由 create_media 返回）
        content_type: 文件 MIME 类型
        start_time: 签名开始时间（秒级时间戳），默认当前时间
        expired_time: 签名过期时间，默认当前时间 + 1小时

    Raises:
        RuntimeError: 上传失败
        FileNotFoundError: 文件不存在
    """
    with open(file_path, "rb") as f:
        file_content = f.read()

    logger.log_step("COS 上传", f"file={file_path} size={len(file_content)} bytes")

    now = math.floor(time.time())
    if start_time is None:
        start_time = credential.start_time or now
    if expired_time is None:
        expired_time = credential.expired_time or (now + 3600)

    hostname = f"{credential.bucket_name}.cos.{credential.region}.myqcloud.com"
    pathname = f"/{credential.cos_key}"

    # 参与签名的 headers
    sign_headers = {
        "content-length": str(len(file_content)),
        "host": hostname,
    }

    authorization = _build_authorization(
        secret_id=credential.secret_id,
        secret_key=credential.secret_key,
        method="PUT",
        pathname=pathname,
        headers=sign_headers,
        start_time=start_time,
        expired_time=expired_time,
    )

    url = f"https://{hostname}{pathname}"
    logger.log(f"  PUT {url}")
    logger.log(f"  content_type={content_type}")
    req = urllib.request.Request(
        url,
        data=file_content,
        headers={
            "Content-Type": content_type,
            "Content-Length": str(len(file_content)),
            "Authorization": authorization,
            "x-cos-security-token": credential.token,
        },
        method="PUT",
    )

    try:
        with urllib.request.urlopen(req) as resp:
            if resp.status < 200 or resp.status >= 300:
                body = resp.read().decode("utf-8", errors="replace")
                logger.log_error(f"COS 上传失败 (HTTP {resp.status}): {body}")
                raise RuntimeError(
                    f"COS 上传失败 (HTTP {resp.status}): {body}"
                )
            logger.log(f"  上传成功 (HTTP {resp.status})")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        logger.log_error(f"COS 上传失败 (HTTP {e.code}): {body}")
        raise RuntimeError(f"COS 上传失败 (HTTP {e.code}): {body}") from e
