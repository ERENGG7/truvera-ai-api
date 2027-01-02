import logging
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from supabase_auth.types import User

from src.dependencies.dependencies import get_current_user, get_message_service
from src.exceptions.storage import (
    FileNotFoundException,
    InvalidUrlException,
    MissingMimeType,
    FileSizeLimitException,
)
from src.models.message import Message
from src.services.message import MessageService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/messages", tags=["Messages"])


@router.post("/add")
async def add_message(
    chat_id: Annotated[UUID, Form()],
    user: Annotated[User, Depends(get_current_user)],
    messages: Annotated[MessageService, Depends(get_message_service)],
    content: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, Form()] = None,
) -> dict[str, Any]:
    try:
        message = Message(chat_id=chat_id, content=content)
        message = await messages.insert(message=message, file=file)
        return {"data": message}
    except MissingMimeType as error:
        raise HTTPException(status_code=415, detail="Missing file type") from error
    except Exception as error:
        logger.error("description: %s", error)
        raise HTTPException(
            status_code=500, detail="Internal Server Error"
        ) from error  # TODO: Replace status code and messages anfter creating custom exceptions for message_repository
    except FileSizeLimitException as error:
        logger.error("description: %s", error)
        raise HTTPException(
            status_code=500, detail="The file exceeds the limit"
        ) from error


@router.get("/all/{chat_id}")
def get_all_messages(
    chat_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    messages: Annotated[MessageService, Depends(get_message_service)],
) -> dict[str, Any]:

    messages = messages.get_all(chat_id=chat_id)
    return {"data": messages}


@router.get("/{message_id}")
def get_by_id(
    message_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    messages: Annotated[MessageService, Depends(get_message_service)],
) -> dict[str, Any]:
    message = messages.get_by_id(uid=message_id)
    return {"data": message}


@router.get("/last/{chat_id}")
def get_lest_messages(
    chat_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    messages: Annotated[MessageService, Depends(get_message_service)],
) -> dict[str, Any]:
    messages = messages.get_all(chat_id=chat_id)
    return {"data": messages}


@router.get("/url/{file_path}")
def get_image_url(
    file_path: str,
    user: Annotated[User, Depends(get_current_user)],
    messages: Annotated[MessageService, Depends(get_message_service)],
) -> dict[str, Any]:
    try:
        url: str = messages.get_file_url(file_path)
        return {"data": url}
    except FileNotFoundException as error:
        raise HTTPException(status_code=404, detail="File not found") from error
    except InvalidUrlException as error:
        raise HTTPException(
            status_code=500, detail="Could not create file URL"
        ) from error
