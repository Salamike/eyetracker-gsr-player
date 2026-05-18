# Решение типичных проблем

## Проблема: Плеер ищет файлы по старым путям

### Симптомы
После клонирования проекта или переноса на другой компьютер при запуске плеера появляется ошибка о том, что файлы не найдены по путям, которых не существует на этом компьютере.

### Причина
Python кеширует скомпилированный байт-код в `.pyc` файлах внутри папки `__pycache__`. Эти файлы могут содержать старые пути из предыдущей установки.

### Решение

**Вариант 1: Автоматическая очистка (рекомендуется)**
```bash
setup_and_run.bat
```
Скрипт автоматически очистит кеш перед запуском.

**Вариант 2: Ручная очистка**
```bash
# Windows (PowerShell)
Remove-Item -Recurse -Force eyetracker_gsr_player\__pycache__

# Windows (CMD)
rmdir /s /q eyetracker_gsr_player\__pycache__

# Linux/Mac
rm -rf eyetracker_gsr_player/__pycache__
```

После очистки запустите плеер заново — он создаст новый кеш с актуальными путями.

---

## Проблема: "Module not found" после установки

### Решение
```bash
conda activate eyetracker_gsr
pip install -r requirements.txt
```

---

## Проблема: Низкая производительность

### Решение
1. Используйте режим **Pre-render** (кнопка ⚡)
2. Уменьшите разрешение изображений
3. Закройте другие приложения

---

## Проблема: Пустое видео при экспорте

### Решение
```bash
pip install --upgrade opencv-python
```

---

## Для разработчиков

### Очистка всех временных файлов
```bash
# Удалить Python кеш
find . -type d -name "__pycache__" -exec rm -rf {} +
find . -type f -name "*.pyc" -delete

# Удалить config (сбросить пути)
rm eyetracker_gsr_player/config.txt
```

### Проверка окружения
```bash
conda activate eyetracker_gsr
python -c "import PyQt5, numpy, pandas, cv2, mne, pyqtgraph; print('✓ All OK')"
```
