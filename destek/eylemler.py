"""Onayla uygulanabilen düzeltmeler ve güvenlik kapısı.

Teşhisi model koyar; düzeltmenin güvenli olup olmadığına buradaki kod karar verir. Koşullar
hem öneri anında hem de uygulamayla aynı veritabanı işleminde denetlenir.
"""
from dataclasses import dataclass
from typing import Callable

from .ortam import DISK_ESIGI, Ortam, _an


class GuvenlikEngeli(Exception):
    """Otomatik düzeltme güvenlik açısından yasak; insana devredilmeli."""


class KosulYok(Exception):
    """Düzeltmenin dayandığı durum sistemde yok; teşhis büyük olasılıkla yanlış."""


class KanitEksik(Exception):
    """Öneriden önce bakılması zorunlu bir araca bakılmamış."""

    def __init__(self, arac: str):
        super().__init__(f"Önce {arac} aracına bakılmalı.")
        self.arac = arac


@dataclass(frozen=True)
class Eylem:
    baslik: str
    etki: str          # onay ekranında gösterilir
    neden: str         # çalışana gösterilen kök neden; modelin serbest metni gösterilmez
    kanit: tuple       # önerilmeden önce bakılmış olması gereken araçlar
    kosul: Callable    # (db, kişi) -> None ya da istisna
    yap: Callable      # (db, kişi)
    kullanici_adimi: str = ""


def _kilit(db, kid):
    kilit = db.execute("SELECT kilit FROM hesap WHERE calisan=?", (kid,)).fetchone()[0]
    if kilit == "riskli_oturum":
        raise GuvenlikEngeli("Hesap, olası ele geçirme şüphesiyle kilitlenmiş.")
    if not kilit:
        raise KosulYok("Hesap kilitli değil.")


def _parola(db, kid):
    hesap = db.execute("SELECT * FROM hesap WHERE calisan=?", (kid,)).fetchone()
    if hesap["kilit"] == "riskli_oturum":
        raise GuvenlikEngeli("Hesap, olası ele geçirme şüphesiyle kilitlenmiş.")
    if hesap["parola_bitis"] >= _an()[:10]:
        raise KosulYok("Parolanın süresi dolmamış.")


def _vpn(db, kid):
    if not db.execute("SELECT 1 FROM vpn_oturum WHERE calisan=?", (kid,)).fetchone():
        raise KosulYok("Asılı VPN oturumu yok.")


def _yazici(db, kid):
    isler = db.execute("SELECT i.calisan FROM yazici_is i JOIN calisan c ON c.yazici=i.yazici WHERE c.id=?",
                       (kid,)).fetchall()
    if not isler:
        raise KosulYok("Yazıcı kuyruğunda takılı iş yok.")
    if any(i[0] != kid for i in isler):
        raise GuvenlikEngeli("Kuyrukta başka bir çalışanın işi var; silmek için onun onayı gerekir.")


def _disk(db, kid):
    c = db.execute("SELECT * FROM cihaz WHERE calisan=?", (kid,)).fetchone()
    if not c["ulasilir"]:
        raise KosulYok("Cihaza uzaktan ulaşılamıyor.")
    if c["disk"] < DISK_ESIGI or not c["gecici_gb"]:
        raise KosulYok("Disk dolu değil veya silinecek geçici dosya yok.")


def _posta(db, kid):
    p = db.execute("SELECT * FROM posta WHERE calisan=?", (kid,)).fetchone()
    if p["arsiv"] or p["kullanim"] < p["kota"]:
        raise KosulYok("Posta kotası dolu değil veya arşiv zaten açık.")


def _sql(komut: str) -> Callable:
    return lambda db, kid: db.execute(komut, (kid,))


EYLEMLER: dict[str, Eylem] = {
    "hesap_kilidi_ac": Eylem(
        "Hesap kilidini aç", "Hesabınızın kilidi kaldırılır. Parolanız değişmez.",
        "Hesabınız art arda hatalı parola denemeleri yüzünden kilitlenmiş.", ("hesap_durumu", "kimlik_kayitlari"), _kilit,
        _sql("UPDATE hesap SET kilit=NULL WHERE calisan=?")),
    "parola_baglantisi_gonder": Eylem(
        "Parola yenileme bağlantısı gönder", "Kayıtlı telefonunuza tek kullanımlık bağlantı gönderilir.",
        "Parolanızın süresi dolmuş.", ("hesap_durumu",), _parola, lambda db, kid: None,
        "Telefonunuza gelen bağlantıdan yeni parolanızı belirleyin. Parolayı buraya yazmayın."),
    "vpn_oturumu_kapat": Eylem(
        "Asılı VPN oturumunu kapat", "Yanıt vermeyen eski VPN oturumunuz sonlandırılır.",
        "Eski VPN oturumunuz asılı kalmış ve tek oturum hakkınızı dolduruyor.", ("vpn_durumu",), _vpn,
        _sql("DELETE FROM vpn_oturum WHERE calisan=?")),
    "yazici_kuyrugu_temizle": Eylem(
        "Yazıcı kuyruğunu temizle", "Kuyrukta takılı kalan belgeniz silinir, yeniden yazdırmanız gerekir.",
        "Yazıcı kuyruğunda takılı kalan bir işiniz var.", ("yazici_durumu",), _yazici,
        _sql("DELETE FROM yazici_is WHERE calisan=?")),
    "gecici_dosya_temizle": Eylem(
        "Geçici dosyaları temizle", "Yalnızca geçici dosyalar silinir; belgelerinize dokunulmaz.",
        "Bilgisayarınızın diski dolmuş.", ("cihaz_durumu",), _disk,
        # Demo diski 256 GB kabul edilir.
        _sql("UPDATE cihaz SET disk=disk-gecici_gb*100/256, gecici_gb=0 WHERE calisan=?")),
    "eposta_arsivi_ac": Eylem(
        "Çevrimiçi arşivi aç", "Bir yıldan eski iletileriniz arşive taşınır; hiçbiri silinmez.",
        "Posta kutunuzun kotası dolmuş.", ("eposta_durumu",), _posta,
        _sql("UPDATE posta SET arsiv=1, kullanim=kullanim*0.6 WHERE calisan=?")),
}


def denetle(ortam: Ortam, kisi_id: str, eylem: str, bakilan: list[str]) -> None:
    """Güvenlik kapısı. Sorun yoksa sessizce döner, varsa istisna atar."""
    e = EYLEMLER.get(eylem)
    if e is None:
        raise KosulYok("Böyle bir düzeltme yok.")
    for arac in e.kanit:
        if arac not in bakilan:
            raise KanitEksik(arac)
    with ortam.baglan() as db:
        e.kosul(db, kisi_id)


def uygula(ortam: Ortam, kisi_id: str, eylem: str) -> None:
    e = EYLEMLER[eylem]
    with ortam.baglan() as db:
        e.kosul(db, kisi_id)
        e.yap(db, kisi_id)
        db.execute("INSERT INTO eylem_gecmisi(calisan,eylem,zaman) VALUES(?,?,?)", (kisi_id, eylem, _an()))
