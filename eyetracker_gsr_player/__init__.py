"""
Eye Tracking & GSR Visualization Player

Пакет для синхронизированной визуализации данных айтрекинга и GSR.
"""

__version__ = '1.0.0'
__author__ = 'Eye Tracking & GSR Player'

from .data_loader import load_eyetracking_data, load_gsr_data, load_stimulus_images
from .eyetracking_processor import EyetrackingProcessor
from .gsr_processor import GSRProcessor
from .synchronizer import DataSynchronizer
from .visualizer import HeatmapVisualizer, ScanpathVisualizer, GSRPlotter
from .player_gui import PlayerWindow

__all__ = [
    'load_eyetracking_data',
    'load_gsr_data',
    'load_stimulus_images',
    'EyetrackingProcessor',
    'GSRProcessor',
    'DataSynchronizer',
    'HeatmapVisualizer',
    'ScanpathVisualizer',
    'GSRPlotter',
    'PlayerWindow'
]
