<div align="center">

# 🚘 AutoGate

**Распознавание автомобильных номеров и журнал въезда/выезда**

![Version](https://img.shields.io/badge/version-1.0.0-blue)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?logo=opencv&logoColor=white)

</div>

## 📸 Как это работает

### 1. Загрузите фото
Перетащите в окно до 5 кадров одной машины.

<img src="docs/1-main.png" alt="Главное окно" width="800">

### 2. Получите номер
Программа находит номер, читает его и показывает уверенность.

<img src="docs/2-result.png" alt="Результат распознавания" width="800">

### 3. Проверьте журнал
Въезд и выезд записываются автоматически с датой и временем.

<img src="docs/3-journal.png" alt="Журнал въезда и выезда" width="800">

### 4. Откройте картотеку
У каждой машины есть фото, статус и история проездов.

<img src="docs/4-cars.png" alt="Картотека машин" width="800">

## ✨ Возможности
- 🔍 Поиск номера на фото и чтение двумя OCR-моделями
- 🌙 Обработка тёмных и засвеченных кадров
- 📋 Автоматический журнал въезда и выезда
- 🚗 Картотека машин с фото и историей
- 📄 Отчёт в PDF

## 🛠 Технологии
Python, FastAPI, fast-alpr, OpenCV, SQLite, HTML, CSS, JavaScript

## 🚀 Быстрый старт
Нужен Python 3.10 или новее.

```bash
git clone https://github.com/KILICHTASH/autogate.git
cd autogate
pip install -r requirements.txt
python desktop.py
```

При первом запуске распознавания скачаются модели, поэтому нужен интернет.

| Режим | Команда |
|---|---|
| Программа в окне | `python desktop.py` |
| Сайт: http://127.0.0.1:8000 | `uvicorn server:app` |
| Терминал | `python cli.py` |

## 🧩 Структура проекта
| Файл | Назначение |
|---|---|
| `engine.py` | распознавание номеров |
| `server.py` | веб-сервер |
| `cars.py` | картотека машин |
| `desktop.py` | запуск в отдельном окне |
| `cli.py` | работа в терминале |
| `static/` | интерфейс |
| `docs/` | скриншоты |

## ⚠️ Ограничения
- Распознавание может ошибаться, особенно на нечётких фото.
- Входа по паролю нет, поэтому не открывайте сайт в интернет.
- Номера и фото машин могут быть персональными данными.
