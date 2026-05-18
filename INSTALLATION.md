# Установка и настройка окружения

## Вариант 1: Conda (Рекомендуется)

### Шаг 1: Создание окружения

```bash
# Создать новое окружение с Python 3.9
conda create -n eyetracker python=3.9 -y

# Активировать окружение
conda activate eyetracker
```

### Шаг 2: Установка зависимостей

```bash
# Перейти в папку проекта
cd "E:\HSE\EyeTracker + GSR"

# Установить зависимости
pip install -r requirements.txt
```

### Шаг 3: Запуск приложения

```bash
# Убедиться, что окружение активировано
conda activate eyetracker

# Запустить плеер
python eyetracker_gsr_player/main.py
```

### В будущем:

```bash
# Активировать окружение
conda activate eyetracker

# Запустить приложение
cd "E:\HSE\EyeTracker + GSR"
python eyetracker_gsr_player/main.py
```

---

## Вариант 2: Python venv

### Шаг 1: Создание окружения

```bash
# Перейти в папку проекта
cd "E:\HSE\EyeTracker + GSR"

# Создать виртуальное окружение
python -m venv venv
```

### Шаг 2: Активация окружения

**Windows (cmd):**
```bash
venv\Scripts\activate.bat
```

**Windows (PowerShell):**
```bash
venv\Scripts\Activate.ps1
```

**Linux/Mac:**
```bash
source venv/bin/activate
```

### Шаг 3: Установка зависимостей

```bash
pip install -r requirements.txt
```

### Шаг 4: Запуск приложения

```bash
python eyetracker_gsr_player/main.py
```

---

## Рекомендация

**Используйте Conda**, если он у вас установлен, потому что:
- ✅ Проще управлять окружениями
- ✅ Лучше работает с научными библиотеками (numpy, scipy, mne)
- ✅ Меньше проблем с зависимостями

**Используйте venv**, если:
- Conda не установлен
- Хотите более легковесное решение

---

## Проверка установки

После установки зависимостей проверьте:

```bash
python -c "import PyQt5, numpy, pandas, matplotlib, cv2, mne; print('✓ Все зависимости установлены!')"
```

Если команда выполнилась без ошибок - всё готово!

---

## Файл environment.yml для Conda (опционально)

Можно также создать файл `environment.yml` для более удобного управления:

```yaml
name: eyetracker
channels:
  - conda-forge
  - defaults
dependencies:
  - python=3.9
  - pip
  - pip:
    - PyQt5>=5.15.0
    - numpy>=1.21.0
    - pandas>=1.3.0
    - matplotlib>=3.4.0
    - opencv-python>=4.5.0
    - Pillow>=8.3.0
    - mne>=0.24.0
    - scipy>=1.7.0
```

Тогда установка будет еще проще:
```bash
conda env create -f environment.yml
conda activate eyetracker
```
