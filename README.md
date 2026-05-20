# Eye Tracking + GSR Visualization Player

Интерактивный плеер для визуализации данных айтрекинга (eye tracking) и кожно-гальванической реакции (GSR) с синхронизацией по времени.

<img width="1920" height="1001" alt="1" src="https://github.com/user-attachments/assets/ae5f155c-facb-4e20-a60d-1f0a96563a87" />

## Возможности

### Визуализация Eye Tracking
- **Heatmap** — тепловая карта взгляда с затуханием
- **Scanpath** — траектория движения взгляда (саккады)
- **Focus Map** — карта фокуса внимания с затемнением периферии
- **Fixations & Saccades** — визуализация фиксаций и саккад в стиле Gazepoint

### Визуализация GSR
- График кожно-гальванической реакции в реальном времени
- 4 режима baseline:
  - Sliding Window (скользящее окно)
  - Full Timeline (по всей записи)
  - Before Exp Only (до начала эксперимента)
  - Experiment Only (только эксперимент)
- Настраиваемые фильтры: High-pass, Low-pass, Notch (50/60 Hz)

### Дополнительные функции
- Настройка параметров визуализации в реальном времени
- Экспорт кадров (PNG)
- Экспорт видео (MP4) — полный таймлайн или отдельные изображения
- Сохранение путей к файлам данных
- Управление скоростью воспроизведения (0.25x - 4x)

## Требования

- **Python**: 3.8 или выше
- **Conda**: Anaconda или Miniconda
- **ОС**: Windows 10/11 (Linux/macOS требуют адаптации BAT файла)

## Установка и запуск

### Автоматическая установка (Windows)

1. Клонируйте репозиторий:
```bash
git clone https://github.com/YOUR_USERNAME/eyetracker-gsr-player.git
cd eyetracker-gsr-player
```

2. Запустите BAT файл:
```bash
setup_and_run.bat
```

Скрипт автоматически:
- Создаст conda окружение `eyetracker_gsr`
- Установит все зависимости из `requirements.txt`
- Запустит приложение

### Ручная установка

1. Создайте conda окружение:
```bash
conda create -n eyetracker_gsr python=3.9 -y
conda activate eyetracker_gsr
```

2. Установите зависимости:
```bash
pip install -r requirements.txt
```

3. Запустите приложение:
```bash
cd eyetracker_gsr_player
python main.py
```

## Структура проекта

```
eyetracker-gsr-player/
├── eyetracker_gsr_player/      # Основной код приложения
│   ├── main.py                 # Точка входа
│   ├── player_gui.py           # GUI интерфейс
│   ├── data_loader.py          # Загрузка данных
│   ├── eyetracking_processor.py
│   ├── gsr_processor.py
│   ├── synchronizer.py
│   └── visualizer.py           # Визуализаторы
├── requirements.txt            # Зависимости Python
├── setup_and_run.bat          # Автоматическая установка (Windows)
└── README.md                  # Документация
```

## Формат данных

### Eye Tracking CSV
Требуемые колонки:
- `CNT` — счётчик кадров (60 Hz)
- `MEDIA_ID` — ID изображения
- `MEDIA_NAME` — имя файла изображения
- `FPOGX`, `FPOGY` — нормализованные координаты взгляда (0-1)
- `FPOGV` — валидность данных (0/1)

### Fixations CSV (опционально)
Для режима Fixations & Saccades:
- `FPOGID` — ID фиксации
- `FPOGX`, `FPOGY` — координаты центроида
- `FPOGS` — время начала (локальное)
- `FPOGD` — длительность
- `SACCADE_MAG`, `SACCADE_DIR` — параметры саккады

### GSR .vhdr
Формат BrainVision (поддерживается через MNE):
- `.vhdr` — заголовок
- `.vmrk` — маркеры
- `.eeg` — данные

### Изображения
Поддерживаемые форматы: `.png`, `.jpg`, `.jpeg`, `.jfif`

## Использование

### Первый запуск
При первом запуске откроется диалог выбора файлов. Укажите пути к:
- Eye Tracking CSV
- Fixations CSV (опционально)
- GSR .vhdr файл
- Папка с изображениями

Пути сохраняются в `config.txt` и используются при следующих запусках.

### Смена файлов данных
Нажмите кнопку **📁 CHOOSE FILES** в верхней панели.

### Настройка фильтров GSR
1. Установите параметры фильтров (High-pass, Low-pass, Notch)
2. Нажмите **PROCESS**
3. Дождитесь завершения обработки

### Экспорт видео
1. Нажмите **📹 Export Video**
2. Выберите режим:
   - **Full Timeline** — одно видео всего эксперимента
   - **Selected Images** — отдельные видео для выбранных изображений
3. Укажите путь сохранения

## Горячие клавиши

- **Space** — Play/Pause
- **Стрелки влево/вправо** — перемотка по timeline

## Решение проблем

### Плеер ищет файлы по старым путям
Если после клонирования проекта или переноса на другой компьютер плеер ищет файлы по несуществующим путям:

**Причина:** Закешированные `.pyc` файлы в `__pycache__` содержат старые пути.

**Решение:**
```bash
# Удалите кеш Python
rm -rf eyetracker_gsr_player/__pycache__

# Или запустите setup_and_run.bat — он автоматически очищает кеш
setup_and_run.bat
```

### "Conda not found"
Установите Anaconda или Miniconda:
https://www.anaconda.com/products/distribution

### "Module not found"
Убедитесь, что активировано правильное окружение:
```bash
conda activate eyetracker_gsr
pip install -r requirements.txt
```

### Пустое видео при экспорте
- Убедитесь, что установлен OpenCV: `pip install opencv-python`
- Попробуйте другой кодек (настраивается в коде)

### Низкий FPS
- Уменьшите размер изображений
- Используйте режим Pre-render (кнопка ⚡)

## Лицензия

MIT License

## Авторы

Разработано для HSE University

## Контакты

Для вопросов и предложений создайте Issue на GitHub.
