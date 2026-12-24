"""Марка/модель по фото и картотека машин."""
import csv, os
from contextlib import closing
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

import engine

router = APIRouter(prefix="/api")
FIELDS = ("make", "model", "color")


def db():
    con = engine.db()
    con.execute("CREATE TABLE IF NOT EXISTS cars(plate TEXT PRIMARY KEY, make TEXT, model TEXT, color TEXT)")
    return con


MAKES = ["Audi", "BMW", "Chery", "Chevrolet", "Citroen", "Dacia", "Fiat", "Ford", "GAZ", "Geely",
         "Haval", "Honda", "Hyundai", "Kia", "Lada", "Land Rover", "Lexus", "Mazda", "Mercedes-Benz",
         "Mitsubishi", "Nissan", "Opel", "Peugeot", "Porsche", "Renault", "Skoda", "Subaru", "Suzuki",
         "Tesla", "Toyota", "UAZ", "Volkswagen", "Volvo"]
COLORS = {"white": "белый", "black": "чёрный", "silver": "серебристый", "gray": "серый",
          "red": "красный", "blue": "синий", "green": "зелёный", "yellow": "жёлтый", "brown": "коричневый"}


@lru_cache(maxsize=1)
def clip():
    from transformers import pipeline
    return pipeline("zero-shot-image-classification", model="openai/clip-vit-large-patch14")


def describe(pil):
        return {}


def lookup(plate):
    with closing(db()) as con:
        r = con.execute("SELECT make,model,color FROM cars WHERE plate=?", (plate,)).fetchone()
    return dict(zip(FIELDS, r)) if r else {}


def remember(plate, info):
    with closing(db()) as con, con:
        con.execute("INSERT OR REPLACE INTO cars VALUES(?,?,?,?)",
                    (plate, *(info[k].strip()[:40] for k in FIELDS)))


@router.get("/cars")
def all_cars():
    with closing(db()) as con:
        events = con.execute("SELECT plate,direction,time,photo FROM journal ORDER BY id DESC").fetchall()
    result = {}
    for plate, direction, time, photo in events:
        car = result.setdefault(plate, {"plate": plate, "status": direction, "last": time,
                                        "photo": photo, "history": [], **lookup(plate)})
        car["history"].append({"direction": direction, "time": time})
    return list(result.values())


@router.get("/photos/{name}")
def photo(name: str):
    path = engine.PHOTOS / os.path.basename(name)
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


def erase(plate=None):
    """Удаляет записи, фото и обучающие примеры одной или всех машин."""
    where, args = (" WHERE plate=?", (plate,)) if plate else ("", ())
    with closing(db()) as con, con:
        names = {r[0] for r in con.execute("SELECT photo FROM journal" + where, args)}
        con.execute("DELETE FROM journal" + where, args)
        con.execute("DELETE FROM cars" + where, args)
    for name in names:
        (engine.PHOTOS / name).unlink(missing_ok=True)
        (engine.DATASET / name).unlink(missing_ok=True)
    labels = engine.DATASET / "labels.csv"
    if labels.exists():
        with open(labels, encoding="utf-8", newline="") as f:
            keep = [r for r in csv.reader(f) if plate and r[0] not in names]
        with open(labels, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(keep)


@router.delete("/cars")
def delete_all():
    erase()
    return {"message": "Все данные удалены"}


@router.delete("/cars/{plate}")
def delete_one(plate: str):
    erase(plate)
    return {"message": f"{plate}: данные удалены"}

