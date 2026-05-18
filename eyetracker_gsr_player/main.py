"""
Главный файл приложения - плеер визуализации айтрекинга и GSR.

Использование:
    python main.py [OPTIONS]

Опции:
    --eyetracking PATH    Путь к CSV файлу айтрекинга
    --gsr PATH           Путь к .vhdr файлу GSR
    --photos PATH        Путь к папке с изображениями
    --baseline SECONDS   Длительность baseline в секундах (по умолчанию: 60)
    --mode MODE          Режим визуализации: heatmap/scanpath (по умолчанию: heatmap)
"""

import sys
import argparse
from pathlib import Path
from PyQt5.QtWidgets import QApplication, QMessageBox, QSplashScreen
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap

# Добавление пути к модулям
sys.path.insert(0, str(Path(__file__).parent))

from data_loader import load_eyetracking_data, load_gsr_data, load_stimulus_images, get_data_summary
from eyetracking_processor import EyetrackingProcessor
from gsr_processor import GSRProcessor
from synchronizer import DataSynchronizer
from player_gui import PlayerWindow


def parse_arguments(config_paths=None):
    """
    Парсинг аргументов командной строки.

    Args:
        config_paths: Словарь с путями из config.txt (если существует)
    """
    parser = argparse.ArgumentParser(
        description='Eye Tracking & GSR Visualization Player',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры использования:
    # Запуск с параметрами из config.txt (если существует)
    python main.py

    # Запуск с пользовательскими путями
    python main.py --eyetracking "data/gaze.csv" --gsr "data/gsr.vhdr" --photos "stimuli/"

    # Изменение baseline
    python main.py --baseline 90

    # Запуск в режиме саккад
    python main.py --mode scanpath
        """
    )

    # Если есть config, используем пути оттуда, иначе None (будет показан диалог)
    default_eyetracking = config_paths.get('eyetracking') if config_paths else None
    default_fixations = config_paths.get('fixations') if config_paths else None
    default_gsr = config_paths.get('gsr') if config_paths else None
    default_photos = config_paths.get('photos') if config_paths else None

    parser.add_argument(
        '--eyetracking',
        type=str,
        default=default_eyetracking,
        help='Путь к CSV файлу айтрекинга (по умолчанию: из config.txt)'
    )

    parser.add_argument(
        '--gsr',
        type=str,
        default=default_gsr,
        help='Путь к .vhdr файлу GSR (по умолчанию: из config.txt)'
    )

    parser.add_argument(
        '--photos',
        type=str,
        default=default_photos,
        help='Путь к папке с изображениями (по умолчанию: из config.txt)'
    )

    parser.add_argument(
        '--baseline',
        type=int,
        default=60,
        help='Длительность baseline в секундах (по умолчанию: 60)'
    )

    parser.add_argument(
        '--mode',
        type=str,
        choices=['heatmap', 'scanpath'],
        default='heatmap',
        help='Режим визуализации: heatmap или scanpath (по умолчанию: heatmap)'
    )

    parser.add_argument(
        '--fixations',
        type=str,
        default=default_fixations,
        help='Путь к CSV файлу с фиксациями (по умолчанию: из config.txt)'
    )

    return parser.parse_args()


def validate_paths(args):
    """
    Валидация путей к файлам.

    Returns:
        tuple (success: bool, error_message: str)
    """
    eyetracking_path = Path(args.eyetracking)
    gsr_path = Path(args.gsr)
    photos_path = Path(args.photos)

    if not eyetracking_path.exists():
        return False, f"Файл айтрекинга не найден: {eyetracking_path}"

    if not gsr_path.exists():
        return False, f"Файл GSR не найден: {gsr_path}"

    if not photos_path.exists():
        return False, f"Папка с изображениями не найдена: {photos_path}"

    if not photos_path.is_dir():
        return False, f"Путь к изображениям не является папкой: {photos_path}"

    return True, ""


def load_data(args):
    """
    Загрузка всех данных.

    Returns:
        tuple (eyetracking_df, gsr_data, images) или None при ошибке
    """
    try:
        print("\n" + "="*60)
        print("ЗАГРУЗКА ДАННЫХ")
        print("="*60)

        # Загрузка данных айтрекинга
        print("\n1. Загрузка данных айтрекинга...")
        eyetracking_df = load_eyetracking_data(args.eyetracking)

        # Загрузка данных фиксаций
        print("\n2. Загрузка данных фиксаций...")
        fixations_path = Path(args.fixations)
        fixations_df = None
        if fixations_path.exists():
            from data_loader import load_fixations_data
            fixations_df = load_fixations_data(fixations_path)
        else:
            print(f"  ПРЕДУПРЕЖДЕНИЕ: Файл фиксаций не найден: {fixations_path}")
            print("  Режим Fixations & Saccades будет работать в fallback-режиме.")

        # Загрузка данных GSR
        print("\n3. Загрузка данных GSR...")
        gsr_data = load_gsr_data(args.gsr)

        # Загрузка изображений
        print("\n4. Загрузка изображений стимулов...")
        images = load_stimulus_images(args.photos)

        if len(images) == 0:
            print("ОШИБКА: Не найдено ни одного изображения!")
            return None

        # Анализ размеров изображений и вычисление индивидуального scale для каждого
        print("\n   Анализ размеров изображений:")
        target_size = 500  # Целевой размер по большей стороне
        image_scales = {}

        for name, img in images.items():
            w, h = img.size
            max_dim = max(w, h)
            scale = target_size / max_dim if max_dim > target_size else 1.0
            image_scales[name] = scale
            scaled_w = int(w * scale)
            scaled_h = int(h * scale)
            print(f"     {name}: {w}x{h} → {scaled_w}x{scaled_h} (scale: {scale:.3f})")

        print(f"\n   Целевой размер: {target_size}px по большей стороне")
        print(f"   → Каждое изображение масштабируется индивидуально для стабильного FPS")

        # Проверка соответствия изображений
        print("\n5. Проверка соответствия данных...")
        summary = get_data_summary(eyetracking_df, gsr_data, images)

        # Если есть критические ошибки (изображения в CSV, но нет в папке)
        if summary['images']['in_csv_only']:
            print("\n❌ КРИТИЧЕСКАЯ ОШИБКА: Некоторые изображения из CSV отсутствуют в папке!")
            print("Приложение может работать некорректно.")
            response = input("\nПродолжить запуск? (y/n): ")
            if response.lower() != 'y':
                return None

        print("\n" + "="*60)
        print("ЗАГРУЗКА ЗАВЕРШЕНА")
        print("="*60)

        return eyetracking_df, gsr_data, images, image_scales, fixations_df

    except Exception as e:
        print(f"\nОШИБКА при загрузке данных: {e}")
        import traceback
        traceback.print_exc()
        return None


def initialize_processors(eyetracking_df, gsr_data, before_exp_duration):
    """
    Инициализация процессоров данных.

    Returns:
        tuple (et_processor, gsr_processor, synchronizer) или None при ошибке
    """
    try:
        print("\n" + "="*60)
        print("ИНИЦИАЛИЗАЦИЯ ПРОЦЕССОРОВ")
        print("="*60)

        # Создание процессора айтрекинга
        print("\n1. Инициализация процессора айтрекинга...")
        et_processor = EyetrackingProcessor(eyetracking_df)
        et_stats = et_processor.get_statistics()
        print(f"   Валидность данных: {et_stats['validity_rate']:.1f}%")
        print(f"   Изображений: {et_stats['media_count']}")

        # Создание процессора GSR
        print("\n2. Инициализация процессора GSR...")
        gsr_processor = GSRProcessor(gsr_data, before_exp_duration=before_exp_duration)
        gsr_stats = gsr_processor.get_statistics()
        print(f"   Before Exp: {gsr_stats['before_exp']['duration']}s")
        print(f"   Эксперимент: {gsr_stats['experiment']['duration']:.1f}s")

        # Создание синхронизатора
        print("\n3. Создание синхронизатора...")
        synchronizer = DataSynchronizer(et_processor, gsr_processor)

        # Валидация синхронизации
        print("\n4. Валидация синхронизации...")
        validation = synchronizer.validate_synchronization()
        print(f"   Длительность айтрекинга: {validation['et_duration']:.1f}s")
        print(f"   Длительность GSR: {validation['gsr_duration']:.1f}s")
        print(f"   Разница: {validation['duration_diff']:.1f}s")

        if not validation['duration_match']:
            print("   ПРЕДУПРЕЖДЕНИЕ: Большая разница в длительностях!")

        if not validation['coverage_ok']:
            print("   ПРЕДУПРЕЖДЕНИЕ: GSR не покрывает весь период айтрекинга!")

        print("\n" + "="*60)
        print("ИНИЦИАЛИЗАЦИЯ ЗАВЕРШЕНА")
        print("="*60)

        return et_processor, gsr_processor, synchronizer

    except Exception as e:
        print(f"\nОШИБКА при инициализации: {e}")
        import traceback
        traceback.print_exc()
        return None


def main():
    """Главная функция приложения."""
    # Создание приложения Qt (нужно для диалогов)
    app = QApplication(sys.argv)

    # Проверяем конфиг файл
    from player_gui import PlayerWindow, FileChooserDialog
    config_paths = PlayerWindow.load_config()

    # Если конфиг пустой или не существует - показываем диалог выбора файлов
    if config_paths is None:
        print("\n" + "="*60)
        print("CONFIG NOT FOUND")
        print("="*60)
        print("Config file not found. Opening file chooser dialog...")
        dialog = FileChooserDialog()
        if dialog.exec_() != FileChooserDialog.Accepted:
            print("File selection cancelled. Exiting.")
            sys.exit(0)

        # Сохраняем выбранные пути
        config_paths = dialog.get_paths()
        config_file = Path(__file__).parent / 'config.txt'
        with open(config_file, 'w', encoding='utf-8') as f:
            f.write(f"eyetracking={config_paths['eyetracking']}\n")
            f.write(f"fixations={config_paths['fixations']}\n")
            f.write(f"gsr={config_paths['gsr']}\n")
            f.write(f"photos={config_paths['photos']}\n")
        print("Config saved successfully!")

    # Парсинг аргументов с путями из конфига
    args = parse_arguments(config_paths)

    # Если пути всё ещё None (не было ни конфига, ни аргументов командной строки)
    if args.eyetracking is None or args.gsr is None or args.photos is None:
        print("\nERROR: No file paths provided. Please use --eyetracking, --gsr, and --photos arguments.")
        sys.exit(1)

    print("\n" + "="*60)
    print("EYE TRACKING & GSR VISUALIZATION PLAYER")
    print("="*60)
    print(f"\nПараметры запуска:")
    print(f"  Айтрекинг: {args.eyetracking}")
    print(f"  Фиксации: {args.fixations}")
    print(f"  GSR: {args.gsr}")
    print(f"  Изображения: {args.photos}")
    print(f"  Baseline: {args.baseline}s")
    print(f"  Режим: {args.mode}")

    # Валидация путей
    valid, error_msg = validate_paths(args)
    if not valid:
        print(f"\nОШИБКА: {error_msg}")
        print("\nПути из config.txt некорректны. Удалите config.txt и запустите заново.")
        sys.exit(1)

    # Загрузка данных
    data = load_data(args)
    if data is None:
        QMessageBox.critical(None, "Error", "Не удалось загрузить данные. Проверьте консоль для деталей.")
        sys.exit(1)

    eyetracking_df, gsr_data, images, image_scales, fixations_df = data

    # Инициализация процессоров
    processors = initialize_processors(eyetracking_df, gsr_data, args.baseline)
    if processors is None:
        QMessageBox.critical(None, "Error", "Не удалось инициализировать процессоры. Проверьте консоль для деталей.")
        sys.exit(1)

    et_processor, gsr_processor, synchronizer = processors

    # Создание главного окна
    print("\n" + "="*60)
    print("ЗАПУСК GUI")
    print("="*60)

    window = PlayerWindow(synchronizer, images, image_scales=image_scales, fixations_df=fixations_df)

    # Установка начального режима визуализации
    if args.mode == 'scanpath':
        window.scanpath_radio.setChecked(True)

    window.show()

    print("\nПриложение запущено!")
    print("Используйте GUI для управления воспроизведением.")
    print("\nДля выхода закройте окно приложения.")

    # Запуск приложения
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
