"""
Модуль обработки данных айтрекинга.
"""

import pandas as pd
import numpy as np


class EyetrackingProcessor:
    """Класс для обработки данных айтрекинга."""

    def __init__(self, eyetracking_df):
        """
        Инициализация процессора айтрекинга.

        Args:
            eyetracking_df: DataFrame с данными айтрекинга
        """
        # Предварительная сортировка и кэш numpy-массивов для O(log N) поиска
        self.df = eyetracking_df.sort_values('time').reset_index(drop=True)
        self._times_np = self.df['time'].values          # numpy view, не копия
        self._x_np = self.df['x'].values
        self._y_np = self.df['y'].values
        self._valid_np = self.df['valid'].values
        self._media_np = self.df['media_name'].values
        self.media_sequence = self._get_media_sequence()

    def _get_media_sequence(self):
        """
        Получение последовательности показа изображений.

        Returns:
            list of dict с информацией о каждом изображении
        """
        sequence = []
        current_media = None
        start_time = None

        for idx, row in self.df.iterrows():
            if row['media_name'] != current_media:
                # Сохранение предыдущего изображения
                if current_media is not None:
                    sequence.append({
                        'media_name': current_media,
                        'start_time': start_time,
                        'end_time': row['time'],
                        'duration': row['time'] - start_time
                    })

                # Начало нового изображения
                current_media = row['media_name']
                start_time = row['time']

        # Добавление последнего изображения
        if current_media is not None:
            sequence.append({
                'media_name': current_media,
                'start_time': start_time,
                'end_time': self.df['time'].iloc[-1],
                'duration': self.df['time'].iloc[-1] - start_time
            })

        return sequence

    def get_media_sequence(self):
        """Получение последовательности показа изображений."""
        return self.media_sequence

    def filter_by_media(self, media_name):
        """
        Фильтрация данных по имени изображения.

        Args:
            media_name: имя изображения

        Returns:
            DataFrame с данными только для этого изображения
        """
        return self.df[self.df['media_name'] == media_name].copy()

    def filter_by_time_range(self, start_time, end_time):
        """
        Фильтрация данных по временному диапазону (O(log N) с np.searchsorted).

        Args:
            start_time: начальное время в секундах
            end_time: конечное время в секундах

        Returns:
            DataFrame с данными для этого диапазона
        """
        i_start = np.searchsorted(self._times_np, start_time, side='left')
        i_end = np.searchsorted(self._times_np, end_time, side='right')
        return self.df.iloc[i_start:i_end].copy()

    def get_valid_data_only(self, df=None):
        """
        Получение только валидных данных.

        Args:
            df: DataFrame для фильтрации (если None, используется self.df)

        Returns:
            DataFrame только с валидными данными
        """
        if df is None:
            df = self.df
        return df[df['valid'] == True].copy()

    def convert_coordinates(self, x, y, image_width, image_height):
        """
        Конвертация нормализованных координат в пиксели.

        Args:
            x: нормализованная координата X (0-1)
            y: нормализованная координата Y (0-1)
            image_width: ширина изображения в пикселях
            image_height: высота изображения в пикселях

        Returns:
            tuple (pixel_x, pixel_y)
        """
        pixel_x = int(x * image_width)
        pixel_y = int(y * image_height)

        # Ограничение границами изображения
        pixel_x = max(0, min(pixel_x, image_width - 1))
        pixel_y = max(0, min(pixel_y, image_height - 1))

        return pixel_x, pixel_y

    def get_gaze_points_for_media(self, media_name, image_width, image_height,
                                   up_to_time=None, valid_only=True, downsample=True):
        """
        Получение точек взгляда для изображения в пиксельных координатах.
        Оптимизированная версия с numpy напрямую (без промежуточных DataFrame).

        Args:
            media_name: имя изображения
            image_width: ширина изображения
            image_height: высота изображения
            up_to_time: если указано, вернуть данные только до этого времени
            valid_only: возвращать только валидные данные
            downsample: применять downsampling 60Hz → 30Hz (по умолчанию True)

        Returns:
            list of tuples (x, y, time)
        """
        # Найти временной диапазон для этого изображения
        media_info = None
        for m in self.media_sequence:
            if m['media_name'] == media_name:
                media_info = m
                break

        if not media_info:
            return []

        start_time = media_info['start_time']
        end_time = up_to_time if up_to_time is not None else media_info['end_time']

        # O(log N) поиск границ
        i_start = np.searchsorted(self._times_np, start_time, side='left')
        i_end = np.searchsorted(self._times_np, end_time, side='right')

        # Извлечение numpy slices
        x = self._x_np[i_start:i_end]
        y = self._y_np[i_start:i_end]
        times = self._times_np[i_start:i_end]
        valid = self._valid_np[i_start:i_end]
        media = self._media_np[i_start:i_end]

        # Фильтрация по media_name
        media_mask = (media == media_name)
        x = x[media_mask]
        y = y[media_mask]
        times = times[media_mask]
        valid = valid[media_mask]

        # Фильтрация валидных данных
        if valid_only:
            x = x[valid]
            y = y[valid]
            times = times[valid]

        # Быстрый выход если нет данных
        if len(x) == 0:
            return []

        # Downsampling 60Hz → 30Hz (берем каждую 2-ю точку)
        if downsample:
            x = x[::2]
            y = y[::2]
            times = times[::2]

        # Векторизованная конвертация координат
        px = (x * image_width).astype(int).clip(0, image_width - 1)
        py = (y * image_height).astype(int).clip(0, image_height - 1)

        return list(zip(px.tolist(), py.tolist(), times.tolist()))

    def calculate_fixations(self, df=None, velocity_threshold=30, min_duration=0.1):
        """
        Расчет фиксаций из сырых данных взгляда.

        Простой алгоритм на основе скорости движения глаз.

        Args:
            df: DataFrame с данными (если None, используется self.df)
            velocity_threshold: порог скорости для определения фиксации (пикс/сек)
            min_duration: минимальная длительность фиксации в секундах

        Returns:
            list of dict с информацией о фиксациях
        """
        if df is None:
            df = self.df

        df = self.get_valid_data_only(df)

        if len(df) < 2:
            return []

        fixations = []
        current_fixation = None

        for i in range(1, len(df)):
            prev_row = df.iloc[i-1]
            curr_row = df.iloc[i]

            # Расчет скорости (упрощенный)
            dx = curr_row['x'] - prev_row['x']
            dy = curr_row['y'] - prev_row['y']
            dt = curr_row['time'] - prev_row['time']

            if dt > 0:
                velocity = np.sqrt(dx**2 + dy**2) / dt
            else:
                velocity = 0

            # Определение фиксации
            if velocity < velocity_threshold:
                if current_fixation is None:
                    # Начало новой фиксации
                    current_fixation = {
                        'start_time': prev_row['time'],
                        'x_sum': prev_row['x'],
                        'y_sum': prev_row['y'],
                        'count': 1
                    }
                else:
                    # Продолжение фиксации
                    current_fixation['x_sum'] += curr_row['x']
                    current_fixation['y_sum'] += curr_row['y']
                    current_fixation['count'] += 1
            else:
                # Конец фиксации
                if current_fixation is not None:
                    duration = curr_row['time'] - current_fixation['start_time']
                    if duration >= min_duration:
                        fixations.append({
                            'start_time': current_fixation['start_time'],
                            'end_time': curr_row['time'],
                            'duration': duration,
                            'x': current_fixation['x_sum'] / current_fixation['count'],
                            'y': current_fixation['y_sum'] / current_fixation['count']
                        })
                    current_fixation = None

        return fixations

    def get_current_media_at_time(self, time):
        """
        Определение текущего изображения в заданный момент времени.

        Args:
            time: время в секундах

        Returns:
            str имя изображения или None
        """
        for media_info in self.media_sequence:
            if media_info['start_time'] <= time <= media_info['end_time']:
                return media_info['media_name']
        return None

    def get_statistics(self):
        """
        Получение статистики данных айтрекинга.

        Returns:
            dict со статистикой
        """
        valid_df = self.get_valid_data_only()

        stats = {
            'total_points': len(self.df),
            'valid_points': len(valid_df),
            'validity_rate': len(valid_df) / len(self.df) * 100,
            'duration': self.df['time'].max() - self.df['time'].min(),
            'media_count': self.df['media_name'].nunique(),
            'media_sequence': self.media_sequence
        }

        return stats


if __name__ == '__main__':
    # Тестирование модуля
    from pathlib import Path
    import sys
    sys.path.append(str(Path(__file__).parent))
    from data_loader import load_eyetracking_data

    base_path = Path(__file__).parent.parent
    et_df = load_eyetracking_data(base_path / 'User 2_all_gaze.csv')

    # Создание процессора
    processor = EyetrackingProcessor(et_df)

    # Статистика
    stats = processor.get_statistics()
    print("\n" + "="*50)
    print("СТАТИСТИКА АЙТРЕКИНГА")
    print("="*50)
    print(f"\nВсего точек: {stats['total_points']}")
    print(f"Валидных: {stats['valid_points']} ({stats['validity_rate']:.1f}%)")
    print(f"Длительность: {stats['duration']:.1f}s")
    print(f"Изображений: {stats['media_count']}")
    print(f"\nПоследовательность показа:")
    for i, media in enumerate(stats['media_sequence'], 1):
        print(f"  {i}. {media['media_name']}: {media['duration']:.1f}s")
