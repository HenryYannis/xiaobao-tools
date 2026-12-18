# -*- coding: utf-8 -*-
"""
机房教学策略配置工具 - 手动检查更新

抓取工具专属下载页，从 <应用名>-v<版本>.exe 文件名中解析最高版本。
检查失败时抛出包含原因的异常，不会把失败当成已是最新版本。
"""

import logging
import os
import re
import sys
import urllib.error
import urllib.request
from typing import NamedTuple

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _CURRENT_DIR not in sys.path:
    sys.path.insert(0, _CURRENT_DIR)

from config import (
    APP_EXE_NAME,
    APP_VERSION,
    DOWNLOAD_MIRROR_URL,
    UPDATE_MAX_RESPONSE_BYTES,
    UPDATE_REQUEST_TIMEOUT,
    UPDATE_USER_AGENT,
)

logger = logging.getLogger(__name__)

_VERSION_PATTERN = re.compile(r"^[vV]?(\d+(?:\.\d+)*)$")
_MIRROR_FILENAME_PATTERN = re.compile(
    re.escape(APP_EXE_NAME) + r"-v(\d+(?:\.\d+)*)\.exe", re.IGNORECASE
)


class UpdateCheckError(RuntimeError):
    """检查更新失败（网络、响应格式或版本号非法等）。"""


class UpdateCheckResult(NamedTuple):
    latest_version: str
    current_version: str
    has_update: bool
    download_url: str


def parse_version(text):
    """把 v1.3.2 / 1.3.2 这类版本号解析为整数元组，格式非法时抛出 ValueError。"""
    if not isinstance(text, str):
        raise ValueError("版本号必须是字符串")
    match = _VERSION_PATTERN.match(text.strip())
    if not match:
        raise ValueError(f"无法解析的版本号：{text!r}")
    return tuple(int(part) for part in match.group(1).split("."))


def format_version(version):
    """把版本号元组或字符串格式化为不带前缀 v 的点分字符串。"""
    if isinstance(version, str):
        version = parse_version(version)
    return ".".join(str(part) for part in version)


def compare_versions(version_a, version_b):
    """按点分整数逐段比较版本号，较短的一段按 0 补齐；返回 -1 / 0 / 1。"""
    if isinstance(version_a, str):
        version_a = parse_version(version_a)
    if isinstance(version_b, str):
        version_b = parse_version(version_b)
    length = max(len(version_a), len(version_b))
    for index in range(length):
        part_a = version_a[index] if index < len(version_a) else 0
        part_b = version_b[index] if index < len(version_b) else 0
        if part_a != part_b:
            return 1 if part_a > part_b else -1
    return 0


def is_newer_version(latest_version, current_version):
    return compare_versions(latest_version, current_version) > 0


def get_download_page_url():
    return DOWNLOAD_MIRROR_URL


def _http_get(url):
    headers = {"User-Agent": UPDATE_USER_AGENT}
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=UPDATE_REQUEST_TIMEOUT) as response:
            data = response.read(UPDATE_MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise UpdateCheckError(f"HTTP {exc.code} {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise UpdateCheckError(f"网络错误：{exc.reason}") from exc
    except (TimeoutError, OSError) as exc:
        raise UpdateCheckError(f"请求失败：{exc}") from exc
    if len(data) > UPDATE_MAX_RESPONSE_BYTES:
        raise UpdateCheckError(f"响应内容超过大小上限 {UPDATE_MAX_RESPONSE_BYTES} 字节")
    return data


def _fetch_latest_version():
    raw = _http_get(DOWNLOAD_MIRROR_URL)
    text = raw.decode("utf-8", errors="replace")
    versions = [
        tuple(int(part) for part in match.group(1).split("."))
        for match in _MIRROR_FILENAME_PATTERN.finditer(text)
    ]
    if not versions:
        raise UpdateCheckError(f"下载页中未找到 {APP_EXE_NAME}-v<版本>.exe 文件名")
    return max(versions)


def check_for_update(current_version=APP_VERSION):
    """检查最新版本；失败时抛出包含原因信息的 UpdateCheckError。"""
    try:
        latest = _fetch_latest_version()
    except UpdateCheckError as exc:
        logger.warning("检查更新失败：%s", exc)
        raise UpdateCheckError(f"下载页检查失败：{exc}") from exc

    current_tuple = parse_version(current_version)
    latest_version = format_version(latest)
    current_text = format_version(current_tuple)
    has_update = compare_versions(latest, current_tuple) > 0
    result = UpdateCheckResult(
        latest_version=latest_version,
        current_version=current_text,
        has_update=has_update,
        download_url=get_download_page_url(),
    )
    logger.info(
        "检查更新完成：当前 v%s，最新 v%s，%s",
        current_text,
        latest_version,
        "发现新版本" if has_update else "已是最新版本",
    )
    return result
