"""
Модуль визуализации данных айтрекинга и GSR.
"""

import numpy as np
import cv2
from PIL import Image
import pyqtgraph as pg
from PyQt5.QtWidgets import QWidget, QVBoxLayout


class HeatmapVisualizer:
    """Класс для создания тепловых карт взгляда с затуханием."""

    def __init__(self, sigma=50, colormap=cv2.COLORMAP_JET, fade_duration=5.0, max_display_size=750):
        """
        Инициализация визуализатора хитмапы.

        Args:
            sigma: параметр размытия Gaussian
            colormap: цветовая карта OpenCV
            fade_duration: время затухания следа в секундах
            max_display_size: максимальный размер по большей стороне (для оптимизации)
        """
        self.sigma = sigma
        self.colormap = colormap
        self.fade_duration = fade_duration
        self.max_display_size = max_display_size

        # Инкрементальный накопитель для оптимизации
        self._accum_buffer = None        # numpy float32 накопитель
        self._accum_size = None          # (height, width) буфера
        self._last_point_index = 0       # сколько точек уже отрисовано
        self._last_media = None          # для какого изображения буфер
        self._last_blur_result = None    # закешированный результат blur
        self._blur_dirty = True          # нужен ли пересчёт blur
        self._last_blended_result = None # закешированный результат blend
        self._blend_dirty = True         # нужен ли пересчёт blend

    def reset_accumulator(self, width, height, media_name=None):
        """Сброс накопителя при смене изображения."""
        self._accum_buffer = np.zeros((height, width), dtype=np.float32)
        self._accum_size = (height, width)
        self._last_point_index = 0
        self._last_media = media_name
        self._last_blur_result = None
        self._blur_dirty = True
        self._last_blended_result = None
        self._blend_dirty = True

    def add_points_incremental(self, gaze_points):
        """Добавляет только новые точки (начиная с self._last_point_index)."""
        new_points = gaze_points[self._last_point_index:]
        if not new_points:
            return False  # ничего нового

        h, w = self._accum_size
        for x, y, t in new_points:
            if 0 <= x < w and 0 <= y < h:
                cv2.circle(self._accum_buffer, (int(x), int(y)), radius=3, color=1.0, thickness=-1)

        self._last_point_index = len(gaze_points)
        self._blur_dirty = True
        self._blend_dirty = True
        return True  # были новые точки

    def apply_fade_weights(self, gaze_points, current_time):
        """Пересчитывает веса с учётом затухания — только если fade включён."""
        if self.fade_duration <= 0 or self._accum_size is None:
            return
        h, w = self._accum_size
        self._accum_buffer[:] = 0
        for x, y, t in gaze_points:
            if 0 <= x < w and 0 <= y < h:
                time_diff = current_time - t
                if 0 <= time_diff <= self.fade_duration:
                    weight = 1.0 - (time_diff / self.fade_duration)
                    cv2.circle(self._accum_buffer, (int(x), int(y)), radius=3,
                               color=float(weight), thickness=-1)
        self._last_point_index = len(gaze_points)
        self._blur_dirty = True
        self._blend_dirty = True

    def create_heatmap(self, image, gaze_points, alpha=0.5, current_time=None,
                       media_name=None, force_reset=False):
        """
        Создание тепловой карты на изображении с затуханием и альфа-каналом.

        Args:
            image: PIL.Image или numpy array
            gaze_points: list of tuples (x, y, time)
            alpha: прозрачность наложения (0-1)
            current_time: текущее время для расчета затухания
            media_name: имя текущего изображения
            force_reset: принудительный сброс накопителя

        Returns:
            numpy array с результатом (BGR)
        """
        import time
        t_start = time.perf_counter()

        # Конвертация изображения в numpy array
        if isinstance(image, Image.Image):
            img_array = np.array(image)
            # PIL использует RGB, конвертируем в BGR для OpenCV
            if len(img_array.shape) == 3 and img_array.shape[2] == 3:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
            elif img_array.shape[2] == 4:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
        else:
            img_array = image.copy()

        if len(img_array.shape) == 2:
            img_array = cv2.cvtColor(img_array, cv2.COLOR_GRAY2BGR)

        original_height, original_width = img_array.shape[:2]

        # Downscale для оптимизации, если изображение слишком большое
        scale_factor = 1.0
        max_dim = max(original_width, original_height)
        if max_dim > self.max_display_size:
            scale_factor = self.max_display_size / max_dim
            new_width = int(original_width * scale_factor)
            new_height = int(original_height * scale_factor)
            img_array = cv2.resize(img_array, (new_width, new_height), interpolation=cv2.INTER_AREA)
            # Масштабируем координаты точек
            gaze_points = [(int(x * scale_factor), int(y * scale_factor), t)
                          for x, y, t in gaze_points]

        height, width = img_array.shape[:2]

        # Инициализация накопителя при смене изображения или сбросе
        if (force_reset or self._accum_size != (height, width) or
                self._last_media != media_name):
            self.reset_accumulator(width, height, media_name)

        if not gaze_points:
            return img_array

        t1 = time.perf_counter()
        print(f"    [heatmap] setup: {(t1 - t_start)*1000:.1f}ms, points: {len(gaze_points)}, size: {width}x{height}, scale: {scale_factor:.2f}")

        # Обновление накопителя
        if self.fade_duration > 0 and current_time is not None:
            # Режим затухания: нужен полный пересчёт весов
            self.apply_fade_weights(gaze_points, current_time)
        else:
            # Без затухания: инкрементально добавляем новые точки
            self.add_points_incremental(gaze_points)

        t2 = time.perf_counter()
        print(f"    [heatmap] accumulate: {(t2 - t1)*1000:.1f}ms")

        # Blur пересчитываем только если накопитель изменился
        if self._blur_dirty:
            heatmap = self._accum_buffer
            if heatmap.max() <= 0:
                return img_array

            heatmap_norm = heatmap / heatmap.max()

            # Быстрый blur через downscale
            h2, w2 = height // 2, width // 2
            if h2 > 0 and w2 > 0:
                small = cv2.resize(heatmap_norm, (w2, h2), interpolation=cv2.INTER_LINEAR)
                sigma_s = max(5, self.sigma // 2)
                # OpenCV автоматически вычислит оптимальный ksize
                blurred_small = cv2.GaussianBlur(small, (0, 0), sigmaX=sigma_s)
                blurred = cv2.resize(blurred_small, (width, height), interpolation=cv2.INTER_LINEAR)
            else:
                blurred = heatmap_norm

            if blurred.max() > 0:
                blurred = blurred / blurred.max()

            self._last_blur_result = blurred
            self._blur_dirty = False
            self._blend_dirty = True  # blur изменился — нужен пересчёт blend

        t3 = time.perf_counter()
        print(f"    [heatmap] blur: {(t3 - t2)*1000:.1f}ms")

        heatmap = self._last_blur_result
        if heatmap is None:
            return img_array

        # Blend пересчитываем только если blur изменился
        if self._blend_dirty:
            # Применение цветовой карты
            heatmap_8bit = (heatmap * 255).astype(np.uint8)
            heatmap_colored = cv2.applyColorMap(heatmap_8bit, self.colormap)

            # Создание маски - накладываем только там где интенсивность достаточна
            mask = heatmap > 0.05  # убирает фоновый шум после blur

            # Создание альфа-канала из интенсивности хитмапы
            alpha_normalized = heatmap * alpha  # [0, alpha]
            alpha_3ch = np.stack([alpha_normalized] * 3, axis=-1)

            # Векторизованное наложение: result = img * (1 - a) + heatmap * a
            result = (img_array.astype(np.float32) * (1 - alpha_3ch) +
                      heatmap_colored.astype(np.float32) * alpha_3ch).astype(np.uint8)

            # Там где маска False - оставляем оригинал (убирает фоновый шум)
            result[~mask] = img_array[~mask]

            self._last_blended_result = result
            self._blend_dirty = False

        t4 = time.perf_counter()
        print(f"    [heatmap] colormap+blend: {(t4 - t3)*1000:.1f}ms")

        return self._last_blended_result

    def set_sigma(self, sigma):
        """Изменение параметра размытия."""
        self.sigma = sigma

    def set_colormap(self, colormap):
        """Изменение цветовой карты."""
        self.colormap = colormap

    def set_fade_duration(self, duration):
        """Изменение времени затухания."""
        self.fade_duration = duration


class ScanpathVisualizer:
    """Класс для визуализации траекторий взгляда (саккад)."""

    def __init__(self, line_color=(0, 255, 0), fixation_color=(255, 0, 0),
                 line_thickness=2, show_arrows=True):
        """
        Инициализация визуализатора саккад.

        Args:
            line_color: цвет линий саккад (B, G, R)
            fixation_color: цвет точек фиксации (B, G, R)
            line_thickness: толщина линий
            show_arrows: показывать стрелки направления
        """
        self.line_color = line_color
        self.fixation_color = fixation_color
        self.line_thickness = line_thickness
        self.show_arrows = show_arrows

    def draw_scanpath(self, image, gaze_points, fixations=None, alpha=0.5):
        """
        Рисование траектории взгляда на изображении.

        Args:
            image: PIL.Image или numpy array
            gaze_points: list of tuples (x, y, time)
            fixations: list of dict с информацией о фиксациях (опционально)
            alpha: прозрачность наложения (0-1)

        Returns:
            numpy array с результатом
        """
        # Конвертация изображения
        if isinstance(image, Image.Image):
            img_array = np.array(image)
            # PIL использует RGB, конвертируем в BGR для OpenCV
            if len(img_array.shape) == 3 and img_array.shape[2] == 3:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
            elif len(img_array.shape) == 3 and img_array.shape[2] == 4:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
        else:
            img_array = image.copy()

        if len(img_array.shape) == 2:
            img_array = cv2.cvtColor(img_array, cv2.COLOR_GRAY2BGR)

        # Создание overlay для прозрачности
        overlay = img_array.copy()

        if len(gaze_points) < 2:
            return img_array

        # Рисование линий саккад
        for i in range(len(gaze_points) - 1):
            pt1 = (int(gaze_points[i][0]), int(gaze_points[i][1]))
            pt2 = (int(gaze_points[i+1][0]), int(gaze_points[i+1][1]))

            if self.show_arrows:
                cv2.arrowedLine(overlay, pt1, pt2, self.line_color,
                              self.line_thickness, tipLength=0.3)
            else:
                cv2.line(overlay, pt1, pt2, self.line_color, self.line_thickness)

        # Рисование точек фиксации
        if fixations:
            for fix in fixations:
                center = (int(fix['x']), int(fix['y']))
                radius = max(5, int(fix['duration'] * 10))  # размер пропорционален длительности
                cv2.circle(overlay, center, radius, self.fixation_color, -1)
                # Обводка
                cv2.circle(overlay, center, radius, (255, 255, 255), 2)

        # Смешивание с прозрачностью
        result = cv2.addWeighted(img_array, 1 - alpha, overlay, alpha, 0)

        return result


class FixationSaccadeVisualizer:
    """
    Визуализация фиксаций и саккад в стиле Gazepoint / Tobii.

    Отображает:
    • Полые кружки на месте фиксаций — радиус пропорционален длительности.
    • Счётчик миллисекунд внутри каждого кружка (тикает для текущей активной фиксации).
    • Линии-саккады, соединяющие центры последовательных фиксаций.

    Данные берутся из предварительно вычисленного DataFrame фиксаций
    (загружается через load_fixations_data из data_loader.py),
    а не вычисляются на лету по скорости взгляда.
    """

    def __init__(self,
                 fixation_color=(0, 220, 255),   # BGR: жёлто-оранжевый (завершённые)
                 active_color=(0, 80, 255),       # BGR: ярко-красный (активная)
                 saccade_color=(255, 200, 40),    # BGR: голубой (линии саккад)
                 max_display_size=750,
                 min_radius=12,
                 max_radius=90,
                 growth_rate=80.0,
                 line_thickness=2):
        """
        Args:
            fixation_color:  BGR-цвет завершённых кружков фиксаций
            active_color:    BGR-цвет активного (растущего) кружка
            saccade_color:   BGR-цвет линий саккад
            max_display_size: ограничение для downscale (пиксели по большей стороне)
            min_radius:      минимальный радиус кружка (пиксели)
            max_radius:      максимальный радиус кружка (пиксели)
            growth_rate:     скорость роста радиуса (пиксели/секунда)
                             при 80: 300ms → 24px, 600ms → 48px, 1125ms → 90px (cap)
            line_thickness:  толщина линий саккад (пиксели)
        """
        self.fixation_color = fixation_color
        self.active_color = active_color
        self.saccade_color = saccade_color
        self.max_display_size = max_display_size
        self.min_radius = min_radius
        self.max_radius = max_radius
        self.growth_rate = growth_rate
        self.line_thickness = line_thickness

    # ------------------------------------------------------------------
    # Вспомогательные методы
    # ------------------------------------------------------------------

    def _duration_to_radius(self, duration_s: float) -> int:
        """Конвертация длительности фиксации (сек) в радиус кружка (пикс)."""
        r = self.min_radius + duration_s * self.growth_rate
        return int(max(self.min_radius, min(self.max_radius, r)))

    @staticmethod
    def _draw_outlined_text(img, text, x, y, font, scale, thickness,
                            fg=(255, 255, 255), bg=(0, 0, 0)):
        """
        Рисует текст с тонкой тёмной обводкой для читаемости на любом фоне.
        Не использует непрозрачный прямоугольник — текст "висит" над изображением.
        """
        # Обводка: рисуем текст в bg-цвете со сдвигом в 8 направлениях
        for dx, dy in [(-1, -1), (-1, 0), (-1, 1),
                        (0, -1),           (0,  1),
                        (1, -1),  (1,  0), (1,  1)]:
            cv2.putText(img, text, (x + dx, y + dy),
                        font, scale, bg, thickness + 1, cv2.LINE_AA)
        # Основной текст поверх
        cv2.putText(img, text, (x, y),
                    font, scale, fg, thickness, cv2.LINE_AA)

    # ------------------------------------------------------------------
    # Главный метод рендеринга
    # ------------------------------------------------------------------

    def draw_gazepoint_style(self,
                              image,
                              fixations_df,
                              current_time: float,
                              img_width: int,
                              img_height: int,
                              media_name: str = None) -> np.ndarray:
        """
        Рисует фиксации и саккады в стиле Gazepoint на изображении.

        Поведение при воспроизведении:
            • Фиксация появляется, когда start_time <= current_time.
            • Пока фиксация продолжается (start_time <= t < end_time): кружок
              растёт, счётчик тикает от 0ms до текущего значения.
            • После завершения (t >= end_time): кружок фиксирован на
              финальном размере, счётчик показывает итоговую длительность.
            • Линии саккад соединяют центры уже начавшихся фиксаций.

        Args:
            image:          PIL.Image или numpy BGR array (оригинальный размер)
            fixations_df:   DataFrame фиксаций ТОЛЬКО для текущего изображения
                            (колонки: x, y, start_time, end_time, duration, fpog_id)
                            Передавай None или пустой DF — вернёт чистое изображение.
            current_time:   текущее время воспроизведения (секунды, глобальная шкала)
            img_width:      ширина оригинального изображения (для конвертации координат)
            img_height:     высота оригинального изображения
            media_name:     имя изображения (для совместимости API, не используется)

        Returns:
            numpy array BGR с нарисованными фиксациями и саккадами
        """
        # ---- 1. Конвертация изображения в BGR numpy array ----
        if isinstance(image, Image.Image):
            img_array = np.array(image)
            if img_array.ndim == 3 and img_array.shape[2] == 3:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
            elif img_array.ndim == 3 and img_array.shape[2] == 4:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
        else:
            img_array = image.copy()

        if img_array.ndim == 2:
            img_array = cv2.cvtColor(img_array, cv2.COLOR_GRAY2BGR)

        # ---- 2. Downscale для оптимизации ----
        orig_h, orig_w = img_array.shape[:2]
        scale = 1.0
        max_dim = max(orig_w, orig_h)
        if max_dim > self.max_display_size:
            scale = self.max_display_size / max_dim
            img_array = cv2.resize(img_array,
                                   (int(orig_w * scale), int(orig_h * scale)),
                                   interpolation=cv2.INTER_AREA)

        disp_h, disp_w = img_array.shape[:2]

        # ---- 3. Проверка данных ----
        if fixations_df is None or len(fixations_df) == 0:
            return img_array

        # Оставляем только фиксации, которые уже начались
        visible = fixations_df[fixations_df['start_time'] <= current_time].copy()
        if len(visible) == 0:
            return img_array

        # Сортируем по времени начала (обычно уже отсортировано)
        visible = visible.sort_values('start_time').reset_index(drop=True)

        # ---- 4. Пиксельные координаты центров (в масштабе отображения) ----
        # Нормализованные x,y (0-1) → пиксели отображаемого изображения
        px = (visible['x'].values * disp_w).astype(int).clip(0, disp_w - 1)
        py = (visible['y'].values * disp_h).astype(int).clip(0, disp_h - 1)
        centers = list(zip(px, py))

        # ---- 5. Рисуем линии саккад (под кружками) ----
        for i in range(len(centers) - 1):
            pt1 = centers[i]
            pt2 = centers[i + 1]
            cv2.line(img_array, pt1, pt2, self.saccade_color, self.line_thickness, cv2.LINE_AA)

        # ---- 6. Рисуем кружки фиксаций ----
        font = cv2.FONT_HERSHEY_SIMPLEX

        for i, (_, fix) in enumerate(visible.iterrows()):
            cx, cy = centers[i]
            is_active = (fix['start_time'] <= current_time < fix['end_time'])

            # Прошедшая длительность: для активной — сколько прошло с начала,
            # для завершённой — итоговая длительность из данных
            if is_active:
                elapsed = current_time - fix['start_time']
                color = self.active_color
                text_color = (0, 255, 255)   # Ярко-жёлтый для активной
                ring_thickness = self.line_thickness + 1  # Активная чуть толще
            else:
                elapsed = fix['duration']
                color = self.fixation_color
                text_color = (255, 255, 255)  # Белый для завершённых
                ring_thickness = self.line_thickness

            radius = self._duration_to_radius(elapsed)

            # Полый кружок (hollow) — внутри прозрачное изображение
            cv2.circle(img_array, (cx, cy), radius,
                       color, ring_thickness, cv2.LINE_AA)

            # Маленькая точка в центре (маркер позиции взгляда)
            cv2.circle(img_array, (cx, cy), 3, color, -1, cv2.LINE_AA)

            # Счётчик ms: центрируется внутри кружка
            ms = int(elapsed * 1000)
            text = f"{ms}"

            # Масштаб шрифта зависит от размера кружка
            font_scale = max(0.35, min(0.7, radius / 65.0))
            # Толщина текста зависит от line_thickness
            font_thickness = max(1, self.line_thickness)

            (tw, th), _ = cv2.getTextSize(text, font, font_scale, font_thickness)
            tx = cx - tw // 2
            ty = cy + th // 2

            self._draw_outlined_text(
                img_array, text, tx, ty,
                font, font_scale, font_thickness,
                fg=text_color, bg=(0, 0, 0)
            )

        return img_array

    # ------------------------------------------------------------------
    # Совместимость со старым API (вызывается из player_gui)
    # ------------------------------------------------------------------

    def draw_fixations_saccades(self, image, gaze_points, current_time,
                                  media_name=None, force_reset=False):
        """
        Устаревший метод — работает как обёртка над draw_gazepoint_style
        без данных фиксаций (только сырые точки взгляда).

        Если есть fixations_df — используй draw_gazepoint_style напрямую.
        Этот метод оставлен для обратной совместимости и работает
        в режиме «нет данных фиксаций» (возвращает исходное изображение).

        Рекомендуется передавать fixations_df через PlayerWindow.
        """
        # Конвертация
        if isinstance(image, Image.Image):
            img_array = np.array(image)
            if img_array.ndim == 3 and img_array.shape[2] == 3:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
            elif img_array.ndim == 3 and img_array.shape[2] == 4:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
        else:
            img_array = image.copy()

        # Downscale
        orig_h, orig_w = img_array.shape[:2]
        max_dim = max(orig_w, orig_h)
        if max_dim > self.max_display_size:
            scale = self.max_display_size / max_dim
            img_array = cv2.resize(img_array,
                                   (int(orig_w * scale), int(orig_h * scale)),
                                   interpolation=cv2.INTER_AREA)

        # Без DataFrame фиксаций — рисуем только точки взгляда как fallback
        if gaze_points and len(gaze_points) >= 2:
            disp_h, disp_w = img_array.shape[:2]
            orig_scale = disp_w / orig_w if orig_w else 1.0
            for i in range(len(gaze_points) - 1):
                x1, y1, _ = gaze_points[i]
                x2, y2, _ = gaze_points[i + 1]
                pt1 = (int(x1 * orig_scale), int(y1 * orig_scale))
                pt2 = (int(x2 * orig_scale), int(y2 * orig_scale))
                cv2.line(img_array, pt1, pt2, self.saccade_color, 1, cv2.LINE_AA)

        return img_array


class FocusMapVisualizer:
    """Класс для визуализации области внимания (затемнение всего кроме зоны взгляда)."""

    def __init__(self, sigma=80, fade_duration=10.0, darken_alpha=0.5, max_display_size=750):
        """
        Инициализация визуализатора Focus Map.

        Args:
            sigma: параметр размытия для зоны внимания
            fade_duration: время затухания следа в секундах
            darken_alpha: степень затемнения фона (0-1, где 1 = полностью чёрный)
            max_display_size: максимальный размер по большей стороне (для оптимизации)
        """
        self.sigma = sigma
        self.fade_duration = fade_duration
        self.darken_alpha = darken_alpha
        self.max_display_size = max_display_size

        # Инкрементальный накопитель
        self._accum_buffer = None
        self._accum_size = None
        self._last_point_index = 0
        self._last_media = None
        self._last_blur_result = None
        self._blur_dirty = True
        self._last_blended_result = None
        self._blend_dirty = True

    def reset_accumulator(self, width, height, media_name=None):
        """Сброс накопителя при смене изображения."""
        self._accum_buffer = np.zeros((height, width), dtype=np.float32)
        self._accum_size = (height, width)
        self._last_point_index = 0
        self._last_media = media_name
        self._last_blur_result = None
        self._blur_dirty = True
        self._last_blended_result = None
        self._blend_dirty = True

    def add_points_incremental(self, gaze_points):
        """Добавляет только новые точки."""
        new_points = gaze_points[self._last_point_index:]
        if not new_points:
            return False

        h, w = self._accum_size
        for x, y, t in new_points:
            if 0 <= x < w and 0 <= y < h:
                cv2.circle(self._accum_buffer, (int(x), int(y)), radius=5, color=1.0, thickness=-1)

        self._last_point_index = len(gaze_points)
        self._blur_dirty = True
        self._blend_dirty = True
        return True

    def apply_fade_weights(self, gaze_points, current_time):
        """Пересчитывает веса с учётом затухания."""
        if self.fade_duration <= 0 or self._accum_size is None:
            return
        h, w = self._accum_size
        self._accum_buffer[:] = 0
        for x, y, t in gaze_points:
            if 0 <= x < w and 0 <= y < h:
                time_diff = current_time - t
                if 0 <= time_diff <= self.fade_duration:
                    weight = 1.0 - (time_diff / self.fade_duration)
                    cv2.circle(self._accum_buffer, (int(x), int(y)), radius=5,
                               color=float(weight), thickness=-1)
        self._last_point_index = len(gaze_points)
        self._blur_dirty = True
        self._blend_dirty = True

    def create_focus_map(self, image, gaze_points, current_time=None,
                        media_name=None, force_reset=False):
        """
        Создание Focus Map - затемнение всего кроме зоны взгляда.

        Args:
            image: PIL.Image или numpy array
            gaze_points: list of tuples (x, y, time)
            current_time: текущее время для расчета затухания
            media_name: имя текущего изображения
            force_reset: принудительный сброс накопителя

        Returns:
            numpy array с результатом (BGR)
        """
        import time
        t_start = time.perf_counter()

        # Конвертация изображения
        if isinstance(image, Image.Image):
            img_array = np.array(image)
            if len(img_array.shape) == 3 and img_array.shape[2] == 3:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
            elif len(img_array.shape) == 3 and img_array.shape[2] == 4:
                img_array = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
        else:
            img_array = image.copy()

        if len(img_array.shape) == 2:
            img_array = cv2.cvtColor(img_array, cv2.COLOR_GRAY2BGR)

        original_height, original_width = img_array.shape[:2]

        # Downscale для оптимизации, если изображение слишком большое
        scale_factor = 1.0
        max_dim = max(original_width, original_height)
        if max_dim > self.max_display_size:
            scale_factor = self.max_display_size / max_dim
            new_width = int(original_width * scale_factor)
            new_height = int(original_height * scale_factor)
            img_array = cv2.resize(img_array, (new_width, new_height), interpolation=cv2.INTER_AREA)
            # Масштабируем координаты точек
            gaze_points = [(int(x * scale_factor), int(y * scale_factor), t)
                          for x, y, t in gaze_points]

        height, width = img_array.shape[:2]

        # Инициализация накопителя
        if (force_reset or self._accum_size != (height, width) or
                self._last_media != media_name):
            self.reset_accumulator(width, height, media_name)

        if not gaze_points:
            # Если нет точек - затемняем всё изображение
            darkened = (img_array.astype(np.float32) * (1 - self.darken_alpha)).astype(np.uint8)
            return darkened

        # Обновление накопителя
        if self.fade_duration > 0 and current_time is not None:
            self.apply_fade_weights(gaze_points, current_time)
        else:
            self.add_points_incremental(gaze_points)

        # Blur пересчитываем только если накопитель изменился
        if self._blur_dirty:
            attention_map = self._accum_buffer
            if attention_map.max() > 0:
                attention_map = attention_map / attention_map.max()

                # Сильное размытие для плавной зоны внимания
                blurred = cv2.GaussianBlur(attention_map, (0, 0), sigmaX=self.sigma)

                if blurred.max() > 0:
                    blurred = blurred / blurred.max()

                self._last_blur_result = blurred
            else:
                self._last_blur_result = np.zeros((height, width), dtype=np.float32)

            self._blur_dirty = False

        # Blend пересчитываем только если blur изменился
        if self._blend_dirty:
            attention_map = self._last_blur_result

            # Создаём маску затемнения (инвертированная карта внимания)
            # Где внимание = 1 (смотрели) -> затемнение = 0 (не затемнять)
            # Где внимание = 0 (не смотрели) -> затемнение = darken_alpha (затемнить)
            darken_mask = (1.0 - attention_map) * self.darken_alpha
            darken_mask_3ch = np.stack([darken_mask] * 3, axis=-1)

            # Применяем затемнение
            result = (img_array.astype(np.float32) * (1 - darken_mask_3ch)).astype(np.uint8)

            self._last_blended_result = result
            self._blend_dirty = False

        return self._last_blended_result


class GSRPlotter(QWidget):
    """Класс для построения графиков GSR с использованием PyQtGraph."""

    def __init__(self, width=800, height=300):
        """
        Инициализация плоттера GSR.

        Args:
            width: ширина виджета в пикселях
            height: высота виджета в пикселях
        """
        super().__init__()

        self.width = width
        self.height = height

        # Режим baseline: 'full', 'before_exp', 'experiment', 'sliding'
        self.baseline_mode = 'sliding'
        self.sliding_window = 60  # секунды для режима 'sliding'
        self.plot_with_baseline = True  # Включать ли baseline в масштаб

        # Настройка PyQtGraph
        pg.setConfigOptions(antialias=True, background='w', foreground='k')

        # Создание layout и PlotWidget
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        # Создание графика
        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setMinimumSize(width, height)
        layout.addWidget(self.plot_widget)

        # Настройка осей
        self.plot_widget.setLabel('left', 'GSR (μS)')
        self.plot_widget.setLabel('bottom', 'Time from experiment start (s)')
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)

        # Создание persistent кривых для переиспользования
        self.gsr_curve = self.plot_widget.plot(pen=pg.mkPen('b', width=2), name='GSR (30 Hz)')
        self.mean_line = self.plot_widget.plot(pen=pg.mkPen('g', width=3, style=pg.QtCore.Qt.DotLine), name='BASELINE')
        self.current_marker = self.plot_widget.plot(pen=pg.mkPen('r', width=2, style=pg.QtCore.Qt.DashLine), name='Current time')

        # Текстовая метка для baseline
        self.baseline_text = pg.TextItem(text='BASELINE', color='g', anchor=(0, 1))
        self.baseline_text.setFont(pg.QtGui.QFont('Arial', 10, pg.QtGui.QFont.Bold))
        self.plot_widget.addItem(self.baseline_text)

        # Легенда
        self.plot_widget.addLegend(offset=(10, 10))

    def set_baseline_mode(self, mode, window=60):
        """
        Установка режима расчёта baseline.

        Args:
            mode: 'full', 'before_exp', 'experiment', 'sliding'
            window: размер окна в секундах для режима 'sliding'
        """
        self.baseline_mode = mode
        self.sliding_window = window

    def set_plot_with_baseline(self, enabled):
        """
        Включить/выключить учёт baseline при масштабировании.

        Args:
            enabled: True - включать baseline в масштаб, False - обрезать по сигналу GSR
        """
        self.plot_with_baseline = enabled

    def update_plot(self, gsr_data, current_time, baseline_mean=None, gsr_processor=None):
        """
        Обновление графика GSR в режиме "бегущей дорожки".
        Текущий момент всегда в центре, сигнал движется справа налево.

        Args:
            gsr_data: dict с ключами times, signal, current_time
            current_time: текущее время (абсолютное от начала эксперимента)
            baseline_mean: среднее значение baseline (для отображения, используется только в режиме 'sliding')
            gsr_processor: GSRProcessor для вычисления статических baseline
        """
        times = gsr_data['times']
        signal = gsr_data['signal']

        # Обновление основной кривой GSR
        self.gsr_curve.setData(times, signal)

        # Вычисление baseline в зависимости от режима
        baseline_value = None
        baseline_label = ""

        if self.baseline_mode == 'full' and gsr_processor:
            # Режим 1: mean по всему timeline
            stats = gsr_processor.get_statistics()
            baseline_value = stats['full']['mean']
            baseline_label = "BASELINE (Full)"
        elif self.baseline_mode == 'before_exp' and gsr_processor:
            # Режим 2: mean от 0 до Before Exp
            stats = gsr_processor.get_statistics()
            baseline_value = stats['before_exp']['mean']
            baseline_label = f"BASELINE (Before Exp {int(stats['before_exp']['duration'])}s)"
        elif self.baseline_mode == 'experiment' and gsr_processor:
            # Режим 3: mean от Before Exp до конца эксперимента
            stats = gsr_processor.get_statistics()
            baseline_value = stats['experiment']['mean']
            baseline_label = "BASELINE (Experiment)"
        elif self.baseline_mode == 'sliding':
            # Режим 4: скользящее окно
            if gsr_processor:
                # Вычисляем скользящее среднее с учётом текущего окна
                baseline_value = gsr_processor.get_sliding_mean(current_time, window=self.sliding_window)
            elif baseline_mean is not None:
                # Fallback: используем переданное значение (если processor недоступен)
                baseline_value = baseline_mean
            baseline_label = f"BASELINE (Sliding {self.sliding_window}s)"

        # Обновление линии baseline (горизонтальная)
        if baseline_value is not None:
            y_mean = [baseline_value, baseline_value]
            x_mean = [times[0], times[-1]]
            self.mean_line.setData(x_mean, y_mean)

            # Обновление текстовой метки
            if len(signal) > 0:
                # Позиционируем текст в левом верхнем углу графика
                x_pos = times[0] + (times[-1] - times[0]) * 0.02
                y_max = np.max(signal)
                y_min = np.min(signal)
                y_range = y_max - y_min
                y_pos = baseline_value + y_range * 0.05
                self.baseline_text.setPos(x_pos, y_pos)
                self.baseline_text.setText(baseline_label)
        else:
            self.mean_line.setData([], [])
            self.baseline_text.setText("")

        # Обновление маркера текущего времени (вертикальная линия)
        # Красная линия должна быть всегда во всю высоту графика
        if len(signal) > 0:
            y_min = np.min(signal)
            y_max = np.max(signal)

            # Если включен режим "Plot with BASELINE" и baseline существует - включаем его в расчёт высоты
            if self.plot_with_baseline and baseline_value is not None:
                y_min = min(y_min, baseline_value)
                y_max = max(y_max, baseline_value)

            y_range = y_max - y_min
            y_margin = y_range * 0.1 if y_range > 0 else 1

            # Красная линия от нижней до верхней границы графика (с учётом margin)
            self.current_marker.setData([current_time, current_time],
                                       [y_min - y_margin, y_max + y_margin])
        else:
            self.current_marker.setData([], [])

        # Установка пределов осей
        self.plot_widget.setXRange(times[0], times[-1], padding=0)
        if len(signal) > 0:
            y_min = np.min(signal)
            y_max = np.max(signal)

            # Если включен режим "Plot with BASELINE" и baseline существует - включаем его в масштаб
            if self.plot_with_baseline and baseline_value is not None:
                y_min = min(y_min, baseline_value)
                y_max = max(y_max, baseline_value)

            y_range = y_max - y_min
            y_margin = y_range * 0.1 if y_range > 0 else 1
            self.plot_widget.setYRange(y_min - y_margin, y_max + y_margin, padding=0)

        # Обновление заголовка
        self.plot_widget.setTitle('Galvanic Skin Response',
                                 size='12pt', bold=True)



def combine_visualizations(eyetracking_vis, gsr_plot, layout='horizontal'):
    """
    Объединение визуализаций айтрекинга и GSR в одно изображение.

    Args:
        eyetracking_vis: numpy array с визуализацией айтрекинга
        gsr_plot: numpy array с графиком GSR
        layout: 'horizontal' или 'vertical'

    Returns:
        numpy array с объединенным изображением
    """
    if layout == 'horizontal':
        # Изменение размера GSR графика по высоте айтрекинга
        target_height = eyetracking_vis.shape[0]
        aspect_ratio = gsr_plot.shape[1] / gsr_plot.shape[0]
        target_width = int(target_height * aspect_ratio)
        gsr_resized = cv2.resize(gsr_plot, (target_width, target_height))

        # Объединение по горизонтали
        combined = np.hstack([eyetracking_vis, gsr_resized])

    else:  # vertical
        # Изменение размера GSR графика по ширине айтрекинга
        target_width = eyetracking_vis.shape[1]
        aspect_ratio = gsr_plot.shape[0] / gsr_plot.shape[1]
        target_height = int(target_width * aspect_ratio)
        gsr_resized = cv2.resize(gsr_plot, (target_width, target_height))

        # Объединение по вертикали
        combined = np.vstack([eyetracking_vis, gsr_resized])

    return combined


if __name__ == '__main__':
    # Тестирование модуля
    from PyQt5.QtWidgets import QApplication
    import sys

    print("Тестирование визуализаторов...")

    # Создание тестового изображения
    test_image = np.ones((600, 800, 3), dtype=np.uint8) * 255

    # Тестовые точки взгляда с временными метками
    test_points = [(400 + int(50*np.cos(i*0.1)), 300 + int(50*np.sin(i*0.1)), i*0.1)
                   for i in range(100)]

    # Тест хитмапы с затуханием
    heatmap_vis = HeatmapVisualizer(sigma=50, fade_duration=5.0)
    heatmap_result = heatmap_vis.create_heatmap(test_image, test_points, alpha=0.5, current_time=10.0)
    print(f"Хитмапа создана: {heatmap_result.shape}")

    # Тест саккад
    scanpath_vis = ScanpathVisualizer()
    scanpath_result = scanpath_vis.draw_scanpath(test_image, test_points, alpha=0.5)
    print(f"Саккады созданы: {scanpath_result.shape}")

    # Тест GSR графика с PyQtGraph
    app = QApplication(sys.argv)
    gsr_plotter = GSRPlotter()
    test_times = np.linspace(0, 10, 1000)
    test_signal = np.sin(test_times) + np.random.normal(0, 0.1, 1000)
    gsr_data = {'times': test_times, 'signal': test_signal, 'current_time': 5.0}
    gsr_plotter.update_plot(gsr_data, 5.0, baseline_mean=0.0)
    gsr_plotter.show()
    print(f"GSR график создан (PyQtGraph widget)")

    print("\nВсе визуализаторы работают корректно!")
