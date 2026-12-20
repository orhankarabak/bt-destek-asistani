"""HTTP sunucusu. Vaka adımlarını satır satır JSON (NDJSON) olarak akıtır.

Çalıştırma: python -m web.sunucu
Yalnızca bu bilgisayardan erişilir. Çalışan seçimi kurumsal girişin (SSO) demo karşılığıdır.
"""
import json
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from destek.hizmet import Destek, IstekHatasi

STATIK = Path(__file__).parent / "statik"


async def _govde(istek: Request) -> dict:
    # JSON zorunluluğu, başka sitelerdeki formların bu sunucuya istek göndermesini engeller.
    if not istek.headers.get("content-type", "").startswith("application/json"):
        raise IstekHatasi("İstek JSON olmalı.")
    try:
        veri = await istek.json()
    except ValueError:
        raise IstekHatasi("Geçersiz JSON.") from None
    if not isinstance(veri, dict):
        raise IstekHatasi("Geçersiz istek.")
    return veri


def uygulama(destek: Destek) -> Starlette:
    def akit(olaylar) -> StreamingResponse:
        return StreamingResponse((json.dumps(o, ensure_ascii=False) + "\n" for o in olaylar),
                                 media_type="application/x-ndjson")

    def ana(_):
        return FileResponse(STATIK / "index.html")

    def kisiler(_):
        return JSONResponse(destek.ortam.kisiler())

    async def oturum(istek: Request):
        veri = await _govde(istek)
        kisi = str(veri.get("kisi", ""))
        return JSONResponse({"oturum": destek.baslat(kisi), "kisi": destek.ortam.kisi(kisi)})

    async def mesaj(istek: Request):
        veri = await _govde(istek)
        return akit(destek.mesaj(str(veri.get("oturum", "")), str(veri.get("metin", ""))))

    async def karar(istek: Request):
        veri = await _govde(istek)
        return akit(destek.karar(str(veri.get("oturum", "")), veri.get("kabul") is True))

    async def sifirla(istek: Request):
        await _govde(istek)
        destek.ortam.sifirla()
        return JSONResponse({"tamam": True})

    def hata(_, e: Exception):
        return JSONResponse({"hata": str(e)}, status_code=400)

    return Starlette(
        routes=[Route("/", ana), Route("/api/kisiler", kisiler),
                Route("/api/oturum", oturum, methods=["POST"]), Route("/api/mesaj", mesaj, methods=["POST"]),
                Route("/api/karar", karar, methods=["POST"]), Route("/api/sifirla", sifirla, methods=["POST"]),
                Mount("/statik", StaticFiles(directory=STATIK))],
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])],
        exception_handlers={IstekHatasi: hata})


if __name__ == "__main__":
    uvicorn.run(uygulama(Destek()), host="127.0.0.1", port=8600)
