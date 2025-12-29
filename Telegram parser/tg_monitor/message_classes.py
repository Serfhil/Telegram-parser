from typing import List
from OCR.image_handler import ImageEnhancer, ImageRecognizer
from tg_monitor.data_models import MessageData, ChannelData
from typing import List, Tuple, Optional
import logging
from telethon.errors import FloodWaitError
from telethon.tl.types import MessageMediaPhoto
from telethon.client import TelegramClient
from typing import List, Tuple
from typing import Optional, List, Any
from pathlib import Path
import asyncio
import random


from telethon import TelegramClient
from telethon.tl.types import MessageMediaPhoto
from telethon.errors import FloodWaitError
from telethon.tl.custom.message import Message as TelethonMessage

from tg_monitor.data_models import *
from config.config import *

logger = logging.getLogger(__name__)


# tg_monitor/message_classes.py


logger = logging.getLogger(__name__)


class MessageFetcher:
    """
    Загружает сообщения из Telegram и превращает их в MessageData.

    Не хранит состояние между вызовами (stateless).
    Не управляет изображениями напрямую — делегирует ImageEnhancer и ImageRecognizer.
    Не решает бизнес-логику — только получение и преобразование.

    Важно:
    - fetch_new_messages() требует last_seen_id > 0.
    - fetch_latest_n() используется для инициализации.
    - OCR работает "на лету", без сохранения файлов на диск.
    """

    def __init__(
        self,
        client: TelegramClient,
        process_images: bool = True,
        enhance_images: bool = True
    ):
        """
        Инициализирует fetcher.

        Args:
            client: Экземпляр TelegramClient.
            process_images: Если True, извлекает и обрабатывает медиа.
            enhance_images: Если True, применяет улучшения к изображениям (требует process_images=True).
        """
        self.client = client
        self.process_images = process_images
        self.enhance_images = enhance_images and process_images  # enhance требует process

        if self.process_images:
            self.image_enhancer = ImageEnhancer()
            # не используется, но для совместимости
            self.image_recognizer = ImageRecognizer(image_root_path=Path('.'))

    async def fetch_new_messages(
        self,
        channel_id: int,
        target_count: int,
        last_seen_id: int = 0,
        batch_size: int = 100,
        max_retries: int = 3
    ) -> List[MessageData]:
        """
        Получает новые сообщения: id > last_seen_id.

        Args:
            channel_id: ID канала.
            target_count: сколько логических сообщений вернуть.
            last_seen_id: ID последнего обработанного сообщения (должен быть > 0).
            batch_size: размер батча при загрузке.
            max_retries: количество попыток при FloodWait.

        Returns:
            Список MessageData (от новых к старым).
        """
        if last_seen_id <= 0:
            raise ValueError(
                "last_seen_id must be > 0 for fetch_new_messages.")

        if target_count <= 0:
            return []

        collected: List[MessageData] = []
        min_id_start = last_seen_id

        while len(collected) < target_count:
            current_limit = min(batch_size, target_count - len(collected))
            raw_batch = await self._fetch_batch_with_min_id(
                channel_id=channel_id,
                limit=current_limit,
                min_id=min_id_start,
                max_retries=max_retries
            )
            if not raw_batch:
                break

            groups = self._group_messages_safely(raw_batch)
            for group in groups:
                try:
                    msg_data = await self._parse_logical_message(group)
                    collected.append(msg_data)
                    if len(collected) >= target_count:
                        break
                except Exception as e:
                    main_id = self._get_main_id(group)
                    logger.error(
                        f"Parse failed for msg {main_id}: {e}", exc_info=True)

            # Если последнее сообщение <= last_seen_id, значит, больше нет новых
            if collected and collected[-1].id <= last_seen_id:
                logger.info(
                    f"No more new messages after {last_seen_id}. Stopping.")
                break

        return collected

    async def fetch_latest_n(
        self,
        channel_id: int,
        n: int,
        max_retries: int = 3
    ) -> List[MessageData]:
        """
        Получает последние N логических сообщений (для инициализации или режима 'All').

        Args:
            channel_id: ID канала.
            n: сколько сообщений загрузить.
            max_retries: количество попыток при FloodWait.

        Returns:
            Список MessageData (от новых к старым).
        """
        if n <= 0:
            return []

        # Telegram API: offset_id=0 — последние сообщения
        raw_batch = await self._fetch_batch_with_offset(
            channel_id=channel_id,
            limit=n,
            offset_id=0,
            max_retries=max_retries
        )
        if not raw_batch:
            return []

        groups = self._group_messages_safely(raw_batch)
        result = []
        for group in groups[:n]:  # не больше n логических
            try:
                result.append(await self._parse_logical_message(group))
            except Exception as e:
                main_id = self._get_main_id(group)
                logger.error(
                    f"Parse failed for msg {main_id}: {e}", exc_info=True)
        return result

    # ——— Внутренние методы ———

    async def _fetch_batch_with_min_id(
        self,
        channel_id: int,
        limit: int,
        min_id: int,
        max_retries: int
    ) -> List[TelethonMessage]:
        """
        Получает сообщения с id > min_id (новые сообщения).
        """
        logger.debug(
            f"FETCH REQUEST: channel_id={channel_id}, min_id={min_id}, limit={limit}")
        attempt = 0
        while attempt <= max_retries:
            try:
                return await self.client.get_messages(
                    entity=channel_id,
                    limit=limit,
                    min_id=min_id,
                    reverse=False
                )
            except FloodWaitError as e:
                attempt += 1
                delay = e.seconds + 0.5  # фиксированная задержка
                if attempt <= max_retries:
                    logger.warning(
                        f"[{channel_id}] FloodWait {e.seconds}s (attempt {attempt}) → sleeping {delay:.1f}s")
                    await self._sleep(delay)
                else:
                    logger.error(
                        f"[{channel_id}] FloodWait failed after {max_retries} retries.")
                    raise
            except Exception as e:
                logger.error(
                    f"[{channel_id}] Fetch failed: {e}", exc_info=True)
                raise

    async def _fetch_batch_with_offset(
        self,
        channel_id: int,
        limit: int,
        offset_id: int,
        max_retries: int
    ) -> List[TelethonMessage]:
        """
        Получает сообщения, начиная с offset_id (для режима 'All').
        """
        logger.debug(
            f"FETCH OFFSET REQUEST: channel_id={channel_id}, offset_id={offset_id}, limit={limit}")
        attempt = 0
        while attempt <= max_retries:
            try:
                return await self.client.get_messages(
                    entity=channel_id,
                    limit=limit,
                    offset_id=offset_id,
                    reverse=False
                )
            except FloodWaitError as e:
                attempt += 1
                delay = e.seconds + 0.5
                if attempt <= max_retries:
                    logger.warning(
                        f"[{channel_id}] FloodWait {e.seconds}s (attempt {attempt}) → sleeping {delay:.1f}s")
                    await self._sleep(delay)
                else:
                    logger.error(
                        f"[{channel_id}] FloodWait failed after {max_retries} retries.")
                    raise
            except Exception as e:
                logger.error(
                    f"[{channel_id}] Fetch failed: {e}", exc_info=True)
                raise

    def _group_messages_safely(self, messages: List[TelethonMessage]) -> List[List[TelethonMessage]]:
        """
        Группирует сообщения по альбомам.

        Обрабатывает edge cases:
        - grouped_id = 0 → считаем одиночным сообщением,
        - grouped_id = None → одиночное,
        - grouped_id = "123" → альбом.

        Возвращает группы, отсортированные от новых к старым (по max id в группе).
        """
        groups = {}
        for msg in messages:
            # Ключевое исправление: проверяем grouped_id на "фолси" значения
            if msg.grouped_id and msg.grouped_id != 0:
                key = str(msg.grouped_id)
            else:
                key = str(msg.id)

            if key not in groups:
                groups[key] = []
            groups[key].append(msg)

        # Сортируем по максимальному id в группе (новые — первыми)
        return sorted(
            groups.values(),
            key=lambda g: max(m.id for m in g),
            reverse=True
        )

    def _get_main_id(self, group: List[TelethonMessage]) -> int:
        """
        Возвращает ID основного сообщения в группе (альбоме).
        Приоритет: сообщения с текстом.
        """
        text_msgs = [m for m in group if (m.text or m.raw_text)]
        if text_msgs:
            return max(text_msgs, key=lambda m: m.id).id
        return max(group, key=lambda m: m.id).id

    async def _parse_logical_message(self, group: List[TelethonMessage]) -> MessageData:
        """
        Преобразует группу TelethonMessage в MessageData.

        Если включена обработка изображений, она происходит "на лету" без сохранения файлов.
        """
        main_id = self._get_main_id(group)
        main_msg = next((m for m in group if m.id == main_id), group[0])

        full_text = main_msg.raw_text or main_msg.text or ""
        channel_name = getattr(main_msg.chat, 'username',
                               None) or str(main_msg.chat_id)

        # Обработка медиа
        has_media = False
        image_texts = []
        if self.process_images:
            for msg in group:
                if msg.media and isinstance(msg.media, MessageMediaPhoto):
                    has_media = True
                    # --- OCR "на лету" ---
                    try:
                        # Загружаем изображение в память как bytes
                        photo_bytes = await msg.download_media(file=bytes)
                        from PIL import Image
                        img = Image.open(photo_bytes)

                        # Улучшаем, если нужно
                        if self.enhance_images:
                            img = self.image_enhancer.enhance_image_from_pil(
                                img)

                        # Распознаём
                        recognized_text = self.image_recognizer.recognize_image_from_pil(
                            img)
                        image_texts.append(recognized_text)
                    except Exception as e:
                        logger.warning(
                            f"OCR failed for photo in msg {main_id}: {e}")

        return MessageData(
            id=main_id,
            full_text=full_text,
            channel_id=main_msg.chat_id,
            channel_name=channel_name,  # исправлено: добавлено
            photo_paths=None,  # deprecated
            reactions=self._extract_reactions(main_msg),
            time_object=main_msg.date,
            has_media=has_media,
            comments=self._extract_comments(main_msg),
            image_text=image_texts
        )

    # ——— Вспомогательные методы ———
    def _extract_reactions(self, msg: TelethonMessage) -> List[Tuple[str, int]]:
        """
        Извлекает реакции из сообщения.
        """
        if not (msg.reactions and msg.reactions.results):
            return []
        return [
            (r.reaction.emoticon, r.count)
            for r in msg.reactions.results
            if hasattr(r.reaction, 'emoticon')
        ]

    def _extract_comments(self, msg: TelethonMessage) -> int:
        """
        Извлекает количество комментариев.
        """
        return msg.replies.replies if msg.replies else 0

    async def _sleep(self, delay: float):
        """
        Асинхронный sleep (для тестов можно подменить).
        """
        import asyncio
        await asyncio.sleep(delay)


# tg_monitor/message_classes.py


logger = logging.getLogger(__name__)


class MessageCoordinator:
    """
    Оркестрирует загрузку сообщений для канала в зависимости от режима.

    Не хранит состояние между вызовами.
    Не управляет изображениями или OCR — делегирует MessageFetcher.
    """

    def __init__(self, client: TelegramClient):
        """
        Инициализирует координатор.

        Args:
            client: Экземпляр TelegramClient.
        """
        self.client = client

    async def fetch_for_channel(
        self,
        channel: ChannelData,
        mode: str = 'New',
        target_count: int = 20,
        fetch_latest_count: int = 500,
        process_images: bool = True,
        enhance_images: bool = True
    ) -> List[MessageData]:
        """
        Основной метод для получения сообщений из канала в заданном режиме.

        Args:
            channel: Объект канала (ChannelData).
            mode: 'New' — новые сообщения, 'All' — последние N.
            target_count: сколько сообщений загрузить в режиме 'New'.
            fetch_latest_count: сколько сообщений загрузить в режиме 'All'.
            process_images: если True, обрабатывает изображения.
            enhance_images: если True, улучшает изображения (требует process_images=True).

        Returns:
            Список MessageData.
        """
        logger.info(
            f"Fetching messages for channel {channel.channel_name} in mode '{mode}'")

        # Создаём fetcher с нужными флагами
        fetcher = MessageFetcher(
            client=self.client,
            process_images=process_images,
            enhance_images=enhance_images
        )

        if mode == 'New':
            return await self._fetch_new_messages(
                fetcher=fetcher,
                channel=channel,
                target_count=target_count
            )
        elif mode == 'All':
            return await self._fetch_latest_messages(
                fetcher=fetcher,
                channel=channel,
                count=fetch_latest_count
            )
        else:
            raise ValueError(f"Unknown mode: {mode}")

    async def _fetch_new_messages(
        self,
        fetcher: 'MessageFetcher',
        channel: ChannelData,
        target_count: int
    ) -> List[MessageData]:
        """
        Загружает новые сообщения для канала.

        Если last_message_id не задан — инициализирует его, взяв 1 сообщение.
        """
        if not channel.last_message_id:
            logger.info(
                f"No last_message_id for {channel.channel_name}, fetching latest to initialize.")
            latest = await fetcher.fetch_latest_n(channel.id, n=1)
            if latest:
                channel.last_message_id = latest[0].id
                logger.info(
                    f"Initialized last_message_id for {channel.channel_name} to {channel.last_message_id}")
            return latest

        logger.info(
            f"Fetching new messages for {channel.channel_name} after ID {channel.last_message_id}")
        return await fetcher.fetch_new_messages(
            channel_id=channel.id,
            target_count=target_count,
            last_seen_id=channel.last_message_id
        )

    async def _fetch_latest_messages(
        self,
        fetcher: 'MessageFetcher',
        channel: ChannelData,
        count: int
    ) -> List[MessageData]:
        """
        Загружает последние N сообщений для канала.
        """
        logger.info(
            f"Fetching latest {count} messages for {channel.channel_name}")
        return await fetcher.fetch_latest_n(
            channel_id=channel.id,
            n=count
        )

    def update_channel_last_id(self, channel: ChannelData, new_messages: List[MessageData]) -> None:
        """
        Обновляет last_message_id в ChannelData на основе полученных сообщений.
        """
        if new_messages:
            max_id = max(m.id for m in new_messages)
            channel.last_message_id = max_id
            logger.debug(
                f"Updated last_message_id for {channel.channel_name} to {max_id}")

    def collect_messages_for_llm(self, messages: List[MessageData]) -> List[dict]:
        """
        Подготавливает список сообщений в формате, подходящем для передачи в LLM.
        """
        pass  # реализуется позже

    def filter_interesting_messages(self, messages: List[MessageData]) -> List[MessageData]:
        """
        Возвращает только сообщения, помеченные как интересные.
        """
        pass  # реализуется позже
