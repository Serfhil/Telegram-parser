import sqlite3
import json
import logging
from pathlib import Path
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)
logger.setLevel('DEBUG')


def export_channels_to_json(db_path: str = "data.db") -> None:
    """Экспортирует таблицу `channels` в JSON-файл рядом с БД."""
    db_path = Path(db_path).resolve()
    if not db_path.exists():
        logging.error(f"Database not found: {db_path}")
        return

    try:
        # Подключаемся к БД
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row  # чтобы можно было обращаться по имени столбца
        cursor = conn.cursor()

        # Читаем данные
        cursor.execute("SELECT * FROM channels ORDER BY channel_id")
        rows = cursor.fetchall()
        conn.close()

        # Преобразуем в список словарей
        channels = [
            {
                "channel_id": row["channel_id"],
                "channel_name": row["channel_name"],
                "channel_title": row["channel_title"],
                "channel_about": row["channel_about"],
                "last_message_id": row["last_message_id"]
            }
            for row in rows
        ]

        # Формируем имя файла: channels_export_20251223_153045.json
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_path = db_path.parent / f"channels_export_{timestamp}.json"

        # Сохраняем JSON (UTF-8, без ensure_ascii для читаемости)
        with open(json_path, "w", encoding="utf-8", errors="replace") as f:
            json.dump(channels, f, ensure_ascii=False, indent=2)

        logging.info(f"Exported {len(channels)} channels to {json_path}")

    except Exception as e:
        logging.error(f"Export failed: {e}", exc_info=True)


# --- Запуск ---
if __name__ == "__main__":
    export_channels_to_json("data/channels.db")
