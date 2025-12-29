# tg_monitor/channel_classes.py

import logging
from pathlib import Path
import sqlite3
from typing import Optional

from telethon.client import TelegramClient
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.errors import ChannelPrivateError, ChannelInvalidError

from tg_monitor.data_models import ChannelData

logger = logging.getLogger(__name__)


class ChannelFetcher:
    """
    Получает метаданные канала из Telegram API.
    Вызывается, когда канал не найден в БД.
    """

    def __init__(self, client: TelegramClient) -> None:
        """
        Args:
            client: Экземпляр TelegramClient.
        """
        self.client = client

    async def fetch_metadata(self, channel_name: str) -> Optional[dict]:
        """
        Загружает метаданные канала (id, title, username, about).

        Args:
            channel_name: Имя канала (с @ или без).

        Returns:
            Словарь с метаданными или None в случае ошибки.
        """
        try:
            channel_entity = await self.client.get_entity(channel_name)

            logger.debug(
                f"Channel entity fetched: ref={channel_name} → "
                f"id={channel_entity.id}, title={getattr(channel_entity, 'title', 'N/A')!r}, "
                f"username=@{getattr(channel_entity, 'username', 'N/A')}"
            )

            about = getattr(channel_entity, 'about', None)
            if about is None:
                try:
                    full = await self.client(GetFullChannelRequest(channel_entity))
                    about = getattr(full.full_chat, 'about', None)
                    logger.info(
                        f'Got channel description for {channel_entity.username}' if about else 'No channel description'
                    )
                except (ChannelPrivateError, ChannelInvalidError):
                    # Канал существует, но нет доступа — описание неизвестно
                    logger.warning(f'No access to channel {channel_name}')
                except Exception as e:
                    logger.warning(
                        f'Cannot get description for {channel_name}: {e}')

            # Исправлено: ключ соответствует ChannelData.about
            channel_data = {
                'id': channel_entity.id,
                'channel_title': channel_entity.title,
                'channel_name': getattr(channel_entity, 'username', None),
                'about': about
            }

            return channel_data
        except Exception as e:
            logger.warning(f'Cannot get channel {channel_name}: {e}')
            return None


class ChannelRepository:
    """
    Работает с каналами: загружает из БД, создаёт через ChannelFetcher при необходимости.
    Обновляет last_message_id.
    """

    class _DB:
        """
        Внутренний класс для работы с SQLite.
        """

        def __init__(self, db_path: str) -> None:
            self.db_path = Path(db_path)
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(self.db_path)
            self.conn.row_factory = sqlite3.Row  # позволяет обращаться к столбцам по имени
            self._init_db()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

        def _init_db(self) -> None:
            """
            Создаёт таблицу channels, если её нет.
            """
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS channels (
                    channel_id INTEGER PRIMARY KEY,
                    channel_name TEXT,
                    channel_title TEXT,
                    channel_about TEXT,
                    last_message_id INTEGER NOT NULL DEFAULT 0
                )
            """)
            self.conn.commit()

        def save_channel(self, data: dict) -> bool:
            """
            Сохраняет или обновляет канал в БД.

            Args:
                data: Словарь с полями id, channel_name, channel_title, about, last_message_id.

            Returns:
                True, если успешно.
            """
            try:
                # Исправлено: ключ 'about' из fetch_metadata теперь сохраняется как channel_about
                self.conn.execute("""
                INSERT INTO channels (
                    channel_id, channel_name, channel_title, channel_about, last_message_id
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(channel_id) DO UPDATE SET
                    channel_name = excluded.channel_name,
                    channel_title = excluded.channel_title,
                    channel_about = excluded.channel_about,
                    last_message_id = excluded.last_message_id
                """, (
                    data['id'],
                    data.get('channel_name'),
                    data.get('channel_title', ''),
                    data.get('about', ''),  # ключ 'about' из fetch_metadata
                    data.get('last_message_id', 0)
                ))
                self.conn.commit()
                logger.info(f"Channel saved/updated: id={data['id']}")
                return True
            except Exception as e:
                logger.error(
                    f"Failed to save channel id={data.get('id', 'UNKNOWN')}: {e}")
                return False

        def get_channel(self, channel_ref: str | int) -> Optional[dict]:
            """
            Получает канал из БД по ID или имени.

            Args:
                channel_ref: ID (int) или имя (str) канала.

            Returns:
                Словарь с данными канала или None.
            """
            try:
                if isinstance(channel_ref, int):
                    row = self.conn.execute(
                        "SELECT * FROM channels WHERE channel_id = ?",
                        (channel_ref,)
                    ).fetchone()
                elif isinstance(channel_ref, str):
                    clean_name = channel_ref.lstrip('@')
                    row = self.conn.execute(
                        "SELECT * FROM channels WHERE channel_name = ?",
                        (clean_name,)
                    ).fetchone()
                else:
                    raise TypeError(
                        f"Expected str or int, got {type(channel_ref)}")

                if row:
                    result = dict(row)
                    logger.debug(f"Channel loaded from db: {channel_ref}")
                    return result
                else:
                    logger.debug(f"Channel not found: {channel_ref}")
                    return None
            except Exception as e:
                logger.error(f"Failed to fetch channel {channel_ref}: {e}")
                return None

        def update_last_message_id(self, channel_id: int, new_id: int) -> bool:
            """
            Обновляет last_message_id для канала.

            Args:
                channel_id: ID канала.
                new_id: Новый ID последнего сообщения.

            Returns:
                True, если обновление прошло успешно.
            """
            try:
                cur = self.conn.execute(
                    "UPDATE channels SET last_message_id = ? WHERE channel_id = ?",
                    (new_id, channel_id)
                )
                self.conn.commit()
                updated = cur.rowcount > 0
                if updated:
                    logger.debug(
                        f"Updated last_message_id for channel {channel_id} to {new_id}")
                else:
                    logger.warning(
                        f"Channel {channel_id} not found for update")
                return updated
            except Exception as e:
                logger.error(
                    f"Failed to update last_message_id for {channel_id}: {e}")
                return False

        def close(self):
            """
            Закрывает соединение с БД.
            """
            if self.conn:
                self.conn.close()
                logger.debug("DB connection closed.")

    def __init__(self, fetcher: ChannelFetcher, db_path: str):
        """
        Args:
            fetcher: Экземпляр ChannelFetcher.
            db_path: Путь к файлу БД.
        """
        self.fetcher = fetcher
        self.db = self._DB(db_path)

    async def get_or_create(self, channel_name: str) -> Optional[ChannelData]:
        """
        Возвращает канал из БД или создаёт новый, если его нет.

        Args:
            channel_name: Имя канала (с @ или без).

        Returns:
            ChannelData или None в случае ошибки.
        """
        channel_dict = self.db.get_channel(channel_name)
        if channel_dict:
            logger.debug(f"Channel {channel_name} found in DB.")
            channel = ChannelData(
                id=channel_dict['channel_id'],
                channel_name=channel_dict.get('channel_name'),
                channel_title=channel_dict.get('channel_title'),
                # исправлено: channel_about -> about
                about=channel_dict.get('channel_about'),
                last_message_id=channel_dict.get('last_message_id'),
                messages=[]  # инициализируется как пустой список
            )
        else:
            logger.debug(
                f"Channel {channel_name} not found in DB, fetching from API...")
            channel_data = await self.fetcher.fetch_metadata(channel_name=channel_name)
            if not channel_data:
                logger.error(f"Failed to fetch metadata for {channel_name}")
                return None

            channel = ChannelData(
                id=channel_data['id'],
                channel_name=channel_data.get('channel_name'),
                channel_title=channel_data.get('channel_title'),
                about=channel_data.get('about'),
                last_message_id=None,  # при создании last_message_id == None
                messages=[]
            )
            # Сохраняем в БД
            self.db.save_channel(channel_data)

        return channel

    def update_last_message_id(self, channel: ChannelData) -> bool:
        """
        Обновляет last_message_id в БД на основе ChannelData.

        Args:
            channel: Объект ChannelData с обновлённым last_message_id.

        Returns:
            True, если обновление прошло успешно.
        """
        if channel.last_message_id is None:
            logger.warning(
                f"Cannot update last_message_id for {channel.channel_name}: last_message_id is None")
            return False
        return self.db.update_last_message_id(channel.id, channel.last_message_id)

    def close(self):
        """
        Закрывает соединение с БД.
        """
        self.db.close()
