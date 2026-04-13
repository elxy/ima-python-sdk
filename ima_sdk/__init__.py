"""IMA Python SDK — 知识库和笔记操作。

用法::

    from ima_sdk import ImaClient, KnowledgeBaseManager, NotesManager

    client = ImaClient()
    kb = KnowledgeBaseManager(client)
    notes = NotesManager(client)

    # 搜索知识库
    results = kb.search_knowledge_base("我的资料")

    # 上传文件到知识库
    kb.upload_file("/path/to/report.pdf", knowledge_base_id="xxx")

    # 创建笔记
    doc_id = notes.create("# 标题\\n\\n正文内容")

    # 搜索笔记
    docs, total, is_end = notes.search("会议记录")
"""

__version__ = "0.1.0"

from .client import ImaApiError, ImaClient
from .cos_uploader import cos_upload
from .file_checker import check_file
from .knowledge_base import KnowledgeBaseManager
from .notes import NotesManager
from .types import (
    AddableKnowledgeBaseInfo,
    CheckRepeatedNameResult,
    ContentFormat,
    CosCredential,
    CreateMediaResult,
    DocBasic,
    FileCheckResult,
    FileInfo,
    FolderType,
    ImportURLResult,
    KBFolderInfo,
    KnowledgeBaseInfo,
    KnowledgeInfo,
    KnowledgeListResult,
    MediaType,
    NoteBookInfo,
    NoteFolderItem,
    SearchedDoc,
    SearchedKnowledgeBaseInfo,
    SearchedKnowledgeInfo,
    SearchType,
    SortType,
)

__all__ = [
    # 核心
    "ImaClient",
    "ImaApiError",
    # 管理器
    "KnowledgeBaseManager",
    "NotesManager",
    # 工具函数
    "check_file",
    "cos_upload",
    # 类型
    "KnowledgeBaseInfo",
    "KnowledgeInfo",
    "KBFolderInfo",
    "AddableKnowledgeBaseInfo",
    "SearchedKnowledgeBaseInfo",
    "SearchedKnowledgeInfo",
    "ImportURLResult",
    "CosCredential",
    "FileInfo",
    "CreateMediaResult",
    "CheckRepeatedNameResult",
    "KnowledgeListResult",
    "FileCheckResult",
    "DocBasic",
    "NoteFolderItem",
    "NoteBookInfo",
    "SearchedDoc",
    # 枚举
    "MediaType",
    "ContentFormat",
    "SearchType",
    "SortType",
    "FolderType",
]
