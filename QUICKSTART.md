# Быстрый старт

## Шаг 1: Установка зависимостей

### Вариант A: Conda (Рекомендуется)

```bash
# Создать и активировать окружение
conda env create -f environment.yml
conda activate eyetracker
```

### Вариант B: Pip

```bash
pip install -r requirements.txt
```

**Подробнее см. файл `INSTALLATION.md`**

## Шаг 2: Запуск приложения

### Вариант 1: Через bat-файл (Windows)

Просто дважды кликните на файл `run_player.bat`

### Вариант 2: Через командную строку

```bash
python eyetracker_gsr_player/main.py
```

### Вариант 3: С параметрами

```bash
# Изменить baseline на 90 секунд
python eyetracker_gsr_player/main.py --baseline 90

# Запустить в режиме саккад
python eyetracker_gsr_player/main.py --mode scanpath
```

## Управление плеером

### Основные кнопки
- **▶ Play** - начать воспроизведение
- **⏸ Pause** - пауза
- **⏹ Stop** - остановка и возврат к началу

### Визуализация
- **Heatmap** - тепловая карта (накопительная)
- **Scanpath** - траектории взгляда и саккады

### Навигация
- **Timeline slider** - перемотка к любому моменту
- **Image dropdown** - переход к конкретному изображению
- **Speed** - изменение скорости (0.25x - 4x)

### Настройки
- **Baseline slider** - изменение длительности baseline (0-120 сек)

### Экспорт
- **📷 Export Frame** - сохранить текущий кадр как PNG
- **🎬 Export Video** - экспортировать видео всей сессии

## Структура файлов

```
E:\HSE\EyeTracker + GSR\
├── eyetracker_gsr_player/    # Модули приложения
│   ├── main.py               # Точка входа
│   ├── data_loader.py        # Загрузка данных
│   ├── eyetracking_processor.py
│   ├── gsr_processor.py
│   ├── synchronizer.py
│   ├── visualizer.py
│   └── player_gui.py
├── gsr/                      # Данные GSR
│   └── NeoRec_2026-05-12_17-45-08.vhdr
├── photos/                   # Изображения стимулов
│   ├── 1_Repin.png
│   ├── 2_fall.jpg
│   └── ...
├── User 2_all_gaze.csv      # Данные айтрекинга
├── requirements.txt          # Зависимости
├── run_player.bat           # Запуск (Windows)
├── README.md                # Полная документация
└── QUICKSTART.md            # Этот файл
```

## Решение проблем

### "Python не найден"
Установите Python 3.7+ с https://www.python.org/

### "Не удалось установить зависимости"
Попробуйте:
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### "Ошибка при загрузке данных"
Проверьте, что все файлы на месте:
- `User 2_all_gaze.csv`
- `gsr/NeoRec_2026-05-12_17-45-08.vhdr`
- `photos/` (папка с изображениями)

### Медленная работа
- Закройте другие приложения
- Уменьшите скорость воспроизведения
- Используйте более мощный компьютер

## Дополнительная информация

Полная документация находится в файле `README.md`

Подробная инструкция по разработке в файле `инструкция.md`
