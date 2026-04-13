"""IMA OpenAPI 核心客户端。

提供 HTTP 请求封装、认证管理和统一错误处理。
"""

from __future__ import annotations

import json
import os
import shlex
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional

from . import logger


class ImaApiError(Exception):
    """IMA API 调用异常。"""

    def __init__(self, retcode: int, errmsg: str, data: Any = None):
        self.retcode = retcode
        self.errmsg = errmsg
        self.data = data
        super().__init__(f"[{retcode}] {errmsg}")


class ImaClient:
    """IMA OpenAPI 核心客户端。

    凭证来源优先级：
    1. 构造参数
    2. 环境变量 IMA_OPENAPI_CLIENTID / IMA_OPENAPI_APIKEY
    3. 配置文件 ~/.config/ima/client_id / ~/.config/ima/api_key

    用法::

        client = ImaClient()
        data = client.post("openapi/wiki/v1/get_knowledge_base", {"ids": ["xxx"]})
    """

    BASE_URL = "https://ima.qq.com"

    def __init__(
        self,
        client_id: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        *,
        curl_mode: bool = False,
    ):
        self.base_url = (base_url or self.BASE_URL).rstrip("/")
        self.curl_mode = curl_mode
        self._client_id = client_id or self._resolve_credential("client_id")
        self._api_key = api_key or self._resolve_credential("api_key")

        if not self._client_id or not self._api_key:
            raise ValueError(
                "缺少 IMA 凭证。请通过以下方式之一提供：\n"
                "  1. ImaClient(client_id=..., api_key=...)\n"
                "  2. 环境变量 IMA_OPENAPI_CLIENTID / IMA_OPENAPI_APIKEY\n"
                "  3. 配置文件 ~/.config/ima/client_id / ~/.config/ima/api_key"
            )

    @staticmethod
    def _resolve_credential(name: str) -> Optional[str]:
        """按优先级解析凭证：环境变量 > 配置文件。"""
        # 环境变量
        env_key = f"IMA_OPENAPI_{name.upper()}"
        # client_id -> IMA_OPENAPI_CLIENTID, api_key -> IMA_OPENAPI_APIKEY
        env_key = env_key.replace("CLIENT_ID", "CLIENTID").replace("API_KEY", "APIKEY")
        value = os.environ.get(env_key)
        if value:
            return value.strip()

        # 配置文件
        config_path = Path.home() / ".config" / "ima" / name
        if config_path.is_file():
            return config_path.read_text(encoding="utf-8").strip()

        return None

    def _build_headers(self) -> Dict[str, str]:
        return {
            "ima-openapi-clientid": self._client_id,
            "ima-openapi-apikey": self._api_key,
            "Content-Type": "application/json",
        }

    def _print_curl(self, method: str, url: str, headers: Dict[str, str], payload: bytes) -> None:
        """输出等价的 curl 命令到 stderr。"""
        parts = ["curl", "-X", method, shlex.quote(url)]
        for k, v in headers.items():
            parts.append(f"-H {shlex.quote(f'{k}: {v}')}")
        if payload:
            parts.append(f"-d {shlex.quote(payload.decode('utf-8'))}")
        print(" \\\n  ".join(parts), file=sys.stderr)

    # 连接级别重试配置（应对 SSL 握手瞬断）
    _CONNECT_RETRIES = 3
    _CONNECT_RETRY_DELAY = 1  # 秒

    def post(self, path: str, body: Optional[dict] = None) -> dict:
        """发送 POST 请求并返回响应 JSON。

        API 直接返回业务数据 JSON，通过 HTTP 状态码判断成败。
        对 SSL 握手瞬断自动重试。

        Args:
            path: API 路径，例如 ``openapi/wiki/v1/get_knowledge_base``
            body: 请求体字典

        Returns:
            API 返回的 JSON 字典

        Raises:
            ImaApiError: HTTP 错误或响应体包含错误信息
            urllib.error.URLError: 网络异常
        """
        url = f"{self.base_url}/{path.lstrip('/')}"
        req_body = body or {}
        payload = json.dumps(req_body, ensure_ascii=False).encode("utf-8")
        logger.log_request("POST", url, req_body)
        if self.curl_mode:
            self._print_curl("POST", url, self._build_headers(), payload)

        raw: str = ""
        status: int = 0
        for attempt in range(self._CONNECT_RETRIES):
            req = urllib.request.Request(
                url,
                data=payload,
                headers=self._build_headers(),
                method="POST",
            )
            try:
                with urllib.request.urlopen(req) as resp:
                    raw = resp.read().decode("utf-8")
                    status = resp.status
                break
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", errors="replace")
                logger.log_error(f"HTTP {e.code}: {raw}")
                raise ImaApiError(
                    retcode=e.code,
                    errmsg=raw,
                ) from e
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLEOFError) and attempt < self._CONNECT_RETRIES - 1:
                    logger.log(f"  SSL 连接中断，{self._CONNECT_RETRY_DELAY}s 后重试 ({attempt + 1}/{self._CONNECT_RETRIES})")
                    time.sleep(self._CONNECT_RETRY_DELAY)
                    continue
                raise

        result = json.loads(raw)

        # 兼容三种响应格式：
        # 1. 有 retcode 包装: {"retcode": 0, "errmsg": "ok", "data": {...}}
        # 2. 有 code 包装:    {"code": 0, "msg": "success", "data": {...}}
        # 3. 直接返回数据:    {"addable_knowledge_base_list": [...], "is_end": true}
        if "retcode" in result:
            retcode = result["retcode"]
            if retcode != 0:
                logger.log_error(f"API 错误 [{retcode}] {result.get('errmsg', '')}: {raw}")
                raise ImaApiError(
                    retcode=retcode,
                    errmsg=result.get("errmsg", "未知错误"),
                    data=result.get("data"),
                )
            logger.log_response(status, f"retcode=0, data keys={list(result.get('data', {}).keys())}")
            return result.get("data", {})

        if "code" in result:
            code = result["code"]
            if code != 0:
                logger.log_error(f"API 错误 [{code}] {result.get('msg', '')}: {raw}")
                raise ImaApiError(
                    retcode=code,
                    errmsg=result.get("msg", "未知错误"),
                    data=result.get("data"),
                )
            logger.log_response(status, f"code=0, data keys={list(result.get('data', {}).keys())}")
            return result.get("data", {})

        logger.log_response(status, f"keys={list(result.keys())}")
        return result

    def post_raw(self, path: str, body: Optional[dict] = None) -> dict:
        """发送 POST 请求并返回完整响应（不捕获 HTTP 错误）。"""
        return self.post(path, body)

    def paginate(
        self,
        path: str,
        body: dict,
        items_key: str,
        *,
        cursor_field: str = "cursor",
        next_cursor_field: str = "next_cursor",
        is_end_field: str = "is_end",
        limit: int = 50,
        limit_field: str = "limit",
        initial_cursor: str = "",
    ) -> Generator[dict, None, None]:
        """游标翻页迭代器，逐页 yield data 字典。

        自动处理游标翻页逻辑，每次 yield 一页的 data 字典。

        Args:
            path: API 路径
            body: 请求体基础参数（不包含 cursor/limit）
            items_key: data 中包含列表数据的字段名
            cursor_field: 请求体中游标参数名
            next_cursor_field: 返回中下一页游标字段名
            is_end_field: 返回中是否结束字段名
            limit: 每页数量
            limit_field: 请求体中 limit 参数名
            initial_cursor: 初始游标值
        """
        cursor = initial_cursor
        page = 0
        while True:
            page += 1
            req_body = {**body, cursor_field: cursor, limit_field: limit}
            logger.log_step(f"翻页请求 (第 {page} 页)", f"cursor={cursor!r}")
            data = self.post(path, req_body)
            items_count = len(data.get(items_key, []))
            logger.log(f"  本页获取 {items_count} 条 {items_key}")
            yield data

            if data.get(is_end_field, True):
                logger.log(f"  已到最后一页 (共 {page} 页)")
                break
            next_cursor = data.get(next_cursor_field, "")
            if not next_cursor:
                logger.log(f"  无下一页游标，结束翻页 (共 {page} 页)")
                break
            cursor = next_cursor

    def paginate_items(
        self,
        path: str,
        body: dict,
        items_key: str,
        item_factory: Callable[[dict], Any],
        **kwargs: Any,
    ) -> List[Any]:
        """翻页并收集所有条目到列表。

        Args:
            path: API 路径
            body: 请求体基础参数
            items_key: data 中包含列表数据的字段名
            item_factory: 将单个条目字典转换为对象的工厂函数
            **kwargs: 传递给 paginate 的额外参数

        Returns:
            所有页面合并后的条目列表
        """
        results: List[Any] = []
        for data in self.paginate(path, body, items_key, **kwargs):
            for item in data.get(items_key, []):
                results.append(item_factory(item))
        return results
