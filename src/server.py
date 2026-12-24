"""Веб-сервер. Запуск: uvicorn server:app"""
import base64, csv, io, threading, uuid
from contextlib import closing

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel

import cars
import engine

app = FastAPI(title="AutoGate")
app.include_router(cars.router)
scans, lock = {}, threading.Lock()


def data_url(bgr):
    k = min(1, 1200 / max(bgr.shape[:2]))
    jpg = cv2.imencode(".jpg", cv2.resize(bgr, None, fx=k, fy=k))[1]
    return "data:image/jpeg;base64," + base64.b64encode(jpg).decode()


@app.post("/api/recognize")
def recognize(files: list[UploadFile] = File(...)):
    if len(files) > 5:
        raise HTTPException(400, "Не больше 5 кадров за раз")
    found, previews, first = [], [], None
    for f in files:
        raw = f.file.read(10_000_001)
        if len(raw) > 10_000_000:
            raise HTTPException(400, "Файл больше 10 МБ")
        try:
            pil = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
        except Exception:
            raise HTTPException(400, "Не удалось открыть изображение")
        img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        with lock:
            cands, boxes = engine.read_image(engine.load_models(), img)
        found += cands
        for x1, y1, x2, y2 in boxes:
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 183, 242), max(2, img.shape[1] // 300))
        previews.append(data_url(img))
        first = first or pil
    best = next(iter(engine.vote(found)), None)
    if best:
        with lock:
            engine.save_event(best["text"], "Авто", best["conf"], first, None)
    token = uuid.uuid4().hex
    scans[token] = (first, best)
    while len(scans) > 20:
        scans.pop(next(iter(scans)))
    result = None
    if best:
        result = {k: best[k] for k in ("text", "conf", "weak")}
        result["sure"] = best["valid"] and best["conf"] >= 0.85 and best["min"] >= 0.6
        result["crop"] = data_url(best["crop"])
    car = (best and cars.lookup(best["text"])) or (cars.describe(first) if first else {})
    return {"car": car, "token": token, "previews": previews, "result": result}


class Event(BaseModel):
    token: str
    plate: str
    direction: str
    checked: bool = False
    make: str = ""
    model: str = ""
    color: str = ""


@app.post("/api/events")
def add_event(e: Event):
    if e.token not in scans:
        raise HTTPException(410, "Распознайте фото ещё раз")
    if e.direction not in ("Авто", "Въезд", "Выезд"):
        raise HTTPException(400, "Неизвестное направление")
    image, best = scans[e.token]
    sure = bool(best and best["valid"] and best["conf"] >= 0.85 and best["min"] >= 0.6
                and engine.fix_plate(e.plate)[0] == best["text"])
    if not (sure or e.checked):
        raise HTTPException(400, "Сверьте номер с фото и отметьте проверку")
    with lock:
        ok, msg = engine.save_event(e.plate, e.direction, best["conf"] if best else 0, image,
                                    best["crop"] if best and e.checked else None)
    if not ok:
        raise HTTPException(409, msg)
    cars.remember(engine.fix_plate(e.plate)[0], {k: getattr(e, k) for k in cars.FIELDS})
    return {"message": msg}


def rows(q=""):
    with closing(engine.db()) as con:
        cur = con.execute("SELECT plate,direction,time,confidence FROM journal "
                          "WHERE instr(plate,?) > 0 OR ?='' ORDER BY id DESC", (q, q))
        return [dict(zip(("plate", "direction", "time", "confidence"), r)) for r in cur]


@app.get("/api/journal")
def journal(q: str = ""):
    everything = rows()
    latest = {}
    for r in everything:
        latest.setdefault(r["plate"], r["direction"])
    return {"rows": rows(engine.fix_plate(q)[0])[:200],
            "inside": list(latest.values()).count("Въезд")}


app.mount("/", StaticFiles(directory=engine.BASE / "static", html=True))

