import pytest

from destek.ajan import BELLI_DEGIL
from destek.bilgi import Rehber
from destek.hizmet import Destek


class SahteAjan:
    """Model yerine geçer: önceden yazılmış seçimleri sırayla döndürür."""

    def __init__(self, konular=("vpn",), tur="ariza", araclar=(), kararlar=(), baskasi=False):
        self.karsilama = {"tur": tur, "baskasi_icin": baskasi, "konular": list(konular), "ozet": "özet"}
        self.araclar, self.kararlar = list(araclar), list(kararlar)
        self.gorulen, self.dosyalar = [], []

    def karsila(self, metin, gecmis):
        self.gorulen.append(metin)
        return dict(self.karsilama)

    def arac_sec(self, dosya, araclar):
        self.dosyalar.append(dosya)
        if not self.araclar:
            return None
        arac = self.araclar.pop(0)
        assert arac in araclar, f"{arac} bu adımda sunulmadı"
        return {"arac": arac, "suphe": "şüphe"}

    def degerlendir(self, dosya, nedenler):
        self.dosyalar.append(dosya)
        neden = self.kararlar.pop(0)
        assert neden in (*nedenler, BELLI_DEGIL), f"{neden} bu adımda sunulmadı"
        return {"neden": neden, "gerekce": "gerekçe"}

    def bilgi_yaniti(self, soru, bolumler):
        return "YOK"


@pytest.fixture
def kur(tmp_path):
    def _kur(**secenek):
        ajan = SahteAjan(**secenek)
        return Destek(tmp_path, ajan=ajan, rehber=Rehber()), ajan
    return _kur


def yurut(destek, kisi, metin="sorun var", kararlar=()):
    """Mesajı gönderir, beklemelere sırayla yanıt verir. Bütün olayları döndürür."""
    oturum = destek.baslat(kisi)
    olaylar = list(destek.mesaj(oturum, metin))
    for kabul in kararlar:
        assert olaylar[-1]["tur"] == "bekliyor", olaylar[-1]
        olaylar += list(destek.karar(oturum, kabul))
    return olaylar, oturum


def turler(olaylar):
    return [o["tur"] for o in olaylar]
