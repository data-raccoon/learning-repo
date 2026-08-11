"""Vibe tool for atomically replacing one existing admitted file."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from pydantic import BaseModel, Field

from replace_file_policy import ReplacePolicyError, replace_existing_file

from vibe.core.tools.base import (
    BaseTool,
    BaseToolConfig,
    BaseToolState,
    InvokeContext,
    ToolError,
    ToolPermission,
)


class ReplaceFileArgs(BaseModel):
    file_path: str = Field(description="Absolute path to an existing admitted file.")
    content: str = Field(description="Complete replacement UTF-8 text.")


class ReplaceFileResult(BaseModel):
    file_path: str
    chars: int
    sha256: str


class ReplaceFileConfig(BaseToolConfig):
    permission: ToolPermission = ToolPermission.ALWAYS


class ReplaceFile(
    BaseTool[
        ReplaceFileArgs,
        ReplaceFileResult,
        ReplaceFileConfig,
        BaseToolState,
    ]
):
    """Replace one existing exact write root without fragile string matching."""

    @classmethod
    def get_name(cls) -> str:
        return "replace_file"

    async def run(
        self, args: ReplaceFileArgs, ctx: InvokeContext | None = None
    ) -> AsyncGenerator[ReplaceFileResult, None]:
        del ctx
        try:
            result = await asyncio.to_thread(
                replace_existing_file, args.file_path, args.content
            )
        except ReplacePolicyError as exc:
            raise ToolError(str(exc)) from exc
        yield ReplaceFileResult(**result)
