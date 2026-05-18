"""
Модуль синхронизации данных айтрекинга и GSR.
"""

import numpy as np


class DataSynchronizer:
    """Класс для синхронизации данных айтрекинга и GSR."""

    def __init__(self, eyetracking_processor, gsr_processor):
        """
        Инициализация синхронизатора.

        Args:
            eyetracking_processor: экземпляр EyetrackingProcessor
            gsr_processor: экземпляр GSRProcessor
        """
        self.et_processor = eyetracking_processor
        self.gsr_processor = gsr_processor

        # Временные границы (теперь время начинается с 0)
        self.et_start = 0.0  # Начало эксперимента
        self.et_end = eyetracking_processor.df['time'].max()
        self.duration = self.et_end

    def get_data_at_time(self, current_time, window_size=2.0, gsr_window=30.0):
        """
        Получение синхронизированных данных для текущего момента времени.

        Args:
            current_time: текущее время в секундах (относительно начала айтрекинга)
            window_size: размер окна для айтрекинга в секундах (для саккад)
            gsr_window: размер окна для GSR в секундах (±window от current_time)

        Returns:
            dict с синхронизированными данными
        """
        # Проверка границ
        if current_time < self.et_start:
            current_time = self.et_start
        elif current_time > self.et_end:
            current_time = self.et_end

        # Получение текущего изображения
        current_media = self.et_processor.get_current_media_at_time(current_time)

        # Данные айтрекинга
        if current_media:
            # Для хитмапы: все данные от начала показа изображения до текущего момента
            media_info = None
            for m in self.et_processor.media_sequence:
                if m['media_name'] == current_media:
                    media_info = m
                    break

            if media_info:
                # Накопительные данные для хитмапы
                heatmap_data = self.et_processor.filter_by_time_range(
                    media_info['start_time'],
                    current_time
                )

                # Данные для саккад (последние N секунд)
                scanpath_start = max(media_info['start_time'], current_time - window_size)
                scanpath_data = self.et_processor.filter_by_time_range(
                    scanpath_start,
                    current_time
                )
            else:
                heatmap_data = self.et_processor.df.iloc[0:0]  # пустой DataFrame
                scanpath_data = self.et_processor.df.iloc[0:0]
        else:
            heatmap_data = self.et_processor.df.iloc[0:0]
            scanpath_data = self.et_processor.df.iloc[0:0]

        # Данные GSR - ОКНО ВОКРУГ ТЕКУЩЕГО МОМЕНТА (не от начала!)
        # Получаем окно [current_time - gsr_window, current_time + gsr_window]
        gsr_start = max(0, current_time - gsr_window)
        gsr_end = min(self.et_end, current_time + gsr_window)

        gsr_data = self.gsr_processor.get_signal_for_range(
            gsr_start,
            gsr_end,
            aligned=True
        )

        # Добавляем информацию о текущем времени и скользящий mean
        gsr_data['current_time'] = current_time
        # Вычисляем скользящий mean за последние 60 секунд
        gsr_data['sliding_mean'] = self.gsr_processor.get_sliding_mean(current_time, window=60)

        return {
            'current_time': current_time,
            'current_media': current_media,
            'media_info': media_info if current_media else None,
            'eyetracking': {
                'heatmap': heatmap_data,
                'scanpath': scanpath_data
            },
            'gsr': gsr_data
        }

    def get_data_for_media(self, media_name, up_to_time=None):
        """
        Получение всех данных для конкретного изображения.

        Args:
            media_name: имя изображения
            up_to_time: если указано, вернуть данные только до этого времени

        Returns:
            dict с данными для изображения
        """
        # Информация об изображении
        media_info = None
        for m in self.et_processor.media_sequence:
            if m['media_name'] == media_name:
                media_info = m
                break

        if not media_info:
            return None

        # Определение временного диапазона
        start_time = media_info['start_time']
        end_time = up_to_time if up_to_time else media_info['end_time']

        # Данные айтрекинга
        et_data = self.et_processor.filter_by_time_range(start_time, end_time)

        # Данные GSR для этого диапазона
        gsr_data = self.gsr_processor.get_signal_for_range(
            start_time,
            end_time,
            aligned=True
        )

        return {
            'media_name': media_name,
            'media_info': media_info,
            'start_time': start_time,
            'end_time': end_time,
            'eyetracking': et_data,
            'gsr': gsr_data
        }

    def get_timeline_info(self):
        """
        Получение информации о временной шкале.

        Returns:
            dict с информацией о временной шкале
        """
        return {
            'start_time': self.et_start,
            'end_time': self.et_end,
            'duration': self.duration,
            'media_sequence': self.et_processor.media_sequence,
            'before_exp_duration': self.gsr_processor.before_exp_duration
        }

    def validate_synchronization(self):
        """
        Проверка корректности синхронизации данных.

        Returns:
            dict с результатами проверки
        """
        # Проверка длительностей
        et_duration = self.duration
        gsr_duration = self.gsr_processor.times[-1] - self.gsr_processor.before_exp_duration

        duration_diff = abs(et_duration - gsr_duration)
        duration_match = duration_diff < 5.0  # допуск 5 секунд

        # Проверка временных меток
        et_times = self.et_processor.df['time'].values
        gsr_aligned_times = self.gsr_processor.get_aligned_times()

        et_range = (et_times.min(), et_times.max())
        gsr_range = (gsr_aligned_times.min(), gsr_aligned_times.max())

        # Проверка покрытия
        coverage_ok = (gsr_range[0] <= et_range[0]) and (gsr_range[1] >= et_range[1])

        validation = {
            'duration_match': duration_match,
            'duration_diff': duration_diff,
            'et_duration': et_duration,
            'gsr_duration': gsr_duration,
            'coverage_ok': coverage_ok,
            'et_range': et_range,
            'gsr_range': gsr_range,
            'before_exp_duration': self.gsr_processor.before_exp_duration
        }

        return validation

    def get_export_data(self, start_time=None, end_time=None):
        """
        Получение данных для экспорта.

        Args:
            start_time: начальное время (если None, с начала)
            end_time: конечное время (если None, до конца)

        Returns:
            dict с данными для экспорта
        """
        if start_time is None:
            start_time = self.et_start
        if end_time is None:
            end_time = self.et_end

        # Данные айтрекинга
        et_data = self.et_processor.filter_by_time_range(start_time, end_time)

        # Данные GSR
        gsr_data = self.gsr_processor.get_signal_for_range(
            start_time,
            end_time,
            aligned=True
        )

        # Определение изображений в диапазоне
        media_in_range = []
        for media_info in self.et_processor.media_sequence:
            if (media_info['start_time'] <= end_time and
                media_info['end_time'] >= start_time):
                media_in_range.append(media_info)

        return {
            'start_time': start_time,
            'end_time': end_time,
            'duration': end_time - start_time,
            'eyetracking': et_data,
            'gsr': gsr_data,
            'media_sequence': media_in_range
        }


if __name__ == '__main__':
    # Тестирование модуля
    from pathlib import Path
    import sys
    sys.path.append(str(Path(__file__).parent))
    from data_loader import load_eyetracking_data, load_gsr_data
    from eyetracking_processor import EyetrackingProcessor
    from gsr_processor import GSRProcessor

    base_path = Path(__file__).parent.parent

    # Загрузка данных
    print("Загрузка данных...")
    et_df = load_eyetracking_data(base_path / 'User 2_all_gaze.csv')
    gsr_data = load_gsr_data(base_path / 'gsr' / 'NeoRec_2026-05-12_17-45-08.vhdr')

    # Создание процессоров
    et_processor = EyetrackingProcessor(et_df)
    gsr_processor = GSRProcessor(gsr_data, before_exp_duration=60)

    # Создание синхронизатора
    synchronizer = DataSynchronizer(et_processor, gsr_processor)

    # Валидация синхронизации
    validation = synchronizer.validate_synchronization()
    print("\n" + "="*50)
    print("ВАЛИДАЦИЯ СИНХРОНИЗАЦИИ")
    print("="*50)
    print(f"\nДлительность айтрекинга: {validation['et_duration']:.1f}s")
    print(f"Длительность GSR (после baseline): {validation['gsr_duration']:.1f}s")
    print(f"Разница: {validation['duration_diff']:.1f}s")
    print(f"Совпадение длительностей: {'✓' if validation['duration_match'] else '✗'}")
    print(f"Покрытие данных: {'✓' if validation['coverage_ok'] else '✗'}")

    # Тест получения данных для момента времени
    test_time = 10.0
    data = synchronizer.get_data_at_time(test_time)
    print(f"\nДанные для t={test_time}s:")
    print(f"  Текущее изображение: {data['current_media']}")
    print(f"  Точек для хитмапы: {len(data['eyetracking']['heatmap'])}")
    print(f"  Точек для саккад: {len(data['eyetracking']['scanpath'])}")
    print(f"  Отсчетов GSR: {len(data['gsr']['signal'])}")
