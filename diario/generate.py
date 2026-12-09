"""Genera el borrador semanal y te lo envía por Telegram para que lo apruebes.

Uso: python -m diario.generate
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config, state, telegram
from .news import fetch_weekly_news, previous_week
from .images import prepare_images
from .render import render_slides


def generate(feedback: str | None = None, week: tuple | None = None) -> None:
    st = state.load()
    start, end = week or previous_week()

    try:
        data = fetch_weekly_news(start, end, feedback)
    except Exception as exc:  # noqa: BLE001
        telegram.send_text(f"⚠️ No pude preparar el borrador de la semana {start} – {end}.\n\nError: {exc}\n\nPuedes reintentarlo con /generar")
        raise

    if len(data["noticias"]) < config.MAX_NEWS:
        telegram.send_text(
            f"ℹ️ Esta semana Claude solo ha podido confirmar {len(data['noticias'])} noticias de {config.MAX_NEWS}. "
            "Puedes completar con /añadir <qué noticia>."
        )
    folder = _new_folder(end.isoformat())
    prepare_images(data["noticias"], config.POSTS_DIR / folder)
    _render_and_send(st, data, folder)


def _new_folder(prefix: str) -> str:
    # Carpeta única por versión para que la caché de GitHub Pages nunca sirva imágenes antiguas
    stamp = datetime.now(ZoneInfo(config.TIMEZONE)).strftime("%Y%m%d-%H%M%S")
    return f"{prefix}_{stamp}"


def _render_and_send(st: dict, data: dict, folder: str) -> None:
    images = render_slides(data, config.POSTS_DIR / folder)
    data.pop("published", None)
    st.update(status="pending", draft={**data, "folder": folder, "images": [p.name for p in images]})
    state.save(st)
    telegram.send_draft(data, images)
    print(f"✅ Borrador listo: {len(images)} imágenes en docs/posts/{folder}")


def rerender() -> None:
    """Vuelve a dibujar el borrador pendiente (tras cambiar una foto) sin volver a buscar noticias."""
    st = state.load()
    draft = dict(st["draft"])
    for key in ("folder", "images"):
        draft.pop(key, None)
    _render_and_send(st, draft, _new_folder(draft["hasta"]))


def main() -> None:
    # Renovar el token de Instagram una vez por semana para que no caduque (dura 60 días)
    if config.PUBLISH_INSTAGRAM:
        try:
            from .instagram import refresh_token

            refresh_token()
        except Exception as exc:  # noqa: BLE001
            print(f"⚠️ No se pudo renovar el token de Instagram: {exc}")

    # Si GitHub lanza la tarea tarde (el 7 de diciembre arrancó a las 19:13) y el borrador de esta semana
    # ya existe (pendiente, publicado o cancelado), no se rehace: así no se pisa lo ya publicado.
    _, domingo = previous_week()
    st = state.load()
    if (st.get("draft") or {}).get("hasta") == domingo.isoformat() and st.get("status") in ("pending", "published", "cancelled"):
        print(f"El borrador de esta semana ya existe (estado «{st['status']}»). No hago nada.")
        return
    generate()


if __name__ == "__main__":
    main()
