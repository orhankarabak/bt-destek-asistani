"""Web arayüzü, komut satırı ve değerlendirmenin ortak kullandığı giriş noktası."""
import logging
import sqlite3
import threading
import uuid
from collections import defaultdict
from typing import Iterator

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from . import ayar
from .ajan import Ajan
from .akis import akis_kur
from .bilgi import Rehber
from .metin import parolayi_gizle
from .ortam import Ortam

kayit = logging.getLogger(__name__)


class IstekHatasi(Exception):
    """Kullanıcıya gösterilebilecek istek hatası."""


class Destek:
    def __init__(self, klasor=ayar.VERI_KLASORU, ajan=None, rehber=None):
        klasor.mkdir(parents=True, exist_ok=True)
        self.ortam = Ortam(klasor / "ortam.db")
        hafiza = SqliteSaver(sqlite3.connect(klasor / "hafiza.db", check_same_thread=False))
        self._akis = akis_kur(self.ortam, ajan or Ajan(), rehber or Rehber(), hafiza)
        self._kilitler = defaultdict(threading.Lock)

    def baslat(self, kisi_id: str) -> str:
        if not self.ortam.kisi(kisi_id):
            raise IstekHatasi("Böyle bir çalışan yok.")
        oturum = uuid.uuid4().hex
        self.ortam.oturum_ac(oturum, kisi_id)
        return oturum

    def bekleyen(self, oturum: str) -> dict | None:
        durum = self._akis.get_state({"configurable": {"thread_id": oturum}})
        return durum.interrupts[0].value if durum.interrupts else None

    def mesaj(self, oturum: str, metin: str) -> Iterator[dict]:
        metin = metin.strip()
        if not metin:
            raise IstekHatasi("Mesaj boş olamaz.")
        if len(metin) > ayar.MESAJ_SINIRI:
            raise IstekHatasi(f"Mesaj en fazla {ayar.MESAJ_SINIRI} karakter olabilir.")
        kisi = self._kisi(oturum)
        if self.bekleyen(oturum):
            raise IstekHatasi("Önce bekleyen adımı yanıtlayın.")
        metin, gizlendi = parolayi_gizle(metin)
        durum = self._akis.get_state({"configurable": {"thread_id": oturum}}).values
        mesajlar = durum.get("mesajlar", []) + [{"rol": "çalışan", "metin": metin}]
        girdi = {"kisi": kisi, "mesajlar": mesajlar, "cevaplar": [], "kuyruk": []}
        return self._yurut(oturum, girdi, metin if gizlendi else None)

    def karar(self, oturum: str, kabul: bool) -> Iterator[dict]:
        self._kisi(oturum)
        if not self.bekleyen(oturum):
            raise IstekHatasi("Bekleyen bir adım yok.")
        return self._yurut(oturum, Command(resume=kabul))

    def _kisi(self, oturum: str) -> str:
        kisi = self.ortam.oturum_kisisi(oturum)
        if not kisi:
            raise IstekHatasi("Oturum bulunamadı. Sayfayı yenileyin.")
        return kisi

    def _yurut(self, oturum: str, girdi, gizlenen: str | None = None) -> Iterator[dict]:
        kilit = self._kilitler[oturum]
        if not kilit.acquire(blocking=False):
            yield {"tur": "hata", "metin": "Önceki mesajınız hâlâ işleniyor."}
            return
        try:
            if gizlenen:
                yield {"tur": "gizlendi", "metin": gizlenen}
            ayarlar = {"configurable": {"thread_id": oturum}, "recursion_limit": 120}
            yield from self._akis.stream(girdi, ayarlar, stream_mode="custom")
            bekleyen = self.bekleyen(oturum)
            if bekleyen:
                yield {"tur": "bekliyor", "adim": bekleyen}
            else:
                son = self._akis.get_state(ayarlar).values["mesajlar"][-1]["metin"]
                yield {"tur": "cevap", "metin": son}
        except Exception:
            kayit.exception("Akış tamamlanamadı")
            yield {"tur": "hata", "metin": "Asistan şu an yanıt veremiyor. Ollama'nın çalıştığından emin olup yeniden deneyin."}
        finally:
            kilit.release()
