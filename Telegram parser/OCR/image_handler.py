import logging
from PIL import Image, ImageEnhance
from pytesseract import pytesseract
from pathlib import Path
import json
from typing import Dict

from config.config import set_logging, TESS_CONFIG, TESSERACT_CMD, SUPPORTED_IMAGE_EXTENSIONS
logger = logging.getLogger(__name__)

if TESSERACT_CMD:
    pytesseract.tesseract_cmd = TESSERACT_CMD
    logger.debug(f"Tesseract configured from config.env: {TESSERACT_CMD}")
else:
    logger.debug("TESSERACT_CMD not set — using system PATH")

base_dir = Path(__file__).parent
images_root = base_dir / "tg_monitor" / "message_images"


def recognize_image(path: Path, config: str = TESS_CONFIG, lang: str = "rus+eng") -> str:
    try:
        with Image.open(path) as img:
            return pytesseract.image_to_string(img, lang=lang, config=config).strip()
    except Exception as e:
        logger.error(f"OCR failed for {path}: {e}")
        return ""


class ImageEnhancer:
    """
    Занимается улучшением изобращений.
    """

    def __init__(self) -> None:

        self.image_extensions = SUPPORTED_IMAGE_EXTENSIONS

    def enhance_image(
            self,
            path: Path,
            grayscale: bool = True,
            contrast: bool = True,
            contrast_value: int = 1.5,
            resize: bool = True,
            resize_value: int = 800,
            binarization: bool = False,
            binarization_threshhold: int = 180) -> Image:
        """Улучшает изображение по шагам, возвращает объект Image"""

        if not path.is_file() or path.suffix.lower() not in self.image_extensions:
            logger.warning(
                f'[Image enhancer] Given path doesn\'t lead to image.')
            raise ValueError
        try:
            with Image.open(path) as image:
                if grayscale:
                    image = image.convert("L")
                if contrast:
                    enhancer = ImageEnhance.Contrast(image)
                    image = enhancer.enhance(contrast_value)
                if resize and image.width < resize_value:
                    scale = max(2, resize_value // image.width)
                    image = image.resize(
                        (image.width * scale, image.height * scale),
                        Image.NEAREST
                    )
                if binarization:
                    image = image.point(
                        lambda x: 0 if x < binarization_threshhold else 255, mode='1')
                    # mode='1' — ч/б (1 бит), но Tesseract лучше работает с 'L', так что конвертим обратно:
                    image = image.convert("L")

                return image

        except Exception as e:
            logger.warning(
                f'[Imgae enhancer] Something went wrong with enhancing: {e}')


class ImageCoordinator:
    """Координирует изображения. Отвечает за:
    - пути к изображениям
    - вызов енхансера
    - вызов распознавателя
    - сохранение итогового json"""

    def __init__(self, enhancer: ImageEnhancer) -> None:
        self.enhancer = enhancer
        self.image_extensions = SUPPORTED_IMAGE_EXTENSIONS
        logger.debug('Initializing image coordinator.')

    def _is_image(self, path: Path) -> bool:
        if path.is_file() and path.suffix.lower() in self.image_extensions:
            return True
        else:
            return False

    def enhance_in_folder(self, path: Path) -> Path:
        """
        Улучшает изображения в папке, создает папку enhanced и возвращает путь к ней
        """
        if not path.is_dir():
            logger.warning(f'enhance_in_folder got wrong path.')

        enhanced_folder = path / 'enhanced'
        enhanced_folder.mkdir(exist_ok=True)

        # Здесь двойная проверка. enhance_image() тоже проверяет, является ли файл изображением
        for img in path.iterdir():
            if self._is_image(img):
                enhanced_image = self.enhancer.enhance_image(img)
                enhanced_image.save(enhanced_folder / img.name)

        return enhanced_folder

    def enhance_in_all_folders(self, root_path: Path) -> list[Path]:
        """
        Рекурсивно смотрит на все файлы, если видит изображение - вызывает улучшатель по всей папке
        Игнорирует пути, в которых уже есть папка  enhanced
        Возвращает список путей к папкам enhanced
        """
        result = []
        if not root_path.is_dir():
            logger.warning(f'enhance_in_all_folders got wrong path.')
        for p in root_path.rglob('*'):
            # logger.debug(f'Searching in path {p}')
            if self._is_image(p) and 'enhanced' not in p.parent.parts:
                # На будущее - не слишком ли низкопроизводительное решение, каждый раз сравнивать со всем списком?
                enhanced_folder = self.enhance_in_folder(p.parent)
                if enhanced_folder not in result:
                    result.append(enhanced_folder)

        return result

    def recognize_images_in_folder(self, folder: Path = None) -> Dict[str, str]:
        """
        Распознаёт все изображения в папке
        Возвращает словарь вида {filename: text}
        """
        result: Dict[str, str] = {}
        files = [
            file
            for file in folder.iterdir()
            if file.is_file() and file.suffix.lower() in self.image_extensions
        ]
        logger.info(f"Starting OCR for {len(files)} file(s)")

        for i, image_path in enumerate(files, 1):
            msg_id = image_path.name
            text = recognize_image(image_path)
            result[msg_id] = text
            if i % 50 == 0:
                logger.debug(f"Processed {i}/{len(files)} files")

        logger.info(f"OCR completed: {len(result)} message(s) processed")
        return result

    def save_to_json(self, output_path: Path, data: dict) -> None:

        try:
            result_path = output_path / f'image_recognition_result.json'
            result_path.touch(exist_ok=True)
            with open(result_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"Debug data saved to: {output_path}")
        except Exception as e:
            logger.error(f"Failed to save JSON to {output_path}: {e}")
            raise ValueError("No images enhanced")

    def enhance_recognize_save(self, root_path: Path):
        """
        Ищет изображения, автоматически применяет к ним улучшения, распознает и создает результирующий json
        """

        enhanced_path_list = self.enhance_in_all_folders(root_path=root_path)
        logger.debug(f'Enhanced_path_list len is {len(enhanced_path_list)}')
        if not enhanced_path_list:
            logger.warning(
                f'[enhance_recognize_save] no enhanced images found')
            raise

        for path in enhanced_path_list:
            recognized_dict = self.recognize_images_in_folder(path)
            output_path = path.parent
            self.save_to_json(data=recognized_dict, output_path=output_path)

    def enhance_and_recognize_in_folder(self, path: Path) -> dict:
        """
        Ищет изображения, автоматически применяет к ним улучшения, распознает и возвращает словарь
        """

        enhanced_path = self.enhance_in_folder(path=path)
        if not enhanced_path:
            logger.warning(
                f'[enhance_recognize_save] no enhanced images found')
            raise

        recognized_dict = self.recognize_images_in_folder(path)

        return recognized_dict


if __name__ == '__main__':
    set_logging()
    logger.setLevel('DEBUG')

    coordinator = ImageCoordinator(
        enhancer=ImageEnhancer()
    )

    coordinator.enhance_recognize_save(images_root)
