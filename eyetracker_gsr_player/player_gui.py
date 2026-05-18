"""
GUI интерфейс плеера визуализации айтрекинга и GSR.
"""

import sys
import time
from pathlib import Path
import numpy as np
import cv2
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QSlider, QLabel, QComboBox,
                             QFileDialog, QMessageBox, QGroupBox, QRadioButton,
                             QSpinBox, QProgressBar, QProgressDialog, QApplication,
                             QSizePolicy, QCheckBox, QDoubleSpinBox, QDialog)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QSize
from PyQt5.QtGui import QImage, QPixmap, QPainter
from PIL import Image

from visualizer import HeatmapVisualizer, ScanpathVisualizer, GSRPlotter, FocusMapVisualizer, FixationSaccadeVisualizer
import pyqtgraph as pg


class AspectRatioWidget(QWidget):
    """
    Виджет для отображения изображения без чёрных полей.

    Всегда заполняет всю доступную область, сохраняя пропорции оригинала.
    При изменении размера окна (оконный / полноэкранный режим) автоматически
    пересчитывает и перерисовывает изображение без повторного рендера хитмапы.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._aspect_ratio: float = 16 / 9   # запасной AR до первого кадра

        # Виджет растягивается в обе стороны, не задаёт минимальный размер сам
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 240)
        # Прозрачный фон — виджет не рисует ничего кроме изображения
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

    # ------------------------------------------------------------------
    # Публичный API
    # ------------------------------------------------------------------

    def set_pixmap(self, pixmap: QPixmap) -> None:
        """Обновить изображение. Вызывается из update_display()."""
        self._pixmap = pixmap
        if pixmap and not pixmap.isNull() and pixmap.height() > 0:
            self._aspect_ratio = pixmap.width() / pixmap.height()
        self.update()   # вызовет paintEvent в ближайший paint-цикл

    # ------------------------------------------------------------------
    # Qt overrides
    # ------------------------------------------------------------------

    def hasHeightForWidth(self) -> bool:
        """
        Сообщаем layout-движку, что высота определяется шириной.
        QVBoxLayout учитывает это при распределении пространства.
        """
        return True

    def heightForWidth(self, width: int) -> int:
        """Предпочтительная высота для заданной ширины (сохраняет AR)."""
        return max(1, int(width / self._aspect_ratio))

    def sizeHint(self) -> QSize:
        w = self.width() if self.width() > 0 else 640
        return QSize(w, self.heightForWidth(w))

    def paintEvent(self, event) -> None:
        """
        Рисует pixmap, масштабируя его так, чтобы полностью заполнить виджет
        с сохранением пропорций и без чёрных / серых полос.
        """
        painter = QPainter(self)

        if self._pixmap is None or self._pixmap.isNull():
            # Нет кадра — просто закрасим фон цветом окна
            painter.fillRect(self.rect(), self.palette().window())
            painter.end()
            return

        # Масштабируем pixmap под текущий размер виджета, сохраняя AR
        target = self._pixmap.scaled(
            self.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )

        # Центрируем — оставшиеся полоски (если AR не совпадает с виджетом)
        # закрашиваем цветом окна, а не тёмным hardcoded-цветом
        painter.fillRect(self.rect(), self.palette().window())
        x = (self.width()  - target.width())  // 2
        y = (self.height() - target.height()) // 2
        painter.drawPixmap(x, y, target)
        painter.end()


class FrameCache:
    """Кеш пре-рендеренных кадров в RAM."""

    def __init__(self):
        self.frames = {}       # {time_key: numpy_array}
        self.fps = 30
        self.dt = 1.0 / 30    # шаг между кадрами
        self.is_ready = False
        self.total_frames = 0

    def time_to_key(self, t):
        """Округляет время до ближайшего кадра."""
        return round(t / self.dt) * self.dt

    def get_frame(self, t):
        key = self.time_to_key(t)
        return self.frames.get(key, None)

    def store_frame(self, t, frame):
        key = self.time_to_key(t)
        self.frames[key] = frame

    def memory_mb(self):
        """Примерный объём занятой памяти в MB."""
        if not self.frames:
            return 0
        sample = next(iter(self.frames.values()))
        return len(self.frames) * sample.nbytes / 1024 / 1024


class PlayerWindow(QMainWindow):
    """Главное окно плеера."""

    def __init__(self, synchronizer, images, image_scales=None, fixations_df=None):
        """
        Инициализация окна плеера.

        Args:
            synchronizer: экземпляр DataSynchronizer
            images: dict с изображениями {media_name: PIL.Image}
            image_scales: dict с индивидуальными scale для каждого изображения {media_name: scale}
            fixations_df: DataFrame с pre-computed фиксациями из Gazepoint CSV
        """
        super().__init__()

        self.synchronizer = synchronizer
        self.images = images
        self.image_scales = image_scales if image_scales else {}
        self.fixations_df = fixations_df

        # Визуализаторы
        self.heatmap_vis = HeatmapVisualizer(sigma=20, max_display_size=750)
        self.scanpath_vis = ScanpathVisualizer()
        self.focus_map_vis = FocusMapVisualizer(sigma=50, fade_duration=10.0, darken_alpha=0.7, max_display_size=750)
        self.fixations_saccades_vis = FixationSaccadeVisualizer(
            fixation_color=(0, 220, 255),   # жёлто-оранжевый (завершённые)
            active_color=(0, 80, 255),      # ярко-красный (активная)
            saccade_color=(255, 200, 40),   # голубой (линии)
            max_display_size=750,
            min_radius=12,
            max_radius=90,
            growth_rate=80.0
        )
        self.gsr_plotter = GSRPlotter(width=600, height=400)

        # Состояние плеера
        self.current_time = 0.0  # Начинаем с 0 (начало эксперимента)
        self.is_playing = False
        self.playback_speed = 1.0
        self.visualization_mode = 'heatmap'  # 'heatmap' или 'scanpath'
        self._prev_media = None  # Для отслеживания смены изображения
        self.fade_window = 10.0  # Окно затухания для айтрекинга (секунды)

        # Индивидуальные значения прозрачности для каждого режима (0.0-1.0)
        self.alpha_values = {
            'heatmap': 0.5,
            'scanpath': 2,  # толщина линий (пиксели)
            'focus_map': 0.7,  # darken_alpha
            'fixations_saccades': 2  # толщина линий (пиксели)
        }

        # Цвет линий для Scanpath (BGR)
        self.scanpath_colors = {
            'Green': (0, 255, 0),
            'Red': (0, 0, 255),
            'Blue': (255, 0, 0),
            'Yellow': (0, 255, 255),
            'Cyan': (255, 255, 0),
            'Magenta': (255, 0, 255),
            'White': (255, 255, 255)
        }
        self.scanpath_color_name = 'Green'  # По умолчанию

        # Кэш для upscaled хитмапы
        self._cached_upscaled_overlay = None
        self._cached_overlay_media = None

        # FPS замер
        self._frame_times = []

        # Таймер для воспроизведения
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer_interval = 1  # Минимальный интервал для максимальной частоты
        self._last_frame_real_time = None  # Для адаптивного таймера

        # Временная информация
        timeline_info = synchronizer.get_timeline_info()
        self.start_time = timeline_info['start_time']
        self.end_time = timeline_info['end_time']
        self.duration = timeline_info['duration']

        self.init_ui()
        self.update_display()

    def resizeEvent(self, event):
        """
        При изменении размера окна (включая переход в полноэкранный режим)
        AspectRatioWidget сам вызовет paintEvent и перерисует изображение
        с новыми пропорциями — повторный рендер хитмапы не нужен.
        """
        super().resizeEvent(event)
        self.eyetracking_label.update()

    def prerender_all_frames(self):
        """
        Пре-рендерит все кадры хитмапы в RAM.
        Вызывается один раз при запуске или по кнопке.
        """
        fps = 30
        dt = 1.0 / fps
        total = int(self.duration * fps)

        # Диалог прогресса
        dlg = QProgressDialog("Pre-rendering frames...", "Cancel", 0, total, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.show()

        self.frame_cache = FrameCache()

        # Временный визуализатор с отключённым fade для скорости пре-рендера
        heatmap_vis = HeatmapVisualizer(sigma=self.heatmap_vis.sigma, fade_duration=0)
        prev_media = None

        for i in range(total):
            if dlg.wasCanceled():
                self.frame_cache = None
                return False

            t = i * dt
            data = self.synchronizer.get_data_at_time(t)
            media = data['current_media']

            if media and media in self.images:
                image = self.images[media]
                w, h = image.size
                gaze_points = self.synchronizer.et_processor.get_gaze_points_for_media(
                    media, w, h, up_to_time=t, valid_only=True
                )
                frame = heatmap_vis.create_heatmap(
                    image, gaze_points, alpha=0.5,
                    media_name=media,
                    force_reset=(media != prev_media)
                )
                self.frame_cache.store_frame(t, frame)
                prev_media = media

            if i % 10 == 0:
                dlg.setValue(i)
                # Позволяем GUI обновиться
                QApplication.processEvents()

        dlg.close()
        self.frame_cache.is_ready = True
        self.frame_cache.total_frames = total
        mem = self.frame_cache.memory_mb()
        print(f"Pre-render complete: {total} frames, {mem:.0f} MB RAM used")
        QMessageBox.information(self, "Pre-render Complete",
                                f"Rendered {total} frames\nRAM used: {mem:.0f} MB")
        return True

    def init_ui(self):
        """Инициализация интерфейса."""
        self.setWindowTitle('Eye Tracking & GSR Player')
        self.setGeometry(100, 100, 1400, 800)

        # Центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Главный layout
        main_layout = QVBoxLayout()
        central_widget.setLayout(main_layout)

        # Верхняя панель управления
        main_layout.addLayout(self.create_top_controls())

        # Область визуализации
        main_layout.addLayout(self.create_visualization_area())

        # Нижняя панель (timeline и настройки)
        main_layout.addLayout(self.create_bottom_controls())

    def show_file_chooser_dialog(self):
        """Показать диалог выбора файлов."""
        dialog = FileChooserDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            # Получаем пути из диалога
            paths = dialog.get_paths()
            # Сохраняем в конфиг
            self.save_config(paths)
            # Перезапускаем приложение
            self.run_analysis_with_paths(paths)

    def save_config(self, paths):
        """Сохранить пути в конфиг файл."""
        config_file = Path(__file__).parent / 'config.txt'
        with open(config_file, 'w', encoding='utf-8') as f:
            f.write(f"eyetracking={paths['eyetracking']}\n")
            f.write(f"fixations={paths['fixations']}\n")
            f.write(f"gsr={paths['gsr']}\n")
            f.write(f"photos={paths['photos']}\n")

    @staticmethod
    def load_config():
        """Загрузить пути из конфиг файла."""
        config_file = Path(__file__).parent / 'config.txt'
        if not config_file.exists():
            return None

        paths = {}
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if '=' in line:
                        key, value = line.split('=', 1)
                        paths[key] = value

            # Проверяем что все пути заполнены
            required = ['eyetracking', 'fixations', 'gsr', 'photos']
            if all(key in paths and paths[key] for key in required):
                return paths
        except Exception as e:
            print(f"Error loading config: {e}")

        return None

    def run_analysis_with_paths(self, paths):
        """Перезапуск приложения с указанными путями."""
        import sys
        import subprocess

        # Формируем команду для перезапуска
        python_exe = sys.executable
        main_script = str(Path(__file__).parent / 'main.py')

        cmd = [
            python_exe,
            main_script,
            '--eyetracking', paths['eyetracking'],
            '--fixations', paths['fixations'],
            '--gsr', paths['gsr'],
            '--photos', paths['photos']
        ]

        # Закрываем текущее окно
        self.close()

        # Запускаем новый процесс
        subprocess.Popen(cmd)

        # Завершаем текущий процесс
        QApplication.quit()

    def create_top_controls(self):
        """Создание панели с путями к файлам."""
        from pathlib import Path
        from PyQt5.QtWidgets import QLineEdit, QGridLayout

        layout = QVBoxLayout()

        # Группа для путей
        paths_group = QGroupBox("Data Paths")
        paths_layout = QGridLayout()

        # Получаем базовый путь
        base_path = Path(__file__).parent.parent

        # Eye tracking file
        paths_layout.addWidget(QLabel("Eye Tracking CSV:"), 0, 0)
        self.eyetracking_path_edit = QLineEdit()
        self.eyetracking_path_edit.setText(str(base_path / 'User 2_all_gaze.csv'))
        paths_layout.addWidget(self.eyetracking_path_edit, 0, 1)
        browse_et_btn = QPushButton("Browse...")
        browse_et_btn.clicked.connect(lambda: self.browse_file(self.eyetracking_path_edit, "CSV Files (*.csv)"))
        paths_layout.addWidget(browse_et_btn, 0, 2)

        # Fixations file
        paths_layout.addWidget(QLabel("Fixations CSV:"), 1, 0)
        self.fixations_path_edit = QLineEdit()
        self.fixations_path_edit.setText(str(base_path / 'User 2_fixations.csv'))
        paths_layout.addWidget(self.fixations_path_edit, 1, 1)
        browse_fix_btn = QPushButton("Browse...")
        browse_fix_btn.clicked.connect(lambda: self.browse_file(self.fixations_path_edit, "CSV Files (*.csv)"))
        paths_layout.addWidget(browse_fix_btn, 1, 2)

        # GSR file
        paths_layout.addWidget(QLabel("GSR .vhdr:"), 2, 0)
        self.gsr_path_edit = QLineEdit()
        self.gsr_path_edit.setText(str(base_path / 'gsr' / 'NeoRec_2026-05-12_17-45-08.vhdr'))
        paths_layout.addWidget(self.gsr_path_edit, 2, 1)
        browse_gsr_btn = QPushButton("Browse...")
        browse_gsr_btn.clicked.connect(lambda: self.browse_file(self.gsr_path_edit, "VHDR Files (*.vhdr)"))
        paths_layout.addWidget(browse_gsr_btn, 2, 2)

        # Photos directory
        paths_layout.addWidget(QLabel("Photos Directory:"), 3, 0)
        self.photos_path_edit = QLineEdit()
        self.photos_path_edit.setText(str(base_path / 'photos'))
        paths_layout.addWidget(self.photos_path_edit, 3, 1)
        browse_photos_btn = QPushButton("Browse...")
        browse_photos_btn.clicked.connect(lambda: self.browse_directory(self.photos_path_edit))
        paths_layout.addWidget(browse_photos_btn, 3, 2)

        # RUN ANALYSIS button
        run_btn = QPushButton("RUN ANALYSIS")
        run_btn.setStyleSheet("font-weight: bold; padding: 10px; background-color: #4CAF50; color: white;")
        run_btn.clicked.connect(self.run_analysis)
        paths_layout.addWidget(run_btn, 4, 1)

        paths_group.setLayout(paths_layout)
        layout.addWidget(paths_group)

        return layout

    def create_top_controls(self):
        """Создание верхней панели управления."""
        layout = QHBoxLayout()

        # Кнопка выбора файлов
        choose_files_button = QPushButton('📁 CHOOSE FILES')
        choose_files_button.setStyleSheet("font-weight: bold; padding: 5px 10px;")
        choose_files_button.clicked.connect(self.show_file_chooser_dialog)
        layout.addWidget(choose_files_button)

        layout.addSpacing(20)

        # Кнопки воспроизведения
        self.play_button = QPushButton('▶ Play')
        self.play_button.clicked.connect(self.toggle_play)
        layout.addWidget(self.play_button)

        self.stop_button = QPushButton('⏹ Stop')
        self.stop_button.clicked.connect(self.stop)
        layout.addWidget(self.stop_button)

        layout.addSpacing(20)

        # Кнопка пре-рендеринга
        self.prerender_button = QPushButton('⚡ Pre-render')
        self.prerender_button.setToolTip('Pre-render all frames to RAM for smooth playback')
        self.prerender_button.clicked.connect(self.prerender_all_frames)
        layout.addWidget(self.prerender_button)

        layout.addSpacing(20)

        # Режим визуализации
        viz_group = QGroupBox("Visualization Mode")
        viz_layout = QHBoxLayout()

        self.heatmap_radio = QRadioButton("Heatmap")
        self.heatmap_radio.setChecked(True)
        self.heatmap_radio.toggled.connect(lambda: self.set_visualization_mode('heatmap'))
        viz_layout.addWidget(self.heatmap_radio)

        self.scanpath_radio = QRadioButton("Scanpath")
        self.scanpath_radio.toggled.connect(lambda: self.set_visualization_mode('scanpath'))
        viz_layout.addWidget(self.scanpath_radio)

        self.focus_map_radio = QRadioButton("Focus Map")
        self.focus_map_radio.toggled.connect(lambda: self.set_visualization_mode('focus_map'))
        viz_layout.addWidget(self.focus_map_radio)

        self.fixations_saccades_radio = QRadioButton("Fixations & Saccades")
        self.fixations_saccades_radio.toggled.connect(lambda: self.set_visualization_mode('fixations_saccades'))
        viz_layout.addWidget(self.fixations_saccades_radio)

        viz_group.setLayout(viz_layout)
        layout.addWidget(viz_group)

        layout.addSpacing(20)

        # Выбор изображения
        layout.addWidget(QLabel("Image:"))
        self.media_combo = QComboBox()
        media_sequence = self.synchronizer.et_processor.get_media_sequence()

        # Получаем уникальные имена изображений, сохраняя порядок первого появления
        seen = set()
        unique_media = []
        for media_info in media_sequence:
            media_name = media_info['media_name']
            if media_name not in seen:
                seen.add(media_name)
                unique_media.append(media_name)

        for media_name in unique_media:
            self.media_combo.addItem(media_name)

        self.media_combo.currentTextChanged.connect(self.on_media_changed)
        layout.addWidget(self.media_combo)

        layout.addSpacing(20)

        # Кнопки экспорта
        self.export_frame_button = QPushButton('📷 Export Frame')
        self.export_frame_button.clicked.connect(self.export_frame)
        layout.addWidget(self.export_frame_button)

        self.export_video_button = QPushButton('🎬 Export Video')
        self.export_video_button.clicked.connect(self.export_video)
        layout.addWidget(self.export_video_button)

        layout.addStretch()

        return layout

    def create_visualization_area(self):
        """Создание области визуализации."""
        layout = QHBoxLayout()
        layout.setSpacing(4)

        # Левая часть: AspectRatioWidget + секундомер
        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(2)

        # Основной виджет отображения — без hardcoded размера и тёмного фона.
        # Всегда заполняет доступную площадь, сохраняя соотношение сторон
        # текущего изображения; при resize окна перерисовывается автоматически.
        self.eyetracking_label = AspectRatioWidget()
        left_layout.addWidget(self.eyetracking_label, stretch=1)

        # Секундомер под областью айтрекинга
        self.timer_label = QLabel("Time: 0.0s")
        self.timer_label.setStyleSheet("font-size: 16px; font-weight: bold; padding: 5px;")
        self.timer_label.setAlignment(Qt.AlignCenter)
        self.timer_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        left_layout.addWidget(self.timer_label)

        layout.addLayout(left_layout, stretch=7)

        # Правая часть — график GSR
        self.gsr_plotter.setMinimumSize(350, 400)
        layout.addWidget(self.gsr_plotter, stretch=3)

        return layout

    def create_bottom_controls(self):
        """Создание нижней панели управления."""
        layout = QVBoxLayout()

        # Timeline
        timeline_layout = QHBoxLayout()
        timeline_layout.addWidget(QLabel("Timeline:"))

        self.timeline_slider = QSlider(Qt.Horizontal)
        self.timeline_slider.setMinimum(0)
        self.timeline_slider.setMaximum(int(self.duration * 10))  # 0.1s precision
        self.timeline_slider.setValue(0)
        self.timeline_slider.sliderPressed.connect(self.on_timeline_pressed)
        self.timeline_slider.sliderReleased.connect(self.on_timeline_released)
        self.timeline_slider.valueChanged.connect(self.on_timeline_changed)
        timeline_layout.addWidget(self.timeline_slider)

        self.time_label = QLabel("0.0s / {:.1f}s".format(self.duration))
        timeline_layout.addWidget(self.time_label)

        layout.addLayout(timeline_layout)

        # Настройки
        settings_layout = QHBoxLayout()

        # Скорость воспроизведения
        settings_layout.addWidget(QLabel("Speed:"))
        self.speed_combo = QComboBox()
        speeds = ['0.25x', '0.5x', '1x', '2x', '4x']
        self.speed_combo.addItems(speeds)
        self.speed_combo.setCurrentText('1x')
        self.speed_combo.currentTextChanged.connect(self.on_speed_changed)
        settings_layout.addWidget(self.speed_combo)

        settings_layout.addSpacing(20)

        # Before Exp
        settings_layout.addWidget(QLabel("Before Exp (s):"))
        self.before_exp_spinbox = QSpinBox()
        self.before_exp_spinbox.setMinimum(0)
        self.before_exp_spinbox.setMaximum(120)
        self.before_exp_spinbox.setValue(60)
        self.before_exp_spinbox.valueChanged.connect(self.on_before_exp_changed)
        settings_layout.addWidget(self.before_exp_spinbox)

        settings_layout.addSpacing(20)

        # Eye Tracking Fade Window
        settings_layout.addWidget(QLabel("ET Fade (s):"))
        self.fade_slider = QSlider(Qt.Horizontal)
        self.fade_slider.setMinimum(1)
        self.fade_slider.setMaximum(15)
        self.fade_slider.setValue(10)
        self.fade_slider.setTickPosition(QSlider.TicksBelow)
        self.fade_slider.setTickInterval(1)
        self.fade_slider.setMaximumWidth(150)
        self.fade_slider.valueChanged.connect(self.on_fade_changed)
        settings_layout.addWidget(self.fade_slider)

        self.fade_value_label = QLabel("10s")
        self.fade_value_label.setMinimumWidth(30)
        settings_layout.addWidget(self.fade_value_label)

        settings_layout.addSpacing(20)

        # Eye Tracking Alpha (прозрачность/толщина - динамическая метка)
        self.alpha_label = QLabel("ET Alpha:")
        settings_layout.addWidget(self.alpha_label)
        self.alpha_slider = QSlider(Qt.Horizontal)
        self.alpha_slider.setMinimum(0)
        self.alpha_slider.setMaximum(100)
        self.alpha_slider.setValue(50)  # 0.5 по умолчанию
        self.alpha_slider.setTickPosition(QSlider.TicksBelow)
        self.alpha_slider.setTickInterval(10)
        self.alpha_slider.setMaximumWidth(150)
        self.alpha_slider.valueChanged.connect(self.on_alpha_changed)
        settings_layout.addWidget(self.alpha_slider)

        self.alpha_value_label = QLabel("0.50")
        self.alpha_value_label.setMinimumWidth(40)
        settings_layout.addWidget(self.alpha_value_label)

        settings_layout.addSpacing(20)

        # Scanpath Color (показывается только в режиме Scanpath)
        self.color_label = QLabel("Color:")
        self.color_label.setVisible(False)
        settings_layout.addWidget(self.color_label)

        self.color_combo = QComboBox()
        self.color_combo.addItems(list(self.scanpath_colors.keys()))
        self.color_combo.setCurrentText(self.scanpath_color_name)
        self.color_combo.currentTextChanged.connect(self.on_scanpath_color_changed)
        self.color_combo.setVisible(False)
        settings_layout.addWidget(self.color_combo)

        layout.addSpacing(20)

        # Текущее изображение
        self.current_media_label = QLabel("Current: -")
        settings_layout.addWidget(self.current_media_label)

        settings_layout.addStretch()

        layout.addLayout(settings_layout)

        # GSR Baseline настройки
        gsr_baseline_layout = QHBoxLayout()

        # Чекбокс для включения/выключения отображения baseline
        self.show_baseline_checkbox = QCheckBox("Show BASELINE")
        self.show_baseline_checkbox.setChecked(True)
        self.show_baseline_checkbox.stateChanged.connect(self.on_show_baseline_changed)
        gsr_baseline_layout.addWidget(self.show_baseline_checkbox)

        gsr_baseline_layout.addSpacing(20)

        gsr_baseline_layout.addWidget(QLabel("GSR Baseline Mode:"))

        self.baseline_mode_combo = QComboBox()
        self.baseline_mode_combo.addItems([
            "Sliding Window",
            "Full Timeline",
            "Before Exp Only",
            "Experiment Only"
        ])
        self.baseline_mode_combo.setCurrentIndex(0)  # По умолчанию Sliding Window
        self.baseline_mode_combo.currentIndexChanged.connect(self.on_baseline_mode_changed)
        gsr_baseline_layout.addWidget(self.baseline_mode_combo)

        gsr_baseline_layout.addSpacing(10)

        # Окно для режима Sliding Window
        self.baseline_window_label = QLabel("Window (s):")
        gsr_baseline_layout.addWidget(self.baseline_window_label)

        self.baseline_window_spinbox = QSpinBox()
        self.baseline_window_spinbox.setMinimum(1)
        self.baseline_window_spinbox.setMaximum(9999)
        self.baseline_window_spinbox.setValue(60)
        self.baseline_window_spinbox.valueChanged.connect(self.on_baseline_window_changed)
        gsr_baseline_layout.addWidget(self.baseline_window_spinbox)

        gsr_baseline_layout.addSpacing(20)

        # Чекбокс для масштабирования с учётом baseline
        self.plot_with_baseline_checkbox = QCheckBox("Plot with BASELINE")
        self.plot_with_baseline_checkbox.setChecked(True)
        self.plot_with_baseline_checkbox.stateChanged.connect(self.on_plot_with_baseline_changed)
        gsr_baseline_layout.addWidget(self.plot_with_baseline_checkbox)

        gsr_baseline_layout.addStretch()
        layout.addLayout(gsr_baseline_layout)

        # GSR Filters настройки
        gsr_filters_layout = QHBoxLayout()
        gsr_filters_layout.addWidget(QLabel("GSR Filters:"))

        gsr_filters_layout.addSpacing(10)

        # High-pass filter
        gsr_filters_layout.addWidget(QLabel("High-pass (Hz):"))
        self.highpass_spinbox = QDoubleSpinBox()
        self.highpass_spinbox.setMinimum(0.0)
        self.highpass_spinbox.setMaximum(100.0)
        self.highpass_spinbox.setValue(0.0)  # 0 = OFF
        self.highpass_spinbox.setSingleStep(0.5)
        self.highpass_spinbox.setDecimals(2)
        self.highpass_spinbox.setSpecialValueText("OFF")
        gsr_filters_layout.addWidget(self.highpass_spinbox)

        gsr_filters_layout.addSpacing(10)

        # Low-pass filter
        gsr_filters_layout.addWidget(QLabel("Low-pass (Hz):"))
        self.lowpass_spinbox = QDoubleSpinBox()
        self.lowpass_spinbox.setMinimum(0.0)
        self.lowpass_spinbox.setMaximum(100.0)
        self.lowpass_spinbox.setValue(1.0)  # По умолчанию 1 Hz
        self.lowpass_spinbox.setSingleStep(0.5)
        self.lowpass_spinbox.setDecimals(2)
        self.lowpass_spinbox.setSpecialValueText("OFF")
        gsr_filters_layout.addWidget(self.lowpass_spinbox)

        gsr_filters_layout.addSpacing(10)

        # Notch filter
        self.notch_checkbox = QCheckBox("Notch")
        self.notch_checkbox.setChecked(False)
        gsr_filters_layout.addWidget(self.notch_checkbox)

        self.notch_freq_combo = QComboBox()
        self.notch_freq_combo.addItems(["50 Hz", "60 Hz"])
        self.notch_freq_combo.setCurrentIndex(0)
        self.notch_freq_combo.setEnabled(False)
        self.notch_checkbox.stateChanged.connect(lambda state: self.notch_freq_combo.setEnabled(state == 2))
        gsr_filters_layout.addWidget(self.notch_freq_combo)

        gsr_filters_layout.addSpacing(20)

        # PROCESS button
        self.process_filters_button = QPushButton("PROCESS")
        self.process_filters_button.setStyleSheet("font-weight: bold; padding: 5px 15px;")
        self.process_filters_button.clicked.connect(self.on_process_filters)
        gsr_filters_layout.addWidget(self.process_filters_button)

        gsr_filters_layout.addStretch()
        layout.addLayout(gsr_filters_layout)

        return layout

    def set_visualization_mode(self, mode):
        """Изменение режима визуализации."""
        self.visualization_mode = mode

        # Обновляем ползунок в зависимости от режима
        value = self.alpha_values[mode]
        self.alpha_slider.blockSignals(True)

        if mode == 'heatmap':
            # Прозрачность 0.0-1.0
            self.alpha_label.setText("ET Alpha:")
            self.alpha_slider.setMinimum(0)
            self.alpha_slider.setMaximum(100)
            self.alpha_slider.setValue(int(value * 100))
            self.alpha_value_label.setText(f"{value:.2f}")
            # Скрываем выбор цвета
            self.color_label.setVisible(False)
            self.color_combo.setVisible(False)
        elif mode == 'scanpath':
            # Толщина линий 1-5 пикселей
            self.alpha_label.setText("Line Width:")
            self.alpha_slider.setMinimum(1)
            self.alpha_slider.setMaximum(5)
            self.alpha_slider.setValue(int(value))
            self.alpha_value_label.setText(f"{int(value)}px")
            # Показываем выбор цвета
            self.color_label.setVisible(True)
            self.color_combo.setVisible(True)
        elif mode == 'fixations_saccades':
            # Толщина линий 1-5 пикселей
            self.alpha_label.setText("Line Width:")
            self.alpha_slider.setMinimum(1)
            self.alpha_slider.setMaximum(5)
            self.alpha_slider.setValue(int(value))
            self.alpha_value_label.setText(f"{int(value)}px")
            # Скрываем выбор цвета
            self.color_label.setVisible(False)
            self.color_combo.setVisible(False)
        elif mode == 'focus_map':
            # Затемнение 0.0-1.0
            self.alpha_label.setText("Darken:")
            self.alpha_slider.setMinimum(0)
            self.alpha_slider.setMaximum(100)
            self.alpha_slider.setValue(int(value * 100))
            self.alpha_value_label.setText(f"{value:.2f}")
            # Скрываем выбор цвета
            self.color_label.setVisible(False)
            self.color_combo.setVisible(False)

        self.alpha_slider.blockSignals(False)
        self.update_display()

    def toggle_play(self):
        """Переключение воспроизведения."""
        if self.is_playing:
            self.pause()
        else:
            self.play()

    def play(self):
        """Начало воспроизведения."""
        self.is_playing = True
        self.play_button.setText('⏸ Pause')
        self.timer.start(self.timer_interval)

    def pause(self):
        """Пауза воспроизведения."""
        self.is_playing = False
        self.play_button.setText('▶ Play')
        self.timer.stop()
        # Сбрасываем таймер для корректного возобновления
        self._last_frame_real_time = None

    def stop(self):
        """Остановка и возврат к началу."""
        self.pause()
        self.current_time = 0.0  # Возврат к началу эксперимента
        self.timeline_slider.setValue(0)
        self.update_display()

    def update_frame(self):
        """Обновление кадра при воспроизведении."""
        now = time.perf_counter()

        # Первый кадр
        if self._last_frame_real_time is None:
            self._last_frame_real_time = now

        # Сколько реального времени прошло с прошлого кадра
        real_elapsed = now - self._last_frame_real_time
        self._last_frame_real_time = now

        # Двигаем время симуляции на реально прошедшее время * скорость
        time_delta = real_elapsed * self.playback_speed
        self.current_time += time_delta

        # FPS замер
        self._frame_times.append(now)
        if len(self._frame_times) > 30:
            self._frame_times.pop(0)
            fps = 30 / (self._frame_times[-1] - self._frame_times[0])
            self.setWindowTitle(f'ET & GSR Player — {fps:.1f} FPS')

        # Проверка границ (от 0 до duration)
        if self.current_time >= self.duration:
            self.current_time = self.duration
            self.pause()

        # Обновление слайдера
        slider_value = int(self.current_time * 10)
        self.timeline_slider.blockSignals(True)
        self.timeline_slider.setValue(slider_value)
        self.timeline_slider.blockSignals(False)

        # Обновление дисплея
        self.update_display()

        # Обновление slider
        slider_value = int(self.current_time * 10)
        self.timeline_slider.blockSignals(True)
        self.timeline_slider.setValue(slider_value)
        self.timeline_slider.blockSignals(False)

        # Обновление отображения
        self.update_display()

    def update_display(self):
        """Обновление визуализации."""
        import time
        t_start = time.perf_counter()

        # Если кеш готов — просто берём кадр из RAM
        if hasattr(self, 'frame_cache') and self.frame_cache and self.frame_cache.is_ready:
            frame = self.frame_cache.get_frame(self.current_time)
            if frame is not None:
                self.eyetracking_label.set_pixmap(self.numpy_to_pixmap(frame))
                # GSR обновляем реже — раз в 0.5 сек
                if not hasattr(self, '_last_gsr_update') or \
                   abs(self.current_time - self._last_gsr_update) > 0.5:
                    t_gsr_start = time.perf_counter()
                    self._update_gsr_plot()
                    print(f"  GSR update: {(time.perf_counter() - t_gsr_start)*1000:.1f}ms")
                    self._last_gsr_update = self.current_time
                self.timer_label.setText(f"Time: {self.current_time:.1f}s")
                print(f"Frame (cached): {(time.perf_counter() - t_start)*1000:.1f}ms")
                return

        # Иначе — обычный реалтайм рендер
        # Получение синхронизированных данных
        t1 = time.perf_counter()
        data = self.synchronizer.get_data_at_time(self.current_time)
        print(f"  get_data_at_time: {(time.perf_counter() - t1)*1000:.1f}ms")

        current_media = data['current_media']
        if not current_media or current_media not in self.images:
            return

        # Обновление метки текущего изображения
        self.current_media_label.setText(f"Current: {current_media}")

        # Обновление секундомера (абсолютное время от начала эксперимента)
        self.timer_label.setText(f"Time: {self.current_time:.1f}s")

        # Получение изображения - ПРАВИЛЬНОГО для текущего времени
        image = self.images[current_media]
        img_width, img_height = image.size

        # Визуализация айтрекинга
        t2 = time.perf_counter()
        if self.visualization_mode == 'heatmap':
            # Получение точек для хитмапы - используем fade_window
            heatmap_window_start = max(data['media_info']['start_time'] if data['media_info'] else 0,
                                       self.current_time - self.fade_window)
            gaze_points = self.synchronizer.et_processor.get_gaze_points_for_media(
                current_media, img_width, img_height,
                up_to_time=self.current_time, valid_only=True
            )
            # Фильтруем только последние fade_window секунд
            gaze_points = [(x, y, t) for x, y, t in gaze_points if t >= heatmap_window_start]

            eyetracking_vis = self.heatmap_vis.create_heatmap(
                image, gaze_points, alpha=self.alpha_values['heatmap'], current_time=self.current_time,
                media_name=current_media,
                force_reset=(current_media != self._prev_media)
            )
            self._prev_media = current_media
        elif self.visualization_mode == 'scanpath':
            # Получение точек для саккад - используем fade_window
            scanpath_window_start = max(
                data['media_info']['start_time'] if data['media_info'] else 0,
                self.current_time - self.fade_window
            )
            gaze_points = self.synchronizer.et_processor.get_gaze_points_for_media(
                current_media, img_width, img_height,
                up_to_time=self.current_time, valid_only=True
            )
            # Фильтруем только последние fade_window секунд
            window_points = [(x, y, t) for x, y, t in gaze_points if t >= scanpath_window_start]
            # Обновляем толщину линий и цвет
            self.scanpath_vis.line_thickness = int(self.alpha_values['scanpath'])
            self.scanpath_vis.line_color = self.scanpath_colors[self.scanpath_color_name]
            eyetracking_vis = self.scanpath_vis.draw_scanpath(image, window_points, alpha=0.5)
        elif self.visualization_mode == 'fixations_saccades':
            # Обновляем толщину линий саккад
            self.fixations_saccades_vis.line_thickness = int(self.alpha_values['fixations_saccades'])

            if self.fixations_df is not None and len(self.fixations_df) > 0:
                # --- Используем pre-computed фиксации из Gazepoint CSV ---
                # Фильтруем DataFrame только для текущего изображения
                media_fixations = self.fixations_df[
                    self.fixations_df['media_name'] == current_media
                ]

                # Фильтруем только фиксации из последних fade_window секунд
                fixations_window_start = max(
                    data['media_info']['start_time'] if data['media_info'] else 0,
                    self.current_time - self.fade_window
                )
                media_fixations = media_fixations[
                    media_fixations['start_time'] >= fixations_window_start
                ]

                eyetracking_vis = self.fixations_saccades_vis.draw_gazepoint_style(
                    image,
                    media_fixations,
                    current_time=self.current_time,
                    img_width=img_width,
                    img_height=img_height,
                    media_name=current_media
                )
            else:
                # --- Fallback: нет CSV фиксаций — используем старый метод ---
                fixations_window_start = max(
                    data['media_info']['start_time'] if data['media_info'] else 0,
                    self.current_time - self.fade_window
                )
                gaze_points = self.synchronizer.et_processor.get_gaze_points_for_media(
                    current_media, img_width, img_height,
                    up_to_time=self.current_time, valid_only=True
                )
                gaze_points = [(x, y, t) for x, y, t in gaze_points
                               if t >= fixations_window_start]

                eyetracking_vis = self.fixations_saccades_vis.draw_fixations_saccades(
                    image, gaze_points, current_time=self.current_time,
                    media_name=current_media,
                    force_reset=(current_media != self._prev_media)
                )

            self._prev_media = current_media
        else:  # focus_map
            # Получение точек для Focus Map - используем fade_window
            focus_window_start = max(data['media_info']['start_time'] if data['media_info'] else 0,
                                     self.current_time - self.fade_window)
            gaze_points = self.synchronizer.et_processor.get_gaze_points_for_media(
                current_media, img_width, img_height,
                up_to_time=self.current_time, valid_only=True
            )
            # Фильтруем только последние fade_window секунд
            gaze_points = [(x, y, t) for x, y, t in gaze_points if t >= focus_window_start]

            eyetracking_vis = self.focus_map_vis.create_focus_map(
                image, gaze_points, current_time=self.current_time,
                media_name=current_media,
                force_reset=(current_media != self._prev_media)
            )
            self._prev_media = current_media
        print(f"  eyetracking render: {(time.perf_counter() - t2)*1000:.1f}ms")

        # Конвертация в QPixmap
        t3 = time.perf_counter()
        eyetracking_pixmap = self.numpy_to_pixmap(eyetracking_vis)

        # Передаём pixmap в AspectRatioWidget — он сам масштабирует под
        # текущий размер виджета и перерисовывается при изменении окна
        self.eyetracking_label.set_pixmap(eyetracking_pixmap)
        print(f"  numpy_to_pixmap: {(time.perf_counter() - t3)*1000:.1f}ms")

        # Визуализация GSR - теперь напрямую обновляем виджет
        t4 = time.perf_counter()
        self.gsr_plotter.update_plot(
            data['gsr'],
            self.current_time,
            baseline_mean=data['gsr']['sliding_mean'],
            gsr_processor=self.synchronizer.gsr_processor
        )
        print(f"  GSR plot: {(time.perf_counter() - t4)*1000:.1f}ms")

        # Обновление времени на timeline
        self.time_label.setText("{:.1f}s / {:.1f}s".format(
            self.current_time, self.duration))

        print(f"TOTAL frame time: {(time.perf_counter() - t_start)*1000:.1f}ms\n")

    def numpy_to_pixmap(self, img_array):
        """Конвертация numpy array в QPixmap."""
        height, width, channel = img_array.shape
        bytes_per_line = 3 * width
        q_image = QImage(img_array.data, width, height, bytes_per_line, QImage.Format_RGB888)
        q_image = q_image.rgbSwapped()  # BGR -> RGB
        return QPixmap.fromImage(q_image)

    def on_timeline_pressed(self):
        """Обработка нажатия на timeline."""
        self.was_playing = self.is_playing
        if self.is_playing:
            self.pause()

    def on_timeline_released(self):
        """Обработка отпускания timeline."""
        if self.was_playing:
            self.play()

    def _update_gsr_plot(self):
        """Обновление GSR графика (вынесено для переиспользования)."""
        data = self.synchronizer.get_data_at_time(self.current_time)
        self.gsr_plotter.update_plot(
            data['gsr'], self.current_time,
            baseline_mean=data['gsr']['sliding_mean'],
            gsr_processor=self.synchronizer.gsr_processor
        )

    def on_timeline_changed(self, value):
        """Обработка изменения timeline."""
        self.current_time = value / 10.0  # Абсолютное время от 0
        if not self.is_playing:
            self.update_display()

    def on_speed_changed(self, speed_text):
        """Обработка изменения скорости."""
        self.playback_speed = float(speed_text.replace('x', ''))

    def on_before_exp_changed(self, value):
        """Обработка изменения before exp duration."""
        self.synchronizer.gsr_processor.set_before_exp_duration(value)
        # Пересчитываем experiment_mean и обновляем дисплей
        self.update_display()

    def on_fade_changed(self, value):
        """Обработка изменения окна затухания для айтрекинга."""
        self.fade_window = float(value)
        self.fade_value_label.setText(f"{value}s")
        self.update_display()

    def on_alpha_changed(self, value):
        """Обработка изменения параметра для текущего режима визуализации."""
        mode = self.visualization_mode

        if mode == 'heatmap':
            # Прозрачность 0.0-1.0
            alpha = value / 100.0
            self.alpha_values[mode] = alpha
            self.alpha_value_label.setText(f"{alpha:.2f}")
        elif mode == 'scanpath' or mode == 'fixations_saccades':
            # Толщина линий (пиксели)
            self.alpha_values[mode] = value
            self.alpha_value_label.setText(f"{value}px")
        elif mode == 'focus_map':
            # Затемнение 0.0-1.0
            darken = value / 100.0
            self.alpha_values[mode] = darken
            self.alpha_value_label.setText(f"{darken:.2f}")
            # Обновляем darken_alpha в визуализаторе
            self.focus_map_vis.darken_alpha = darken

        self.update_display()

    def on_scanpath_color_changed(self, color_name):
        """Обработка изменения цвета линий для Scanpath."""
        self.scanpath_color_name = color_name
        # Применяем цвет к визуализатору
        self.scanpath_vis.line_color = self.scanpath_colors[color_name]
        self.update_display()

    def on_baseline_mode_changed(self, index):
        """Обработка изменения режима baseline для GSR."""
        mode_map = {
            0: 'sliding',      # Sliding Window
            1: 'full',         # Full Timeline
            2: 'before_exp',   # Before Exp Only
            3: 'experiment'    # Experiment Only
        }
        mode = mode_map[index]

        # Показываем/скрываем окно для режима Sliding Window
        if mode == 'sliding':
            self.baseline_window_label.setVisible(True)
            self.baseline_window_spinbox.setVisible(True)
        else:
            self.baseline_window_label.setVisible(False)
            self.baseline_window_spinbox.setVisible(False)

        # Обновляем режим в GSR плоттере
        window = self.baseline_window_spinbox.value()
        self.gsr_plotter.set_baseline_mode(mode, window)
        self.update_display()

    def on_baseline_window_changed(self, value):
        """Обработка изменения размера окна для Sliding Window baseline."""
        self.gsr_plotter.set_baseline_mode('sliding', value)
        self.update_display()

    def on_plot_with_baseline_changed(self, state):
        """Обработка изменения чекбокса Plot with BASELINE."""
        enabled = (state == 2)  # Qt.Checked == 2
        self.gsr_plotter.set_plot_with_baseline(enabled)
        self.update_display()

    def on_show_baseline_changed(self, state):
        """Обработка изменения чекбокса Show BASELINE."""
        show = (state == 2)  # Qt.Checked == 2
        # Включаем/выключаем видимость линии baseline и текста
        self.gsr_plotter.mean_line.setVisible(show)
        self.gsr_plotter.baseline_text.setVisible(show)
        # Также управляем доступностью остальных контролов baseline
        self.baseline_mode_combo.setEnabled(show)
        self.baseline_window_label.setEnabled(show)
        self.baseline_window_spinbox.setEnabled(show)
        self.plot_with_baseline_checkbox.setEnabled(show)

    def on_process_filters(self):
        """Обработка нажатия кнопки PROCESS для применения фильтров GSR."""
        # Сохраняем текущее состояние воспроизведения
        was_playing = self.is_playing
        current_position = self.current_time

        # Ставим на паузу
        if was_playing:
            self.pause()

        # Получаем параметры фильтров
        highpass = self.highpass_spinbox.value() if self.highpass_spinbox.value() > 0 else None
        lowpass = self.lowpass_spinbox.value() if self.lowpass_spinbox.value() > 0 else None
        notch_enabled = self.notch_checkbox.isChecked()
        notch_freq = 50.0 if self.notch_freq_combo.currentText() == "50 Hz" else 60.0

        # Создаём диалог прогресса
        progress = QProgressDialog("Processing GSR filters...", None, 0, 0, self)
        progress.setWindowTitle("Processing")
        progress.setWindowModality(Qt.WindowModal)
        progress.setCancelButton(None)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        progress.show()
        QApplication.processEvents()

        try:
            # Применяем фильтры
            self.synchronizer.gsr_processor.set_filters(
                highpass=highpass,
                lowpass=lowpass,
                notch_enabled=notch_enabled,
                notch_freq=notch_freq
            )

            # Обновляем отображение
            self.update_display()

            progress.setValue(100)
            progress.close()

        except Exception as e:
            progress.close()
            QMessageBox.critical(self, "Error", f"Failed to process filters: {e}")
            import traceback
            traceback.print_exc()

        # Возобновляем воспроизведение если было активно
        if was_playing:
            self.current_time = current_position
            self.play()

    def on_media_changed(self, media_name):
        """Обработка выбора изображения."""
        # Найти время начала этого изображения
        for media_info in self.synchronizer.et_processor.media_sequence:
            if media_info['media_name'] == media_name:
                self.current_time = media_info['start_time']
                slider_value = int(self.current_time * 10)
                self.timeline_slider.setValue(slider_value)
                self.update_display()
                break

    def export_frame(self):
        """Экспорт текущего кадра (айтрекинг + GSR график)."""
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Frame", "", "PNG Files (*.png);;All Files (*)"
        )
        if not filename:
            return

        try:
            # Захватываем весь центральный виджет (айтрекинг + GSR)
            central_widget = self.centralWidget()
            pixmap = central_widget.grab()

            # Сохраняем
            pixmap.save(filename)
            QMessageBox.information(self, "Success", f"Frame saved to {filename}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to export frame: {str(e)}")

    def export_video(self):
        """Экспорт видео."""
        from datetime import datetime
        from pathlib import Path

        # Диалог выбора: весь таймлайн или отдельные изображения
        from PyQt5.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox, QDialogButtonBox

        dialog = QDialog(self)
        dialog.setWindowTitle("Export Video")
        dialog.setMinimumWidth(400)

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Select what to export:"))

        # Радио-кнопки для выбора режима
        full_timeline_radio = QRadioButton("Full Timeline")
        full_timeline_radio.setChecked(True)
        layout.addWidget(full_timeline_radio)

        selected_images_radio = QRadioButton("Selected Images:")
        layout.addWidget(selected_images_radio)

        # Чекбоксы для каждого изображения
        image_checkboxes = {}
        for media_name in self.images.keys():
            cb = QCheckBox(media_name)
            cb.setChecked(False)  # По умолчанию все сняты
            cb.setEnabled(False)
            image_checkboxes[media_name] = cb
            layout.addWidget(cb)

        # Включаем чекбоксы только если выбран режим "Selected Images"
        def on_mode_changed():
            enabled = selected_images_radio.isChecked()
            for cb in image_checkboxes.values():
                cb.setEnabled(enabled)

        full_timeline_radio.toggled.connect(on_mode_changed)
        selected_images_radio.toggled.connect(on_mode_changed)

        # Кнопки OK/Cancel
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        dialog.setLayout(layout)

        if dialog.exec_() != QDialog.Accepted:
            return

        # Определяем что экспортировать
        if full_timeline_radio.isChecked():
            # Экспорт всего таймлайна одним файлом
            self._export_full_timeline()
        else:
            # Экспорт выбранных изображений отдельными файлами
            selected_media = [name for name, cb in image_checkboxes.items() if cb.isChecked()]
            if not selected_media:
                QMessageBox.warning(self, "Warning", "No images selected!")
                return
            self._export_selected_images(selected_media)

    def _export_full_timeline(self):
        """Экспорт всего таймлайна одним видео."""
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Video", "full_timeline.mp4", "MP4 Files (*.mp4)"
        )
        if not filename:
            return

        self._render_video(filename, 0.0, self.duration, "Full Timeline")

    def _export_selected_images(self, selected_media):
        """Экспорт выбранных изображений отдельными видео."""
        from datetime import datetime
        from pathlib import Path

        # Создаём папку для видео
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = Path(f"video_{timestamp}")
        output_dir.mkdir(exist_ok=True)

        # Экспортируем каждое изображение
        for media_name in selected_media:
            # Находим временной диапазон изображения
            media_info = None
            for m in self.synchronizer.et_processor.media_sequence:
                if m['media_name'] == media_name:
                    media_info = m
                    break

            if not media_info:
                continue

            # Имя файла без расширения
            safe_name = Path(media_name).stem
            output_file = output_dir / f"{safe_name}.mp4"

            self._render_video(
                str(output_file),
                media_info['start_time'],
                media_info['end_time'],
                f"Rendering {media_name}"
            )

        QMessageBox.information(self, "Success", f"Videos saved to {output_dir}/")

    def _render_video(self, filename, start_time, end_time, progress_title):
        """
        Рендеринг видео для заданного временного диапазона.

        Args:
            filename: путь к выходному файлу
            start_time: начальное время (секунды)
            end_time: конечное время (секунды)
            progress_title: заголовок прогресс-бара
        """
        import cv2

        # Сохраняем текущее состояние
        was_playing = self.is_playing
        original_time = self.current_time

        if was_playing:
            self.pause()

        try:
            # Параметры видео
            fps = 30
            frame_time = 1.0 / fps
            duration = end_time - start_time
            total_frames = int(duration * fps)

            # Получаем размер кадра (захватываем центральный виджет)
            central_widget = self.centralWidget()
            sample_pixmap = central_widget.grab()
            frame_width = sample_pixmap.width()
            frame_height = sample_pixmap.height()

            # Создаём VideoWriter
            fourcc = cv2.VideoWriter_fourcc(*'avc1')  # H.264 кодек
            out = cv2.VideoWriter(filename, fourcc, fps, (frame_width, frame_height))

            if not out.isOpened():
                # Пробуем альтернативный кодек
                fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                out = cv2.VideoWriter(filename, fourcc, fps, (frame_width, frame_height))

                if not out.isOpened():
                    raise Exception("Failed to create video writer")

            # Прогресс-бар
            progress = QProgressDialog(progress_title, "Cancel", 0, total_frames, self)
            progress.setWindowModality(Qt.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()

            # Рендерим кадры
            for frame_idx in range(total_frames):
                if progress.wasCanceled():
                    break

                # Устанавливаем время
                self.current_time = start_time + frame_idx * frame_time
                self.timeline_slider.setValue(int(self.current_time * 10))

                # Обновляем отображение и даём время на отрисовку
                self.update_display()
                QApplication.processEvents()

                # Небольшая задержка для завершения отрисовки
                import time
                time.sleep(0.01)

                # Захватываем кадр
                pixmap = central_widget.grab()

                # Конвертируем QPixmap в numpy array для OpenCV
                qimage = pixmap.toImage()
                qimage = qimage.convertToFormat(QImage.Format_RGB888)

                width = qimage.width()
                height = qimage.height()
                ptr = qimage.bits()
                ptr.setsize(height * width * 3)
                arr = np.frombuffer(ptr, np.uint8).reshape((height, width, 3))

                # OpenCV использует BGR, конвертируем из RGB
                frame_bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)

                # Записываем кадр
                out.write(frame_bgr)

                # Обновляем прогресс
                progress.setValue(frame_idx + 1)

            out.release()
            progress.close()

            if not progress.wasCanceled():
                QMessageBox.information(self, "Success", f"Video saved to {filename}")

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to export video: {str(e)}")
            import traceback
            traceback.print_exc()
        finally:
            # Восстанавливаем состояние
            self.current_time = original_time
            self.update_display()
            if was_playing:
                self.play()


class FileChooserDialog(QDialog):
    """Диалог выбора файлов данных."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choose Data Files")
        self.setMinimumWidth(600)

        layout = QVBoxLayout()

        # Загружаем сохранённые пути или используем значения по умолчанию
        saved_paths = PlayerWindow.load_config()
        base_path = Path(__file__).parent.parent

        if saved_paths:
            default_et = saved_paths.get('eyetracking', '')
            default_fix = saved_paths.get('fixations', '')
            default_gsr = saved_paths.get('gsr', '')
            default_photos = saved_paths.get('photos', '')
        else:
            default_et = str(base_path / 'User 2_all_gaze.csv')
            default_fix = str(base_path / 'User 2_fixations.csv')
            default_gsr = str(base_path / 'gsr' / 'NeoRec_2026-05-12_17-45-08.vhdr')
            default_photos = str(base_path / 'photos')

        # Grid layout для полей
        from PyQt5.QtWidgets import QGridLayout, QLineEdit
        grid = QGridLayout()

        # Eye tracking file
        grid.addWidget(QLabel("Eye Tracking CSV:"), 0, 0)
        self.eyetracking_edit = QLineEdit(default_et)
        grid.addWidget(self.eyetracking_edit, 0, 1)
        browse_et = QPushButton("Browse...")
        browse_et.clicked.connect(lambda: self.browse_file(self.eyetracking_edit, "CSV Files (*.csv)"))
        grid.addWidget(browse_et, 0, 2)

        # Fixations file
        grid.addWidget(QLabel("Fixations CSV:"), 1, 0)
        self.fixations_edit = QLineEdit(default_fix)
        grid.addWidget(self.fixations_edit, 1, 1)
        browse_fix = QPushButton("Browse...")
        browse_fix.clicked.connect(lambda: self.browse_file(self.fixations_edit, "CSV Files (*.csv)"))
        grid.addWidget(browse_fix, 1, 2)

        # GSR file
        grid.addWidget(QLabel("GSR .vhdr:"), 2, 0)
        self.gsr_edit = QLineEdit(default_gsr)
        grid.addWidget(self.gsr_edit, 2, 1)
        browse_gsr = QPushButton("Browse...")
        browse_gsr.clicked.connect(lambda: self.browse_file(self.gsr_edit, "VHDR Files (*.vhdr)"))
        grid.addWidget(browse_gsr, 2, 2)

        # Photos directory
        grid.addWidget(QLabel("Photos Directory:"), 3, 0)
        self.photos_edit = QLineEdit(default_photos)
        grid.addWidget(self.photos_edit, 3, 1)
        browse_photos = QPushButton("Browse...")
        browse_photos.clicked.connect(lambda: self.browse_directory(self.photos_edit))
        grid.addWidget(browse_photos, 3, 2)

        layout.addLayout(grid)

        # Кнопки OK/Cancel
        from PyQt5.QtWidgets import QDialogButtonBox
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.setLayout(layout)

    def browse_file(self, line_edit, file_filter):
        """Открыть диалог выбора файла."""
        filename, _ = QFileDialog.getOpenFileName(self, "Select File", "", file_filter)
        if filename:
            line_edit.setText(filename)

    def browse_directory(self, line_edit):
        """Открыть диалог выбора папки."""
        directory = QFileDialog.getExistingDirectory(self, "Select Directory")
        if directory:
            line_edit.setText(directory)

    def get_paths(self):
        """Получить выбранные пути."""
        return {
            'eyetracking': self.eyetracking_edit.text(),
            'fixations': self.fixations_edit.text(),
            'gsr': self.gsr_edit.text(),
            'photos': self.photos_edit.text()
        }

