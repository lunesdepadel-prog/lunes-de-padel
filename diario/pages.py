"""Asegura que las imágenes del carrusel están publicadas en GitHub Pages antes de llamar a Instagram.

Instagram descarga cada imagen desde su URL pública. Si la llamada llega antes de que GitHub Pages
haya desplegado los archivos, falla con el error 9004 «Media download has failed». Para evitarlo:

1. Si las imágenes se acaban de generar en esta misma ejecución, se suben ya al repositorio
   (hasta ahora solo se subían en el último paso del workflow, después de publicar).
2. Se espera a que cada URL responda 200 con una imagen, reintentando durante unos minutos.
"""
import os
import subprocess
import time

import requests

from .config import ROOT

ESPERA_MAXIMA = 12 * 60  # segundos
PAUSA = 15


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "user.name=lunes-de-padel-bot", "-c", "user.email=bot@users.noreply.github.com", *args],
        cwd=ROOT, capture_output=True, text=True,
    )


def subir_cambios(mensaje: str = "Imágenes del carrusel") -> bool:
    """Sube al repositorio las imágenes y el estado si hay cambios. Devuelve True si ha subido algo."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return False  # fuera de GitHub Actions no se toca el repositorio
    _git("add", "state", "docs")
    if _git("diff", "--cached", "--quiet").returncode == 0:
        return False
    _git("commit", "-m", mensaje)
    for _ in range(3):
        if _git("push").returncode == 0:
            print("📤 Imágenes subidas al repositorio; esperando a que GitHub Pages las despliegue…")
            return True
        _git("pull", "--rebase")
        time.sleep(3)
    raise RuntimeError("No pude subir las imágenes al repositorio (git push falló).")


def _lista(url: str) -> bool:
    try:
        # el parámetro evita que una respuesta 404 anterior quede guardada en la caché de GitHub Pages
        r = requests.get(f"{url}?comprobacion={int(time.time())}", timeout=20, stream=True)
        ok = r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image/")
        r.close()
        return ok
    except requests.RequestException:
        return False


def esperar_urls(urls: list[str], espera_maxima: int = ESPERA_MAXIMA) -> None:
    """Espera hasta que todas las URLs respondan 200 con una imagen. Lanza TimeoutError si no llegan a tiempo."""
    pendientes = list(urls)
    limite = time.time() + espera_maxima
    while pendientes:
        pendientes = [u for u in pendientes if not _lista(u)]
        if not pendientes:
            break
        if time.time() > limite:
            raise TimeoutError(
                f"tras {espera_maxima // 60} minutos, {len(pendientes)} de {len(urls)} imágenes siguen sin estar en GitHub Pages "
                f"(por ejemplo {pendientes[0]})"
            )
        time.sleep(PAUSA)
    time.sleep(20)  # margen para que el despliegue llegue a todos los servidores de GitHub Pages
    print(f"✅ Las {len(urls)} imágenes responden 200 en GitHub Pages.")


def preparar_imagenes(urls: list[str]) -> None:
    subir_cambios()
    esperar_urls(urls)
