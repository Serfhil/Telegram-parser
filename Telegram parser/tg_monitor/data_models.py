# tg_monitor/data_models.py

from typing import List, Optional, Tuple
from dataclasses import dataclass, field
import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class MessageData:
    """
    Модель данных для одного логического сообщения (включая альбомы).

    Поля, получаемые из Telegram:
    - id, full_text, time_object, channel_id — обязательные
    - reactions, comments, has_media — опциональные
    - photo_paths — временные пути (если сохранялись), но в новой архитектуре не используются

    Поля, заполняемые позже:
    - image_text — результат OCR
    - is_interesting — результат анализа (LLM / правила)
    """
    id: int
    full_text: str
    time_object: datetime.datetime
    channel_id: int
    channel_name: str  # ← добавлено для корректной генерации ссылки

    reactions: List[Tuple[str, int]] = field(default_factory=list)
    comments: int = 0
    has_media: bool = False
    # deprecated: не используется в "на лету" OCR
    photo_paths: Optional[List[str]] = None
    is_interesting: bool = False

    # Результат OCR: список строк текста с изображений в порядке следования
    image_text: List[str] = field(default_factory=list)

    @property
    def message_link(self) -> str:
        """
        Формирует корректную ссылку на сообщение вида: https://t.me/channel_name/id
        """
        # Исправлено: channel_name существует, пробелы убраны
        return f"https://t.me/{self.channel_name}/{self.id}"

    @property
    def short_text(self) -> str:
        """Короткий вариант текста (макс. 40 символов + ...)"""
        short_text_length = 40
        if len(self.full_text) > short_text_length:
            return self.full_text[:short_text_length] + '...'
        return self.full_text

    @property
    def time(self) -> str:
        """Время в формате 'YYYY-MM-DD HH:MM'"""
        return self.time_object.strftime("%Y-%m-%d %H:%M")

    def bot_return_data(self) -> dict:
        """
        Подготавливает данные для отправки через Telegram-бота.
        """
        return {
            'id': self.id,
            'full_text': self.full_text,
            'short_text': self.short_text,
            'message_link': self.message_link,
            'is_interesting': self.is_interesting
        }

    def qwen_ready_data(self) -> dict:
        """
        Подготавливает данные для передачи в LLM (например, qwen).
        Включает текст сообщения и распознанный текст с изображений.
        """
        result = {
            'full_text': self.full_text,
            'time': self.time,
            'has_media': self.has_media,
        }
        if self.reactions:
            result['reactions'] = self.reactions
        if self.comments:
            result['comments'] = self.comments
        if self.image_text:
            result['image_text'] = self.image_text  # ← добавлено
        return result


@dataclass
class ChannelData:
    """
    Модель данных для канала.

    Immutable (редко меняются):
    - id, channel_name, channel_title

    Temporary (в RAM, не сохраняются в БД):
    - messages — список MessageData

    Mutable (меняются при каждом цикле):
    - last_message_id — ID последнего обработанного сообщения
    - about — описание канала
    """
    id: int
    channel_name: str
    channel_title: str

    messages: List[MessageData] = field(default_factory=list)
    about: Optional[str] = None
    last_message_id: Optional[int] = None

    def __str__(self) -> str:
        return f'Channel. Name - {self.channel_name}. Id - {self.id}'

    def add_message(self, message: MessageData) -> None:
        """
        Добавляет сообщение в список.
        """
        self.messages.append(message)

    def update_last_id(self) -> None:
        """
        Обновляет last_message_id до максимального ID в messages.
        """
        if self.messages:
            new_id = max(m.id for m in self.messages)
            self.last_message_id = new_id

    def clear_messages(self) -> None:
        """
        Очищает список сообщений (освобождает память).
        """
        self.messages.clear()

    def to_dict(self) -> dict:
        """
        Преобразует объект в словарь (для будущей сериализации или API).
        """
        pass  # реализуется позже

    def filter_interesting(self) -> List[MessageData]:
        """
        Возвращает только интересные сообщения (по is_interesting).
        """
        pass  # реализуется позже


@dataclass
class ParsedMessageResult:
    """
    Результат анализа сообщения LLM.
    Содержит извлечённые сущности: товар, цена, ссылка и т.д.
    """
    product_name: str
    price: str
    message_link: str
    is_interesting: bool = True

    def to_dict(self) -> dict:
        """
        Преобразует объект в словарь (для сериализации или отправки).
        """
        pass  # реализуется позже
