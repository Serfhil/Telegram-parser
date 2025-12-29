import logging
import sqlite3
from pathlib import Path

logging.basicConfig(
    # level=logging.INFO,
    level=logging.WARNING,
    format='%(name)s - %(levelname)s - %(message)s',
)


def list_channel_ids_and_names() -> list[tuple[int, str | None]]:
    """Возвращает список пар (channel_id, channel_name) из БД."""
    try:
        db_path = Path("data/channels.db")
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT channel_id, channel_name FROM channels")
            rows = cur.fetchall()
            result = [(row["channel_id"], row["channel_name"]) for row in rows]
            logger.debug(f"Fetched {len(result)} channel id↔name pairs")
            return result
    except Exception as e:
        logger.error(f"Failed to fetch channel id/name list: {e}")
        raise


if __name__ == '__main__':
    logger = logging.getLogger(__name__)

    print(list_channel_ids_and_names())
