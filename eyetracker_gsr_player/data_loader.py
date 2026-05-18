"""
Модуль загрузки данных айтрекинга, GSR и изображений стимулов.
"""

import pandas as pd
import numpy as np
from pathlib import Path
import mne
from PIL import Image
import os


def load_eyetracking_data(csv_path):
    """
    Загрузка данных айтрекинга из CSV файла.

    Args:
        csv_path: путь к CSV файлу с данными айтрекинга

    Returns:
        DataFrame с колонками: time, media_name, x, y, valid
    """
    print(f"Загрузка данных айтрекинга из {csv_path}...")

    # Загрузка CSV
    df = pd.read_csv(csv_path)

    # Конвертация CNT в секунды (частота 60 Hz)
    df['time'] = df['CNT'] / 60.0

    # ВАЖНО: Создание единой временной шкалы
    # Каждое изображение имеет время от 0, нужно сделать непрерывную шкалу
    print("\nСоздание единой временной шкалы...")

    cumulative_time = 0.0
    adjusted_times = []
    prev_media = None

    for idx, row in df.iterrows():
        current_media = row['MEDIA_NAME']
        current_time = row['time']

        # Если сменилось изображение, добавляем смещение
        if prev_media is not None and current_media != prev_media:
            # Находим максимальное время предыдущего изображения
            prev_max_time = df[df['MEDIA_NAME'] == prev_media]['time'].max()
            cumulative_time += prev_max_time
            print(f"  {prev_media} -> {current_media}: смещение +{prev_max_time:.1f}s, итого {cumulative_time:.1f}s")

        adjusted_times.append(cumulative_time + current_time)
        prev_media = current_media

    df['time'] = adjusted_times

    # Переименование и выбор нужных колонок
    processed_df = pd.DataFrame({
        'time': df['time'],
        'media_id': df['MEDIA_ID'],
        'media_name': df['MEDIA_NAME'],
        'x': df['FPOGX'],  # нормализованные координаты 0-1
        'y': df['FPOGY'],
        'valid': df['FPOGV'] == 1  # валидность данных
    })

    # Фильтрация только валидных данных
    valid_count = processed_df['valid'].sum()
    total_count = len(processed_df)
    print(f"\nЗагружено {total_count} записей, валидных: {valid_count} ({valid_count/total_count*100:.1f}%)")

    # Информация о медиа
    media_info = processed_df.groupby('media_name').agg({
        'time': ['min', 'max', 'count']
    }).reset_index()
    print(f"\nНайдено {len(media_info)} изображений:")
    for _, row in media_info.iterrows():
        duration = row[('time', 'max')] - row[('time', 'min')]
        start_time = row[('time', 'min')]
        print(f"  {row['media_name']}: {start_time:.1f}s - {row[('time', 'max')]:.1f}s (длительность {duration:.1f}s, {row[('time', 'count')]} точек)")

    total_duration = processed_df['time'].max() - processed_df['time'].min()
    print(f"\nОбщая длительность эксперимента: {total_duration:.1f}s")

    return processed_df


def load_fixations_data(csv_path):
    """
    Загрузка pre-computed фиксаций из Gazepoint fixations CSV.

    В fixations CSV каждая строка — это одна фиксация (уже вычисленная),
    в отличие от raw gaze CSV где каждая строка — один сырой сэмпл.

    Ключевые колонки:
        FPOGX, FPOGY  — нормализованный центроид фиксации (0-1)
        FPOGS         — время начала фиксации (локальное, сбрасывается для каждого изображения)
        FPOGD         — длительность фиксации в секундах
        FPOGID        — порядковый номер фиксации
        FPOGV         — признак валидности (1 = валидная)
        SACCADE_MAG   — амплитуда саккады ДО этой фиксации (пиксели)
        SACCADE_DIR   — направление саккады ДО этой фиксации (градусы)
        MEDIA_NAME    — имя изображения

    Локальные времена FPOGS конвертируются в глобальную временную шкалу
    (ту же, что создаёт load_eyetracking_data через накопленные смещения).

    Args:
        csv_path: путь к CSV файлу с фиксациями (User 2_fixations.csv)

    Returns:
        DataFrame с колонками:
            media_name, fpog_id, x, y,
            start_time (global), end_time (global), duration,
            saccade_mag, saccade_dir
        Отсортирован по start_time.
    """
    csv_path = str(csv_path)
    print(f"\nЗагрузка данных фиксаций из {csv_path}...")

    df = pd.read_csv(csv_path)

    # Находим колонку TIME (в имени содержит дату записи)
    time_col = next((c for c in df.columns if c.startswith('TIME')), None)
    if time_col is None:
        raise ValueError("В CSV не найдена колонка TIME(...)")

    # ---------- Вычисляем накопленные смещения по изображениям ----------
    # Логика аналогична load_eyetracking_data:
    # локальное время каждого изображения начинается с ~0,
    # поэтому суммируем максимальные значения TIME предыдущих изображений.

    # Порядок появления изображений (сохраняем первоначальный порядок)
    seen: set = set()
    media_order: list = []
    for m in df['MEDIA_NAME']:
        if m not in seen:
            media_order.append(m)
            seen.add(m)

    # Максимальное локальное время = длительность показа изображения
    media_max_time = {
        m: df.loc[df['MEDIA_NAME'] == m, time_col].max()
        for m in media_order
    }

    # Накопленные смещения: offset[i] = сумма длительностей изображений 0..i-1
    media_offset: dict = {}
    cumulative = 0.0
    for m in media_order:
        media_offset[m] = cumulative
        cumulative += media_max_time[m]
        print(f"  {m}: локальная длительность={media_max_time[m]:.2f}s, "
              f"глобальное смещение={media_offset[m]:.2f}s")

    # ---------- Собираем DataFrame фиксаций ----------
    rows = []
    for _, row in df.iterrows():
        # Пропускаем невалидные фиксации
        if int(row['FPOGV']) != 1:
            continue

        media = row['MEDIA_NAME']
        offset = media_offset.get(media, 0.0)

        fpog_s = float(row['FPOGS'])
        fpog_d = float(row['FPOGD'])

        # Глобальное время = смещение + локальное время начала фиксации
        start_time = offset + fpog_s
        end_time = start_time + fpog_d

        rows.append({
            'media_name':  media,
            'fpog_id':     int(row['FPOGID']),
            'x':           float(row['FPOGX']),
            'y':           float(row['FPOGY']),
            'start_time':  start_time,
            'end_time':    end_time,
            'duration':    fpog_d,
            'saccade_mag': float(row['SACCADE_MAG']),  # амплитуда саккады ДО этой фиксации
            'saccade_dir': float(row['SACCADE_DIR']),  # направление саккады (градусы)
        })

    result = pd.DataFrame(rows)
    if len(result) > 0:
        result = result.sort_values('start_time').reset_index(drop=True)

    n_media = result['media_name'].nunique() if len(result) > 0 else 0
    print(f"  → Загружено {len(result)} фиксаций по {n_media} изображениям")
    if len(result) > 0:
        print(f"  → Средняя длительность: {result['duration'].mean()*1000:.0f}ms")
        print(f"  → Диапазон: {result['duration'].min()*1000:.0f}ms — "
              f"{result['duration'].max()*1000:.0f}ms")

    return result


def load_gsr_data(vhdr_path):
    """
    Загрузка данных GSR из формата BrainVision.

    Args:
        vhdr_path: путь к .vhdr файлу

    Returns:
        dict с ключами: signal (np.array), sampling_rate (int), times (np.array)
    """
    print(f"\nЗагрузка данных GSR из {vhdr_path}...")

    # Загрузка с помощью MNE
    raw = mne.io.read_raw_brainvision(vhdr_path, preload=True, verbose=False)

    # Получение данных
    data, times = raw.get_data(return_times=True)

    # Берем первый (и единственный) канал
    signal = data[0, :]
    sampling_rate = int(raw.info['sfreq'])

    print(f"Загружено {len(signal)} отсчетов")
    print(f"Частота дискретизации: {sampling_rate} Hz")
    print(f"Длительность: {times[-1]:.1f} секунд")
    print(f"Диапазон значений: {signal.min():.6f} - {signal.max():.6f}")

    return {
        'signal': signal,
        'sampling_rate': sampling_rate,
        'times': times
    }


def load_stimulus_images(photos_dir):
    """
    Загрузка всех изображений стимулов из папки.

    Args:
        photos_dir: путь к папке с изображениями

    Returns:
        dict {media_name: PIL.Image}
    """
    print(f"\nЗагрузка изображений из {photos_dir}...")

    photos_path = Path(photos_dir)
    images = {}

    # Поддерживаемые форматы
    extensions = ['.png', '.jpg', '.jpeg', '.jfif']

    for ext in extensions:
        for img_path in photos_path.glob(f'*{ext}'):
            try:
                img = Image.open(img_path)
                # Конвертация в RGB если нужно
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                images[img_path.name] = img
                print(f"  Загружено: {img_path.name} ({img.size[0]}x{img.size[1]})")
            except Exception as e:
                print(f"  Ошибка загрузки {img_path.name}: {e}")

    print(f"\nВсего загружено изображений: {len(images)}")

    return images


def get_data_summary(eyetracking_df, gsr_data, images):
    """
    Получение сводной информации о загруженных данных.
    Проверяет соответствие изображений в папке и CSV.

    Returns:
        dict со статистикой
    """
    et_duration = eyetracking_df['time'].max() - eyetracking_df['time'].min()
    gsr_duration = gsr_data['times'][-1]

    # Получение списка изображений из CSV
    media_in_csv = set(eyetracking_df['media_name'].unique())

    # Получение списка изображений из папки
    media_in_folder = set(images.keys())

    # Проверка несоответствий
    missing_in_csv = media_in_folder - media_in_csv
    missing_in_folder = media_in_csv - media_in_folder

    # Вывод предупреждений
    if missing_in_csv:
        print("\n⚠️  ПРЕДУПРЕЖДЕНИЕ: Изображения есть в папке, но НЕТ в CSV:")
        for img in missing_in_csv:
            print(f"   - {img}")
        print("   Эти изображения не будут использоваться.")

    if missing_in_folder:
        print("\n❌ ОШИБКА: Изображения есть в CSV, но НЕТ в папке:")
        for img in missing_in_folder:
            print(f"   - {img}")
        print("   Приложение может работать некорректно!")

    summary = {
        'eyetracking': {
            'duration': et_duration,
            'points': len(eyetracking_df),
            'valid_points': eyetracking_df['valid'].sum(),
            'media_count': eyetracking_df['media_name'].nunique(),
            'start_time': eyetracking_df['time'].min(),
            'end_time': eyetracking_df['time'].max()
        },
        'gsr': {
            'duration': gsr_duration,
            'samples': len(gsr_data['signal']),
            'sampling_rate': gsr_data['sampling_rate'],
            'min_value': float(gsr_data['signal'].min()),
            'max_value': float(gsr_data['signal'].max()),
            'mean_value': float(gsr_data['signal'].mean())
        },
        'images': {
            'count': len(images),
            'names': list(images.keys()),
            'in_csv_only': list(missing_in_folder),
            'in_folder_only': list(missing_in_csv)
        }
    }

    return summary


if __name__ == '__main__':
    # Тестирование модуля
    base_path = Path(__file__).parent.parent

    # Загрузка данных
    et_df = load_eyetracking_data(base_path / 'User 2_all_gaze.csv')
    gsr_data = load_gsr_data(base_path / 'gsr' / 'NeoRec_2026-05-12_17-45-08.vhdr')
    images = load_stimulus_images(base_path / 'photos')

    # Сводка
    summary = get_data_summary(et_df, gsr_data, images)
    print("\n" + "="*50)
    print("СВОДКА ДАННЫХ")
    print("="*50)
    print(f"\nАйтрекинг:")
    print(f"  Длительность: {summary['eyetracking']['duration']:.1f}s")
    print(f"  Точек: {summary['eyetracking']['points']}")
    print(f"  Валидных: {summary['eyetracking']['valid_points']}")
    print(f"\nGSR:")
    print(f"  Длительность: {summary['gsr']['duration']:.1f}s")
    print(f"  Отсчетов: {summary['gsr']['samples']}")
    print(f"\nИзображения: {summary['images']['count']}")
