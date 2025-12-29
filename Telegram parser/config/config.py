import logging
from environs import Env
from pathlib import Path

env = Env()
env.read_env('config.env')


# Telethon init data
API_ID = env.int('API_ID')
API_HASH = env.str('API_HASH')  # ← str
# имя файла сессии (сохраняется автоматически)
SESSION_NAME = env.str('SESSION_NAME')

# Bot data
BOT_TOKEN = env.str('BOT_TOKEN')
BOSS_USER_ID = env.int('BOSS_USER_ID')

# DB data
DB_PATH = env.str('DB_PATH')

# Tesseract data
TESS_CONFIG = env.str('TESS_CONFIG')
TESSERACT_CMD = env.str('TESSERACT_CMD', default=None)
SUPPORTED_IMAGE_EXTENSIONS = env.list('SUPPORTED_IMAGE_EXTENSIONS')

MAX_PREVIEW_LEN = 5


CHANNEL_IDENTIFIERS = {
    'dasha':
        ['plohie_skidki',
         'wb_skidkamam',
         'skidkahap'
         ],
    'larisa':
        [
            # 'arsenevapsy',
            # 'psy_girlfriend',
            # 'vladpsycholog',
            # 'sonyaermopulo8',
            'czn68uspeh'
        ]
}

LOG_LEVELS = {
    "core": logging.DEBUG,
    'classes': logging.DEBUG,
    "telethon": logging.WARNING,
    "httpx": logging.ERROR,
    'asyncio': logging.WARNING,
    'db_handler': logging.WARNING,
    'message_classes': logging.DEBUG,
    'channel_classes': logging.DEBUG,
    'image_handler': logging.DEBUG,
}


def configure_log_levels(module_levels: dict = LOG_LEVELS):
    for name, level in module_levels.items():
        logging.getLogger(name).setLevel(level)


def set_logging(root_level=logging.INFO,
                module_levels=LOG_LEVELS,
                log_file=None):
    root = logging.getLogger()
    root.setLevel(root_level)

    for h in root.handlers[:]:
        root.removeHandler(h)

    handlers = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding='utf-8'))

    formatter = logging.Formatter(
        '%(name)-15s | %(levelname)-8s | %(message)s')

    for h in handlers:
        h.setFormatter(formatter)
        root.addHandler(h)

    if module_levels:
        configure_log_levels(module_levels)
