"""AutoGate в терминале: python cli.py"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

import cars
import engine


def ask(label, default=""):
    hint = f" [{default}]" if default else ""
    return input(f"{label}{hint}: ").strip() or default


def scan():
    print("Перетащите фото в окно и нажмите Enter. Пустая строка: начать распознавание.")
    found, first = [], None
    while path := input("Фото: ").strip().strip("& '\""):
        try:
            pil = ImageOps.exif_transpose(Image.open(Path(path))).convert("RGB")
        except OSError as e:
            print("Не удалось открыть файл:", e)
            continue
        print("Читаю номер…")
        img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        found += engine.read_image(engine.load_models(), img)[0]
        first = first or pil
    if not first:
        return
    best = next(iter(engine.vote(found)), None)
    if best:
        print(f"\nНомер: {best['text']} (уверенность {best['conf']:.0%}). Сверьте с фото.")
    else:
        print("\nНомер не найден.")
    plate = engine.fix_plate(ask("Номер (Enter, если верно)", best["text"] if best else ""))[0]
    if not plate:
        return
    info = cars.lookup(plate)
    if not info:
        print("Определяю марку и цвет…")
        info = cars.describe(first)
    info = {key: ask(label, info.get(key, "")) for key, label in
            zip(cars.FIELDS, ("Марка", "Модель", "Цвет"))}
    choice = ask("Направление: 1 авто, 2 въезд, 3 выезд", "1")
    direction = {"2": "Въезд", "3": "Выезд"}.get(choice, "Авто")
    ok, message = engine.save_event(plate, direction, best["conf"] if best else 0, first,
                                    best["crop"] if best and best["text"] == plate else None)
    if ok:
        cars.remember(plate, info)
    print(message)


def show_cars():
    items = cars.all_cars()
    if not items:
        print("Машин нет.")
    for c in items:
        name = " ".join(filter(None, (c.get("make"), c.get("model"), c.get("color"))))
        state = "на территории" if c["status"] == "Въезд" else "уехала"
        print(f"{c['plate']:<12} {name or 'марка не указана':<34} {state:<14} "
              f"проездов: {len(c['history'])}")


def show_journal():
    with engine.closing(engine.db()) as con:
        rows = con.execute("SELECT time,plate,direction FROM journal ORDER BY id DESC LIMIT 30").fetchall()
    for time, plate, direction in rows:
        print(time.replace("T", " "), f"{plate:<12}", direction)
    if not rows:
        print("Журнал пуст.")


def delete_car():
    plate = engine.fix_plate(ask("Номер машины"))[0]
    if plate and ask(f"Удалить всё о {plate}? (да/нет)", "нет").lower() == "да":
        cars.erase(plate)
        print("Удалено.")


def clear_all():
    if ask("Удалить ВСЕ данные без возможности восстановления? (да/нет)", "нет").lower() == "да":
        cars.erase()
        print("Все данные удалены.")


MENU = {"1": ("Распознать фото", scan), "2": ("Машины", show_cars),
        "3": ("Журнал", show_journal), "4": ("Удалить машину", delete_car),
        "5": ("Очистить всё", clear_all)}

if __name__ == "__main__":
    try:
        while True:
            print("\n=== AutoGate ===")
            for key, (title, _) in MENU.items():
                print(f"{key}. {title}")
            print("0. Выход")
            choice = input("> ").strip()
            if choice == "0":
                break
            if choice in MENU:
                MENU[choice][1]()
    except (KeyboardInterrupt, EOFError):
        print()

