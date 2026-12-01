"""Publicación automática de los lunes a las 12:00 (hora de España), sin revisión.

La lanza cron-job.org cada lunes a las 12:00 (Europe/Madrid) y, como respaldo por si esa
llamada falla, GitHub Actions un par de veces más esa misma mañana. Es segura de repetir:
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
