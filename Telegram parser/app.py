import logging

from telethon import TelegramClient
from telethon.tl.types import Message
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.errors import ChannelPrivateError, ChannelInvalidError

import asyncio
import shutil

import data.file_handler as file_handler
import aio_bot.bot_handler as bot_handler
from OCR.image_handler import *

from config.config import *
from tg_monitor.data_models import *
from tg_monitor.channel_classes import *
from tg_monitor.message_classes import *


MAX_PREVIEW_LEN = 5
BOT_ID = 1

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format='%(name)s - %(message)s'
)


async def main(mode: str = 'New', process_images: bool = True):
    async with TelegramClient(SESSION_NAME, API_ID, API_HASH) as client:
        # Инициализация
        channel_fetcher = ChannelFetcher(client)
        channel_repo = ChannelRepository(fetcher=channel_fetcher)
        coordinator = MessageCoordinator(client)  # ← один на всё приложение

        # Загрузка каналов
        channels = [
            await channel_repo.get_or_create(name)
            for name in CHANNEL_IDENTIFIERS['dasha']
        ]

        # Обработка
        for channel in channels:
            # Уникальная временная папка на канал+итерацию
            temp_dir = Path(
                f"tg_monitor/message_images/")
            temp_dir.mkdir(parents=True, exist_ok=True)

            try:
                if mode == 'New':
                    messages = await coordinator.fetch_for_channel(
                        channel=channel,
                        mode='New',
                        temp_dir=temp_dir  # ← изоляция обеспечена
                    )
                    if messages:
                        image_coordinator = ImageCoordinator(
                            enhancer=ImageEnhancer())
                        image_coordinator.enhance_recognize_save(temp_dir)
                        channel_repo.update_last_message_id(
                            channel=channel, new_id=messages[0].id)
                        logger.debug(f'[Main] Updated last message id')
                logger.debug("[Main] Channel %s: got %d messages",
                             channel.channel_name, len(messages))
                # ... обработка ...

            finally:
                pass
                # shutil.rmtree(temp_dir, ignore_errors=True)

if __name__ == '__main__':
    set_logging(
        root_level=logging.DEBUG,
        log_file="app.log"
    )

    asyncio.run(main('New'))
