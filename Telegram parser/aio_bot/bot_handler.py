import asyncio
import logging

import os
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile
from aiogram.enums import ParseMode

bot = Bot(token='6293159770:AAHHVRxBxdfl9-iEOq5GSPI1fq-0O16hmJY')

BOT_TOKEN = '6293159770:AAHHVRxBxdfl9-iEOq5GSPI1fq-0O16hmJY'

BOSS_USER_ID = 1719550770

logger = logging.getLogger(__name__)


class MessageTooLongError(Exception):
    pass


class MessageEmptyError(Exception):
    pass


class BotHandler():
    def __init__(self) -> None:
        self.bot = Bot(token=BOT_TOKEN)
    pass

    async def close(self) -> None:
        """❗ Обязательно вызывать при завершении — закрывает сессию"""
        logger.debug('Closing bot session')
        await self.bot.session.close()

    async def send_message(
        self,
        text: str = None,
        chat_id: int = BOSS_USER_ID,
        file_path: str | None = None,
        file_type: str = 'document',
    ) -> None:

        file = None
        """Отправить сообщение — можно вызывать из main()"""
        if not file_path and not text:
            logger.warning('Trying to send empty message from bot')
            return
        if not file_path:
            logger.info('Sending message with no file')
            try:
                await self.bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode=ParseMode.HTML
                )
            except Exception as e:
                logger.warning(f"[Bot] Ошибка отправки: {e}")
                return
        elif not os.path.isfile(file_path):
            logger.warning(f"Файл не найден на пути {file_path}")
            return
        else:
            file = FSInputFile(file_path)

        # Отправляем в зависимости от типа
        if file and file_type == 'photo':
            logger.info(f'Sending {file_type}')
            await self.bot.send_photo(chat_id, file, caption=text if text else None)
        elif file and file_type == 'video':
            logger.info(f'Sending {file_type}')
            await self.bot.send_video(chat_id, file, caption=text if text else None)
        elif file and file_type == 'audio':
            logger.info(f'Sending {file_type}')
            await self.bot.send_audio(chat_id, file, caption=text if text else None)
        elif file and file_type == 'document':
            logger.info(f'Sending {file_type}')
            await self.bot.send_document(chat_id, file, caption=text if text else None)
        elif file:
            raise ValueError(
                f"Неизвестный тип файла: {file_type}. Допустимые: 'document', 'photo', 'video', 'audio'")


# |*** Устаревшее ***|


def bot_message_from_channels(channel_list: list):
    result_string = ''

    for channel in channel_list:
        if channel.messages:
            result_string += f'<b>{channel.title}</b> \n'

        for message in channel.messages:
            # logger.debug(
            #     f'Message short test is {len(message.short_text)} symbols in channel {channel.channel_name}')
            # if len(message.short_text) == 0:
            # logger.debug(
            #     f'Short text is 0. Full text length is {message.full_text}')
            result_string += message.short_text + \
                f'<a href="{message.message_link}">Ссылка</a>'+'\n'

    return result_string


def bot_message_from_dict(data: dict, max_message_length: int = 3000) -> str:
    if not data:
        logger.warning('Trying to send empty message from dict')
        return None

    result = ''

    for key, value in data.items():
        # Подготавливаем строку для этой пары
        line = f"{str(key).capitalize()}: {str(value).lower()}\n"

        if len(result) + len(line) > max_message_length:
            result += 'Не всё сообщение влезло'
            break

        result += line

    return result


def bot_message_from_string(data: str, max_message_length: int = 3000) -> str | None:
    if not data:
        logger.warning('Trying to send empty message from string')
        return None

    if len(data) > max_message_length:
        logger.warning('Trying to send message that is too large')
        return data[:max_message_length] + '...'
    else:
        return data


async def main():
    bot = BotHandler()
    await bot.send_message(text='Hello, boyz')
    await bot.close()


if __name__ == '__main__':

    logger.basicConfig(
        level=logger.DEBUG,
        format='%(name)s - %(levelname)s - %(message)s'
    )

    asyncio.run(main())
