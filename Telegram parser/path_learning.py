from pathlib import Path

root = Path.cwd()
learning_path = root / 'learning_dir'
learning_path.mkdir(parents=False, exist_ok=True)

# 1
example_1_path = learning_path / 'projects' / 'logs' / '2025' / 'dec'
example_1_path.mkdir(parents=True, exist_ok=True)
example_1_str = 'Запуск в 10:00'
example_1_file = example_1_path / 'log.txt'
example_1_file.touch(exist_ok=True)

example_1_file.write_text(example_1_str, encoding='utf-8')

# 2
user = 'bob'
report_date = '2025-12-23'

example_2_path = learning_path / 'exports' / str(user)
example_2_path.mkdir(parents=True, exist_ok=True)
example_2_filename = f'report_{report_date}.json'
example_2_file = example_2_path / example_2_filename
example_2_file.touch(exist_ok=True)

# 3


def fetch_img_names(path: Path) -> list:
    result = []
    for img in path.rglob('*'):
        if img.is_dir():
            continue
        elif img.is_file() and img.suffix.lower() in ('.png', '.jpg'):
            result.append(img.name)
