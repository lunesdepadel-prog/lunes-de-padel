"""Bot de Telegram: envía el borrador y lee tus órdenes (/publicar, /rehacer, /cancelar)."""
import json
import time
from pathlib import Path

import requests

from . import config

API = "https://api.telegram.org/bot{token}/{method}"


def _call(method: str, **kwargs) -> dict:
    """Llama a la API de Telegram. Los cortes de red puntuales se reintentan hasta 4 veces."""
    url = API.format(token=config.env("TELEGRAM_BOT_TOKEN"), method=method)
    for intento in range(4):
        try:
            r = requests.post(url, timeout=60, **kwargs)
            data = r.json()
        except (requests.ConnectionError, requests.Timeout, ValueError) as exc:
            if intento == 3:
                raise
            print(f"⚠️ Telegram {method}: {exc}. Reintentando…")
            time.sleep(3 * (intento + 1))
            continue
        # 429 = demasiadas peticiones; 5xx = fallo temporal de Telegram
        if not data.get("ok") and (r.status_code == 429 or r.status_code >= 500) and intento < 3:
            espera = (data.get("parameters") or {}).get("retry_after", 3 * (intento + 1))
            time.sleep(min(int(espera), 30))
            continue
        if not data.get("ok"):
            raise RuntimeError(f"Telegram {method} falló: {data}")
        return data["result"]
    raise RuntimeError(f"Telegram {method} no respondió.")


def chat_id() -> str:
    return config.env("TELEGRAM_CHAT_ID")


def send_text(text: str) -> None:
    # Telegram limita cada mensaje a 4096 caracteres
    for i in range(0, len(text), 4000):
        _call("sendMessage", data={"chat_id": chat_id(), "text": text[i : i + 4000], "disable_web_page_preview": True})


def send_album(images: list[Path]) -> None:
    files, media = {}, []
    for i, path in enumerate(images[:10]):
        key = f"img{i}"
        files[key] = (path.name, path.read_bytes(), "image/jpeg")
        media.append({"type": "photo", "media": f"attach://{key}"})
    _call("sendMediaGroup", data={"chat_id": chat_id(), "media": json.dumps(media)}, files=files)


def get_updates(offset: int) -> list[dict]:
    return _call("getUpdates", data={"offset": offset, "timeout": 0, "allowed_updates": json.dumps(["message"])})


def download_file(file_id: str) -> bytes:
    info = _call("getFile", data={"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{config.env('TELEGRAM_BOT_TOKEN')}/{info['file_path']}"
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.content


def _linea_noticia(slide: int, n: dict) -> str:
    if n.get("recortes"):
        foto = f"📸 recorte ({n.get('credito') or 'sin crédito'})"
    elif n.get("fondo"):
        foto = f"🖼️ foto de fondo ({n.get('credito') or 'sin crédito'})"
    else:
        foto = "🔤 solo texto"
    return f"Diapositiva {slide}: {n['titulo']}\n  {foto}\n  Fuente: {n.get('fuente', 'sin fuente')}"


def send_draft(data: dict, images: list[Path]) -> None:
    send_album(images)
    fuentes = "\n\n".join(_linea_noticia(i, n) for i, n in enumerate(data["noticias"], start=2))
    hashtags = " ".join(data.get("hashtags", []))
    send_text(
        f"📰 Borrador de Lunes de Pádel · semana {data['semana']}\n\n"
        f"— INSTAGRAM —\n{data.get('caption_instagram', '')}\n\n{hashtags}\n\n"
        f"— TIKTOK —\n{data.get('titulo_tiktok', '')}\n\n{data.get('caption_tiktok', '')}\n\n{hashtags}"
    )
    send_text(
        "🔎 Revisa cada noticia y su foto:\n\n" + fuentes + "\n\n"
        "⏰ Los lunes se publica solo en Instagram a las 12:00 (hora de España). No tienes que hacer nada.\n\n"
        "Si quieres retocarlo antes de esa hora:\n"
        "/publicar → lo publico ya, sin esperar a las 12:00\n"
        "/foto 3 → envía una foto con este texto como pie y la pongo (recortada) en la diapositiva 3. Puedes añadir el crédito: /foto 3 Foto: @bullpadel\n"
        "/sinfoto 3 → quito la foto de la diapositiva 3\n"
        "/fondo 3 → si el recorte de la diapositiva 3 queda mal, pongo la foto entera a sangre arriba\n"
        "/añadir 4 <qué noticia> → Claude busca esa noticia y la mete en la diapositiva 4 sin tocar las demás (sin número, va al final)\n"
        "/quitar 5 → quito la noticia de la diapositiva 5\n"
        "/textos → vuelvo a escribir la portada, los textos de Instagram y TikTok y los hashtags\n"
        "/rehacer <qué cambiar> → Claude vuelve a buscar y redactar (ej: /rehacer quita la noticia de la pala y añade el FIP de Egipto). Ojo: se pierden las fotos que hayas puesto tú\n"
        "/cancelar → esta semana no se publica (ni siquiera a las 12:00)"
    )


def send_tiktok_pack(draft: dict, images: list[Path]) -> None:
    """Todo listo para subir el carrusel a TikTok a mano: imágenes, título y descripción por separado."""
    hashtags = " ".join(draft.get("hashtags", []))
    titulo = draft.get("titulo_tiktok") or f"Lunes de Pádel · {draft.get('semana', '')}"
    descripcion = draft.get("caption_tiktok") or draft.get("caption_instagram", "")[:900]
    send_text(
        "🎵 Listo para TikTok. Guarda las imágenes en orden, súbelas como carrusel de fotos "
        "y copia el título y la descripción de los dos mensajes siguientes (mantén pulsado → Copiar)."
    )
    send_album(images)
    send_text(titulo)
    send_text(f"{descripcion}\n\n{hashtags}".strip())
