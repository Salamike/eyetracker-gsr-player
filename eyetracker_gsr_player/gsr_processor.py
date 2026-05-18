"""
Модуль обработки данных GSR (электродермальная активность).
"""

import numpy as np
from scipy import signal


class GSRProcessor:
    """Класс для обработки данных GSR."""

    def __init__(self, gsr_data, before_exp_duration=60):
        """
        Инициализация процессора GSR.

        Args:
            gsr_data: dict с ключами signal, sampling_rate, times
            before_exp_duration: длительность периода до эксперимента в секундах
        """
        self.raw_signal = gsr_data['signal']
        self.sampling_rate = gsr_data['sampling_rate']
        self.times = gsr_data['times']
        self.before_exp_duration = before_exp_duration

        # Параметры фильтрации
        self.highpass_freq = None  # Hz, None = отключен
        self.lowpass_freq = 1.0    # Hz, None = отключен
        self.notch_enabled = False
        self.notch_freq = 50.0     # Hz (50 или 60 для сетевой помехи)

        # Отфильтрованный сигнал (кэш)
        self.filtered_signal = None
        self._apply_filters()

        # Вычисление статистики периода до эксперимента от сырого сигнала
        self._calculate_before_exp_stats()

    def _calculate_before_exp_stats(self):
        """Вычисление статистики периода до эксперимента (ДО фильтрации)."""
        before_exp_samples = int(self.before_exp_duration * self.sampling_rate)
        before_exp_signal = self.raw_signal[:before_exp_samples]

        self.before_exp_mean = np.mean(before_exp_signal)
        self.before_exp_std = np.std(before_exp_signal)
        self.before_exp_min = np.min(before_exp_signal)
        self.before_exp_max = np.max(before_exp_signal)

        print(f"Before experiment статистика ({self.before_exp_duration}s, ДО фильтрации):")
        print(f"  Среднее: {self.before_exp_mean:.6f}")
        print(f"  Std: {self.before_exp_std:.6f}")
        print(f"  Диапазон: {self.before_exp_min:.6f} - {self.before_exp_max:.6f}")

    def _apply_filters(self):
        """
        Применение фильтров ко всему сигналу.
        Результат сохраняется в self.filtered_signal.
        """
        from scipy.signal import butter, sosfiltfilt, iirnotch

        signal = self.raw_signal.copy()
        nyquist = self.sampling_rate / 2.0

        # High-pass фильтр
        if self.highpass_freq is not None and self.highpass_freq > 0:
            if self.highpass_freq < nyquist:
                sos = butter(4, self.highpass_freq / nyquist, btype='high', output='sos')
                try:
                    signal = sosfiltfilt(sos, signal)
                    print(f"  Applied high-pass filter: {self.highpass_freq} Hz")
                except Exception as e:
                    print(f"  Warning: High-pass filtering failed: {e}")

        # Low-pass фильтр
        if self.lowpass_freq is not None and self.lowpass_freq > 0:
            if self.lowpass_freq < nyquist:
                sos = butter(4, self.lowpass_freq / nyquist, btype='low', output='sos')
                try:
                    signal = sosfiltfilt(sos, signal)
                    print(f"  Applied low-pass filter: {self.lowpass_freq} Hz")
                except Exception as e:
                    print(f"  Warning: Low-pass filtering failed: {e}")

        # Notch фильтр (для удаления сетевой помехи 50/60 Hz)
        if self.notch_enabled and self.notch_freq > 0:
            if self.notch_freq < nyquist:
                # Quality factor (ширина полосы подавления)
                Q = 30.0
                b, a = iirnotch(self.notch_freq, Q, self.sampling_rate)
                try:
                    from scipy.signal import filtfilt
                    signal = filtfilt(b, a, signal)
                    print(f"  Applied notch filter: {self.notch_freq} Hz")
                except Exception as e:
                    print(f"  Warning: Notch filtering failed: {e}")

        self.filtered_signal = signal

    def set_filters(self, highpass=None, lowpass=1.0, notch_enabled=False, notch_freq=50.0):
        """
        Установка параметров фильтрации и пересчёт.

        Args:
            highpass: частота high-pass фильтра в Hz (None = отключен)
            lowpass: частота low-pass фильтра в Hz (None = отключен)
            notch_enabled: включить notch фильтр
            notch_freq: частота notch фильтра (50 или 60 Hz)
        """
        self.highpass_freq = highpass
        self.lowpass_freq = lowpass
        self.notch_enabled = notch_enabled
        self.notch_freq = notch_freq

        print(f"\nApplying GSR filters:")
        print(f"  High-pass: {highpass if highpass else 'OFF'} Hz")
        print(f"  Low-pass: {lowpass if lowpass else 'OFF'} Hz")
        print(f"  Notch: {'ON' if notch_enabled else 'OFF'} ({notch_freq} Hz)")

        self._apply_filters()
        print("  Filtering complete!")

    def _calculate_before_exp_stats(self):
        """Вычисление статистики периода до эксперимента (ДО фильтрации)."""
        before_exp_samples = int(self.before_exp_duration * self.sampling_rate)
        before_exp_signal = self.raw_signal[:before_exp_samples]

        self.before_exp_mean = np.mean(before_exp_signal)
        self.before_exp_std = np.std(before_exp_signal)
        self.before_exp_min = np.min(before_exp_signal)
        self.before_exp_max = np.max(before_exp_signal)

        print(f"Before experiment статистика ({self.before_exp_duration}s, ДО фильтрации):")
        print(f"  Среднее: {self.before_exp_mean:.6f}")
        print(f"  Std: {self.before_exp_std:.6f}")
        print(f"  Диапазон: {self.before_exp_min:.6f} - {self.before_exp_max:.6f}")

    def get_sliding_mean(self, current_time, window=60):
        """
        Вычисление скользящего mean за последние N секунд от текущего момента.
        Применяется фильтрация и downsampling как в get_signal_for_range.

        Если окно больше доступных данных до текущего момента — использует всё что есть.

        Args:
            current_time: текущее время (aligned, от начала эксперимента)
            window: размер окна в секундах (по умолчанию 60)

        Returns:
            float: среднее значение за окно
        """
        from scipy.signal import butter, sosfiltfilt

        # Определяем временной диапазон окна
        # current_time может быть отрицательным (до начала эксперимента)
        window_start = current_time - window
        window_end = current_time

        # Конвертируем в абсолютное время GSR
        abs_start = window_start + self.before_exp_duration
        abs_end = window_end + self.before_exp_duration

        # Ограничиваем границами записи
        # Если окно больше доступных данных — берём от начала записи
        abs_start = max(0, abs_start)
        abs_end = min(self.times[-1], abs_end)

        # Если окно выходит за пределы — используем всё что есть до текущего момента
        if abs_start < 0:
            abs_start = 0

        # Извлекаем данные из отфильтрованного сигнала
        start_idx = int(abs_start * self.sampling_rate)
        end_idx = int(abs_end * self.sampling_rate)
        window_signal = self.filtered_signal[start_idx:end_idx].copy()

        if len(window_signal) == 0:
            return 0.0

        # Downsampling до 30 Hz
        downsample_to = 30
        if downsample_to < self.sampling_rate and len(window_signal) > 0:
            target_num_points = int(len(window_signal) * downsample_to / self.sampling_rate)
            if target_num_points > 0:
                indices = np.linspace(0, len(window_signal) - 1, target_num_points, dtype=int)
                window_signal = window_signal[indices]

        # Вычисляем mean
        return float(np.mean(window_signal))

    def set_before_exp_duration(self, duration):
        """
        Изменение длительности периода до эксперимента.

        Args:
            duration: новая длительность в секундах
        """
        self.before_exp_duration = duration
        self._calculate_before_exp_stats()

    def get_normalized_signal(self):
        """
        Получение нормализованного сигнала GSR.

        Returns:
            np.array нормализованных значений (z-score относительно before_exp)
        """
        # Z-score нормализация относительно before_exp
        normalized = (self.raw_signal - self.before_exp_mean) / self.before_exp_std
        return normalized

    def get_aligned_times(self):
        """
        Получение временных меток, выровненных с айтрекингом.

        Вычитает before_exp_duration, чтобы время 0 соответствовало началу эксперимента.

        Returns:
            np.array временных меток
        """
        return self.times - self.before_exp_duration

    def get_signal_at_time(self, time, window=30.0, aligned=True, downsample_to=30, apply_filter=True):
        """
        Получение сигнала GSR для заданного временного окна.

        Args:
            time: центральное время в секундах
            window: размер окна в секундах (±window)
            aligned: использовать выровненное время (True) или абсолютное (False)
            downsample_to: целевая частота дискретизации в Hz (по умолчанию 30)
            apply_filter: игнорируется (фильтры уже применены к filtered_signal)

        Returns:
            dict с ключами: times, signal, experiment_mean
        """
        if aligned:
            # Конвертация в абсолютное время GSR
            abs_time = time + self.before_exp_duration
        else:
            abs_time = time

        # Определение индексов окна
        start_time = max(0, abs_time - window)
        end_time = min(self.times[-1], abs_time + window)

        start_idx = int(start_time * self.sampling_rate)
        end_idx = int(end_time * self.sampling_rate)

        # Извлечение данных из отфильтрованного сигнала
        window_times = self.times[start_idx:end_idx]
        window_signal = self.filtered_signal[start_idx:end_idx]

        # Downsampling для ускорения отображения
        if downsample_to and downsample_to < self.sampling_rate:
            target_num_points = int(len(window_times) * downsample_to / self.sampling_rate)
            if target_num_points > 0:
                # Создаем индексы для равномерного выбора точек
                indices = np.linspace(0, len(window_times) - 1, target_num_points, dtype=int)
                window_times = window_times[indices]
                window_signal = window_signal[indices]

        if aligned:
            # Выравнивание временных меток
            window_times = window_times - self.before_exp_duration

        return {
            'times': window_times,
            'signal': window_signal,
            'current_time': time
        }

    def get_signal_for_range(self, start_time, end_time, aligned=True, downsample_to=30, apply_filter=True):
        """
        Получение сигнала GSR для заданного временного диапазона.

        Args:
            start_time: начальное время в секундах
            end_time: конечное время в секундах
            aligned: использовать выровненное время (True) или абсолютное (False)
            downsample_to: целевая частота дискретизации в Hz (по умолчанию 30)
            apply_filter: игнорируется (фильтры уже применены к filtered_signal)

        Returns:
            dict с ключами: times, signal
        """
        if aligned:
            abs_start = start_time + self.before_exp_duration
            abs_end = end_time + self.before_exp_duration
        else:
            abs_start = start_time
            abs_end = end_time

        start_idx = int(abs_start * self.sampling_rate)
        end_idx = int(abs_end * self.sampling_rate)

        range_times = self.times[start_idx:end_idx]
        range_signal = self.filtered_signal[start_idx:end_idx]

        # Downsampling
        if downsample_to and downsample_to < self.sampling_rate:
            target_num_points = int(len(range_times) * downsample_to / self.sampling_rate)
            if target_num_points > 0:
                indices = np.linspace(0, len(range_times) - 1, target_num_points, dtype=int)
                range_times = range_times[indices]
                range_signal = range_signal[indices]

        if aligned:
            range_times = range_times - self.before_exp_duration

        return {
            'times': range_times,
            'signal': range_signal
        }

    def apply_smoothing(self, window_length=51, polyorder=3):
        """
        Применение сглаживания к сигналу GSR (Savitzky-Golay фильтр).

        Args:
            window_length: длина окна фильтра (должна быть нечетной)
            polyorder: порядок полинома

        Returns:
            np.array сглаженного сигнала
        """
        if window_length % 2 == 0:
            window_length += 1

        smoothed = signal.savgol_filter(self.raw_signal, window_length, polyorder)
        return smoothed

    def downsample_for_display(self, target_rate=100):
        """
        Понижение частоты дискретизации для отображения (оптимизация).

        Args:
            target_rate: целевая частота в Hz

        Returns:
            dict с ключами: times, signal, sampling_rate
        """
        if target_rate >= self.sampling_rate:
            return {
                'times': self.times,
                'signal': self.raw_signal,
                'sampling_rate': self.sampling_rate
            }

        # Коэффициент прореживания
        downsample_factor = self.sampling_rate // target_rate

        # Прореживание
        downsampled_signal = self.raw_signal[::downsample_factor]
        downsampled_times = self.times[::downsample_factor]

        return {
            'times': downsampled_times,
            'signal': downsampled_signal,
            'sampling_rate': target_rate
        }

    def get_statistics(self):
        """
        Получение статистики сигнала GSR.

        Returns:
            dict со статистикой
        """
        # Статистика для всего сигнала
        full_mean = np.mean(self.raw_signal)
        full_std = np.std(self.raw_signal)

        # Статистика для экспериментальной части (после before_exp)
        exp_start_idx = int(self.before_exp_duration * self.sampling_rate)
        exp_signal = self.raw_signal[exp_start_idx:]
        exp_mean = np.mean(exp_signal)
        exp_std = np.std(exp_signal)

        return {
            'before_exp': {
                'mean': self.before_exp_mean,
                'std': self.before_exp_std,
                'min': self.before_exp_min,
                'max': self.before_exp_max,
                'duration': self.before_exp_duration
            },
            'full': {
                'mean': full_mean,
                'std': full_std,
                'min': float(np.min(self.raw_signal)),
                'max': float(np.max(self.raw_signal)),
                'duration': self.times[-1]
            },
            'experiment': {
                'mean': exp_mean,
                'std': exp_std,
                'min': float(np.min(exp_signal)),
                'max': float(np.max(exp_signal)),
                'duration': self.times[-1] - self.before_exp_duration
            }
        }


if __name__ == '__main__':
    # Тестирование модуля
    from pathlib import Path
    import sys
    sys.path.append(str(Path(__file__).parent))
    from data_loader import load_gsr_data

    base_path = Path(__file__).parent.parent
    gsr_data = load_gsr_data(base_path / 'gsr' / 'NeoRec_2026-05-12_17-45-08.vhdr')

    # Создание процессора
    processor = GSRProcessor(gsr_data, baseline_duration=60)

    # Статистика
    stats = processor.get_statistics()
    print("\n" + "="*50)
    print("СТАТИСТИКА GSR")
    print("="*50)
    print(f"\nBaseline ({stats['baseline']['duration']}s):")
    print(f"  Mean: {stats['baseline']['mean']:.6f}")
    print(f"  Std: {stats['baseline']['std']:.6f}")
    print(f"\nЭксперимент ({stats['experiment']['duration']:.1f}s):")
    print(f"  Mean: {stats['experiment']['mean']:.6f}")
    print(f"  Std: {stats['experiment']['std']:.6f}")

    # Тест получения данных для временного окна
    window_data = processor.get_signal_at_time(10.0, window=5.0)
    print(f"\nОкно вокруг t=10s: {len(window_data['signal'])} отсчетов")
