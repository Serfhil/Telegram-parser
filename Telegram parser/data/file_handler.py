import json
import csv
import re


def write_msg_in_file(msg_list):
    with open('data.txt', 'w', encoding='utf-8') as file:
        for line in msg_list:
            file.write(line + '\n')


def open_messages_from_json(file):
    try:
        with open(file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        with open(file, 'w', encoding='utf-8') as f:
            json.dump({}, f, ensure_ascii=False)
        return {}
    except json.JSONDecodeError:
        print(f"Invalid or empty JSON in {file}")
        return {}

        # return f


def save_messages_to_json(msg: dict, filepath: str = 'data.json'):
    with open(filepath, 'w', encoding='utf-8') as file:
        json.dump(msg, file, ensure_ascii=False)
        if len(msg) != 0:
            print('Json saved.')


def last_messages_json(data: dict = None, method: str = 'r'):
    filepath = 'last_messages.json'
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            pass
    except FileNotFoundError:
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump({}, f, ensure_ascii=False)
    except json.JSONDecodeError:
        print(f"Invalid or empty JSON in last_messages.json")
        return {}

    if method == 'r':
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    elif method == 'w':
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=True)


def save_messages_to_csv_single(
    msg: dict,
    filepath: str = 'data.csv'
) -> None:

    def _sanitize_filename(name: str, max_length: int = 64) -> str:
        if not name:
            return "untitled"
        sanitized = re.sub(r'[\\/:*?"<>|\t\n\r]', '_', name)
        sanitized = re.sub(r'[_\s]+', '_', sanitized).strip('_')
        if max_length and len(sanitized) > max_length:
            sanitized = sanitized[:max_length].rstrip('_')
        return sanitized or "untitled"

    title = msg.get('channel_title')
    sanitized_filepath = _sanitize_filename(title)
    if not title:
        print('[ERR] No title was given for csv file')
        return
    else:
        filepath = f'{sanitized_filepath}.csv'

    raw_messages = msg.get("messsages", {})
    if not raw_messages:
        print("No messages to save.")
        return

    # Подготавливаем строки сообщений (без channel_title/description)
    message_rows = []
    for msg_id_str, data in raw_messages.items():
        message_rows.append([
            msg_id_str,
            data.get("full_text", "").replace("\n", "\\n"),
            data.get("time", ""),
            data.get("has_media", False),
            # ← вот так: "[['❤', 3], ['🔥', 1]]"
            str(data.get("reactions", 'Нет реакций')),
            data.get("comments", 0)
        ])

    with open(filepath, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)

        # 1. Записываем метаданные вручную (не как CSV-заголовок!)
        writer.writerow([
            "#META",
            msg.get("channel_title", ""),
            msg.get("description", "")
        ])

        # 2. Записываем заголовок сообщений
        writer.writerow([
            "msg_id", "full_text", "time", "has_media", "reactions", "comments"
        ])

        # 3. Записываем сами сообщения
        writer.writerows(message_rows)

    print(f"Data saved to '{filepath}' (meta + messages in one file).")
