# Инструкция по публикации проекта на GitHub

## Шаг 1: Подготовка проекта

Убедитесь, что в корне проекта есть следующие файлы:
- ✅ `requirements.txt` — список зависимостей
- ✅ `setup_and_run.bat` — скрипт автоматической установки
- ✅ `README.md` — документация
- ✅ `.gitignore` — исключения для Git

## Шаг 2: Создание репозитория на GitHub

1. Перейдите на https://github.com
2. Войдите в свой аккаунт (или создайте новый)
3. Нажмите кнопку **"New"** (зелёная кнопка справа вверху)
4. Заполните форму:
   - **Repository name**: `eyetracker-gsr-player`
   - **Description**: `Interactive player for Eye Tracking and GSR data visualization`
   - **Public** или **Private** (на ваш выбор)
   - ❌ НЕ ставьте галочки "Add README" и "Add .gitignore" (они уже есть)
5. Нажмите **"Create repository"**

## Шаг 3: Инициализация Git локально

Откройте терминал (Git Bash или PowerShell) в папке проекта:

```bash
cd "E:\HSE\EyeTracker + GSR"
```

Инициализируйте Git репозиторий:

```bash
git init
```

## Шаг 4: Добавление файлов

Добавьте все файлы проекта:

```bash
git add .
```

Проверьте что добавилось (должны быть только исходники, без .csv и больших файлов):

```bash
git status
```

## Шаг 5: Первый коммит

Создайте первый коммит:

```bash
git commit -m "Initial commit: Eye Tracking + GSR Player"
```

## Шаг 6: Подключение к GitHub

Добавьте удалённый репозиторий (замените YOUR_USERNAME на ваш логин):

```bash
git remote add origin https://github.com/YOUR_USERNAME/eyetracker-gsr-player.git
```

Переименуйте ветку в main (если нужно):

```bash
git branch -M main
```

## Шаг 7: Загрузка на GitHub

Отправьте код на GitHub:

```bash
git push -u origin main
```

При первой загрузке GitHub попросит авторизацию:
- Введите логин и пароль
- Или используйте Personal Access Token (рекомендуется)

### Создание Personal Access Token (если нужно):

1. GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. Generate new token (classic)
3. Выберите срок действия и права: `repo` (полный доступ к репозиториям)
4. Скопируйте токен (он больше не покажется!)
5. Используйте токен вместо пароля при push

## Шаг 8: Проверка

Откройте ваш репозиторий на GitHub:
```
https://github.com/YOUR_USERNAME/eyetracker-gsr-player
```

Должны быть видны:
- README.md с описанием
- Папка `eyetracker_gsr_player/` с кодом
- `requirements.txt`
- `setup_and_run.bat`

## Шаг 9: Добавление примеров данных (опционально)

Если хотите добавить примеры данных:

1. Создайте папку `sample_data/` в корне проекта
2. Добавьте небольшие примеры файлов (несколько строк CSV, одно изображение)
3. Обновите `.gitignore`, чтобы разрешить эти файлы:

```bash
# В .gitignore добавьте исключения:
!sample_data/*.csv
!sample_data/*.vhdr
!sample_data/*.png
```

4. Закоммитьте и загрузите:

```bash
git add sample_data/
git commit -m "Add sample data"
git push
```

## Шаг 10: Инструкция для пользователей

Теперь любой пользователь может установить проект:

### Для Windows:

1. Клонировать репозиторий:
```bash
git clone https://github.com/YOUR_USERNAME/eyetracker-gsr-player.git
cd eyetracker-gsr-player
```

2. Запустить установку:
```bash
setup_and_run.bat
```

### Для Linux/macOS:

1. Клонировать репозиторий:
```bash
git clone https://github.com/YOUR_USERNAME/eyetracker-gsr-player.git
cd eyetracker-gsr-player
```

2. Создать окружение и установить:
```bash
conda create -n eyetracker_gsr python=3.9 -y
conda activate eyetracker_gsr
pip install -r requirements.txt
cd eyetracker_gsr_player
python main.py
```

## Обновление проекта

Когда вносите изменения в код:

```bash
git add .
git commit -m "Описание изменений"
git push
```

## Полезные команды Git

```bash
# Проверить статус
git status

# Посмотреть историю коммитов
git log --oneline

# Отменить изменения в файле
git checkout -- filename

# Создать новую ветку
git checkout -b feature-name

# Переключиться на ветку
git checkout main

# Слить ветку
git merge feature-name
```

## Готово!

Ваш проект теперь на GitHub и доступен для установки! 🎉

Поделитесь ссылкой:
```
https://github.com/YOUR_USERNAME/eyetracker-gsr-player
```
