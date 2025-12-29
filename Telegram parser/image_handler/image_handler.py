import logging
import os
from PIL import Image, ImageOps, ImageEnhance
from pytesseract import pytesseract, image_to_string
from pathlib import Path
import json
from typing import Dict, List, Optional

from config.config import set_logging
logger = logging.getLogger(__name__)

pytesseract.tesseract_cmd = r'C:\Users\Tari\AppData\Local\Programs\Tesseract-OCR\tesseract.exe'

base_dir = Path(__file__).parent
images_root = base_dir / "tg_monitor" / "message_images"


def testing_enhancement(image_path: Path) -> Path:
    output_dir = image_path.parent.parent.parent / "enhancement_testing"
    output_dir.mkdir(exist_ok=True)
    with Image.open(image_path) as img:
        # 1. Grayscale
        img_gray = img.convert("L")
        save_path = output_dir / f"grayscale_{image_path.stem}.jpg"
        img_gray.save(save_path)

        # 2. Grayscale + contrast
        enhancer = ImageEnhance.Contrast(img_gray)
        img_contrasted = enhancer.enhance(1.5)
        save_path = output_dir / f"grayscale_contrasted_{image_path.stem}.jpg"
        img_contrasted.save(save_path)

        # 3. Resize (если нужно)
        if img_contrasted.width < 800:
            scale = max(2, 800 // img_contrasted.width)
            resized_img = img_contrasted.resize(
                (img_contrasted.width * scale, img_contrasted.height * scale),
                Image.NEAREST
            )
        else:
            resized_img = img_contrasted  # ← важно: если не ресайзили — берём оригинал

        save_path = output_dir / \
            f"grayscale_contrasted_resized_{image_path.stem}.jpg"
        resized_img.save(save_path)

        # ➕ 4. Бинаризация (Otsu-like threshold через PIL)
        # Простой и эффективный способ без OpenCV:
        threshold = 180
        img_bin = resized_img.point(
            lambda x: 0 if x < threshold else 255, mode='1')
        # mode='1' — ч/б (1 бит), но Tesseract лучше работает с 'L', так что конвертим обратно:
        img_bin = img_bin.convert("L")

        save_path = output_dir / \
            f"grayscale_contrasted_resized_binarized_{image_path.stem}.jpg"
        img_bin.save(save_path)

        return save_path


class ImageRecognizer:
    """Распознаёт текст на изображениях, сгруппированных по папкам (сообщениям).
    Структура: .../{message_id}/{message_id}_{n}.ext
    Группировка — по имени родительской папки (== message_id).
    Сортировка — по индексу n.
    """

    IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff"}

    def __init__(self, image_root_path: Path) -> None:
        """Инициализирует распознаватель.

        Args:
            image_root_path (Path): Корневая папка с изображениями.
        """
        self.image_root_path = image_root_path
        logger.info(
            f"ImageRecognizer initialized with root: {image_root_path}")

    def recognize_image(self, path: Path) -> str:
        """Распознаёт текст на одном изображении через Tesseract OCR.

        Args:
            path (Path): Путь к файлу изображения.

        Returns:
            str: Распознанный текст (может быть пустым).
        """
        try:
            with Image.open(path) as img:
                text = pytesseract.image_to_string(
                    image=img,
                    lang="rus+eng",
                    config="--oem 1 --psm 11"
                )
                return text.strip()
        except Exception as e:
            logger.error(f"OCR failed for {path}: {e}")
            return ""

    def _extract_index(self, path: Path) -> int:
        """Извлекает индекс n из имени файла вида '{id}_{n}.ext'."""
        stem = path.stem
        if "_" in stem:
            suffix_part = stem.split("_")[-1]
            if suffix_part.isdigit():
                return int(suffix_part)
        return 0

    def _get_sorted_files(self) -> List[Path]:
        """Собирает и сортирует файлы по (message_id, n)."""
        files = [
            p for p in self.image_root_path.rglob("*")
            if p.is_file() and p.suffix.lower() in self.IMAGE_EXTENSIONS
        ]
        files.sort(key=lambda p: (p.parent.name, self._extract_index(p)))
        logger.debug(f"Found and sorted {len(files)} image(s)")
        return files

    def form_path_dict(self) -> Dict[str, List[str]]:
        """Формирует словарь {message_id: [filename1, filename2, ...]}."""
        result: Dict[str, List[str]] = {}
        for image_path in self._get_sorted_files():
            msg_id = image_path.parent.name
            result.setdefault(msg_id, []).append(image_path.name)
        logger.info(f"Built path dict with {len(result)} message(s)")
        return result

    def recognize_images_from_folder(self, folder: Path = None) -> Dict[str, List[str]]:
        """Распознаёт все изображения, группирует по message_id."""
        result: Dict[str, List[str]] = {}
        if not folder:
            # Возвращает список путей к файлам
            files = self._get_sorted_files()
        else:
            files = [
                file
                for file in folder.iterdir()
                if file.is_file() and file.suffix.lower() in {'.png', '.jpg', '.jpeg'}
            ]
        logger.info(f"Starting OCR for {len(files)} file(s)")

        for i, image_path in enumerate(files, 1):
            msg_id = image_path.parent.name
            text = self.recognize_image(image_path)
            result.setdefault(msg_id, []).append(text)
            if i % 50 == 0:
                logger.debug(f"Processed {i}/{len(files)} files")

        logger.info(f"OCR completed: {len(result)} message(s) processed")
        return result

    def save_to_json(self, output_path: Path, data: Optional[Dict] = None) -> None:
        """Сохраняет словарь в JSON (для дебага).

        Args:
            output_path (Path): Путь к выходному .json-файлу.
            data (Optional[Dict]): Данные для сохранения. Если None — вызывает recognize_images_from_folder().
        """
        if data is None:
            logger.info("No data provided.")

        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"Debug data saved to: {output_path}")
        except Exception as e:
            logger.error(f"Failed to save JSON to {output_path}: {e}")
            raise


if __name__ == '__main__':
    set_logging()
    recognizer = ImageRecognizer(images_root)
    # data = recognizer.recognize_images_from_folder()
    # recognizer.save_to_json(data=data,
    #                         output_path=images_root / 'tesseract output.json')

    for p in images_root.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".tiff"}:
            testing_enhancement(p)
            testing_path = Path(images_root / 'enhancement_testing')
            data = recognizer.recognize_images_from_folder(
                folder=Path(images_root / 'enhancement_testing'))
            recognizer.save_to_json(data=data, output_path=Path(
                testing_path / 'tesseract_output.json'))

            break
