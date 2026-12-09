"""Publicación automática de los lunes a las 12:00 (hora de España), sin revisión.

La lanza cron-job.org cada lunes a las 12:00, 12:30, 13:00 y 13:30 (Europe/Madrid), y GitHub Actions
como respaldo. Es segura de repetir:
si el post de esta semana ya está publicado o lo has cancelado con /cancelar, no hace nada.

  - Hay borrador pendiente de esta semana → lo publica.
  - No hay borrador de esta semana (p. ej. falló el de las 7:00) → lo genera ahora y lo publica.

Uso: python -m diario.autopublish
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config, state, telegram
from .generate import generate
from .news import previous_week
from .publish import publish

HORA = 12  # hora de España a partir de la cual se publica


def avisar_si_falta_borrador() -> None:
    """Los lunes de 8:00 a 12:00, si no hay borrador de esta semana, avisa una vez por Telegram.

    Cubre el caso en que la tarea de las 7:00 falla o GitHub ni siquiera la lanza. Se llama desde la
    revisión de Telegram, que se ejecuta cada 5 minutos.
    """
    ahora = datetime.now(ZoneInfo(config.TIMEZONE))
    if ahora.weekday() != 0 or not 8 <= ahora.hour < HORA:
        return
    _, domingo = previous_week(ahora.date())
    st = state.load()
    if (st.get("draft") or {}).get("hasta") == domingo.isoformat():
        return
    if st.get("aviso_sin_borrador") == ahora.date().isoformat():
        return
    telegram.send_text(
        f"⚠️ Son las {ahora:%H:%M} y el borrador de esta semana no se ha generado: la tarea de las 7:00 ha fallado "
        "o GitHub no la ha lanzado.\n\nNo hace falta que hagas nada: a las 12:00 lo preparo y publico igualmente. "
        "Si quieres verlo antes, envía /generar."
    )
    st["aviso_sin_borrador"] = ahora.date().isoformat()
    state.save(st)


def main() -> None:
    ahora = datetime.now(ZoneInfo(config.TIMEZONE))
    if ahora.weekday() != 0 or ahora.hour < HORA:
        print(f"Solo se publica los lunes a partir de las {HORA}:00. Ahora: {ahora:%A %H:%M}. No hago nada.")
        return
    if not (config.PUBLISH_INSTAGRAM or config.PUBLISH_TIKTOK):
        print("PUBLISH_INSTAGRAM y PUBLISH_TIKTOK están en false: no hay dónde publicar.")
        return

    _, domingo = previous_week(ahora.date())
    st = state.load()
    draft = st.get("draft") or {}
    es_de_esta_semana = draft.get("hasta") == domingo.isoformat()

    if es_de_esta_semana and st.get("status") in ("published", "cancelled"):
        print(f"El post de esta semana ya está en estado «{st['status']}». No hago nada.")
        return

    if not (es_de_esta_semana and st.get("status") == "pending"):
        telegram.send_text("⏳ No había borrador de esta semana, así que lo preparo ahora y lo publico en cuanto esté.")
        generate()  # si falla, avisa por Telegram y la ejecución termina con error
        st = state.load()
        if st.get("status") != "pending":
            return

    telegram.send_text("⏰ Son las 12:00: publicando el resumen de esta semana…")
    publish()


if __name__ == "__main__":
    main()
