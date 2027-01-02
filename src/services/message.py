import logging
from typing import Literal
from uuid import UUID, uuid4

from fastapi import UploadFile

from src.exceptions.storage import (
    FileNotFoundException,
    FileSizeLimitException,
    InvalidUrlException,
    MissingMimeType,
    UnsupportedFileException,
)
from src.models.message import Message
from src.repository.messages import MessagesRepository
from src.storage.supabase_storage import SupabaseFilesStorage

logger = logging.getLogger(__name__)

ContentType = Literal["text", "image", "audio", "video", "pdf"]

MAX_FILE_SIZE = 50 * 1024 * 1024


def get_content_type(mime_type: str | None) -> ContentType:
    if not mime_type:
        raise MissingMimeType("Missing MIME type")
    if mime_type == "application/pdf":
        return "pdf"

    match mime_type.split("/")[0]:
        case "image":
            return "image"
        case "audio":
            return "audio"
        case "video":
            return "video"
        case _:
            raise UnsupportedFileException(f"Unsupported file type: {mime_type}")


class MessageService:
    def __init__(
        self, messages: MessagesRepository, file_storage: SupabaseFilesStorage
    ):
        self.messages = messages
        self.file_storage = file_storage

    def _add_url(self, message: Message) -> Message:
        """
            message
                the message which file_path we extract and give to storage.get_url. If the message's
                content type is not any file type, The message is skipped.
        Parameters for storage.get_url
            path
                file path to be downloaded, including the current file name.
            expires_in
                number of seconds until the signed URL expires.
        """
        if message.file_path:  # only messages with a file
            try:
                message.file_url = self.file_storage.get_url(message.file_path)
            except FileNotFoundException:
                logger.warning("Missing file: %s", message.file_path)

        return message

    def get_all(self, chat_id: UUID) -> list[Message]:
        messages = self.messages.get_all(chat_id)
        for message in messages:
            message = self._add_url(message)

        return messages

    def get_by_id(self, uid: UUID) -> Message:
        message = self.messages.get_by_id(uid)
        message = self._add_url(message)
        return message

    async def insert(self, message: Message, file: UploadFile | None = None) -> Message:
        """Message file limit: 50MB"""
        message.message_id = uuid4()

        if file:
            file_bytes = await file.read(MAX_FILE_SIZE + 1)
            if len(file_bytes) > MAX_FILE_SIZE:
                raise FileSizeLimitException(
                    f"The file exceeds the limit of {MAX_FILE_SIZE}"
                )
            filename = file.filename or "untitled"
            mime_type = file.content_type
            if not mime_type:
                raise MissingMimeType("Missing MIME type")

            message.content_type = get_content_type(file.content_type)
            message.file_path = self.file_storage.upload_file(
                file_bytes=file_bytes,
                filename=filename,
                mime_type=file.content_type,
                chat_id=message.chat_id,
                message_id=message.message_id,
            )

        try:
            saved = self.messages.insert(message)
        except Exception as error:
            logger.error(error)
            if message.file_path:
                self.file_storage.delete(message.file_path)
            raise

        if saved.file_path:
            try:
                saved.file_url = self.file_storage.get_url(saved.file_path)
            except FileNotFoundException as error:
                logger.warning(error)
        return saved

    def get_last_messages(self, chat_id: UUID) -> list[Message]:
        messages = self.messages.get_last_messages(chat_id)
        for message in messages:
            message = self._add_url(message)
        return messages

    def get_file_url(self, path: str) -> str:
        """
        Parameters
            path
                file path to be downloaded, including the current file name.
            By default the url expires in 3600 seconds
        """
        try:
            url: str | None = self.file_storage.get_url(path)
            if not url:
                raise InvalidUrlException("Invalid url from url_storage")
            return url
        except FileNotFoundException as error:
            logger.error("Missing file: %s detain: %s", path, error)
            raise
