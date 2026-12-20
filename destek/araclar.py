"""Teşhis ajanının okuma araçları. Hiçbiri veri değiştirmez.

Kimin bilgisine bakılacağı araç parametresi değildir; oturumdan gelir. Model başka bir
çalışanın bilgisini isteyemez.
"""
from datetime import date
from typing import Callable

from .ortam import AracHatasi, Ortam


def hesap_durumu(o: Ortam, kid: str) -> str:
    h = o.tek("SELECT * FROM hesap WHERE calisan=?", kid)
    kalan = (date.fromisoformat(h["parola_bitis"]) - date.today()).days
    parola = f"parola geçerli, {kalan} gün kaldı" if kalan >= 0 else f"parola süresi {-kalan} gün önce DOLMUŞ"
    return f"Hesap {'KİLİTLİ' if h['kilit'] else 'kilitli değil'}; {parola}."


def kimlik_kayitlari(o: Ortam, kid: str) -> str:
    satirlar = o.hepsi("SELECT * FROM gunluk WHERE calisan=? ORDER BY zaman", kid)
    return "\n".join(f"{s['zaman']} {s['metin']}" for s in satirlar) or "Son 7 günde olağan dışı oturum kaydı yok."


def vpn_durumu(o: Ortam, kid: str) -> str:
    gecit = o.kisi(kid)["gecit"]
    oturum = o.tek("SELECT * FROM vpn_oturum WHERE calisan=?", kid)
    if oturum:
        return (f"Geçit: {gecit}. Açık oturum 1/1 (sınır DOLU): {oturum['cihaz']}, {oturum['baslangic']} "
                "tarihinden beri veri akışı yok, ASILI oturum.")
    return f"Geçit: {gecit}. Açık oturum 0/1, asılı oturum yok."


def servis_durumu(o: Ortam, kid: str) -> str:
    gecit = o.kisi(kid)["gecit"]
    satirlar = []
    for s in o.hepsi("SELECT * FROM servis"):
        if s["kategori"] == "vpn" and s["ad"] != gecit:
            continue
        satirlar.append(f"{s['ad']}: " + ("çalışıyor" if s["calisiyor"] else f"KESİNTİ {s['olay_no']}, {s['aciklama']}"))
    return "; ".join(satirlar) + "."


def cihaz_durumu(o: Ortam, kid: str) -> str:
    c = o.tek("SELECT * FROM cihaz WHERE calisan=?", kid)
    if not c["ulasilir"]:
        raise AracHatasi(f"{c['ad']} yönetim ajanına ulaşılamıyor")
    return f"{c['ad']}: disk %{c['disk']} dolu, bunun {c['gecici_gb']} GB'ı silinebilir geçici dosya."


def eposta_durumu(o: Ortam, kid: str) -> str:
    p = o.tek("SELECT * FROM posta WHERE calisan=?", kid)
    doluluk = "kota DOLU" if p["kullanim"] >= p["kota"] else "kotada yer var"
    return f"Posta kutusu {p['kullanim']:g}/{p['kota']:g} GB ({doluluk}), çevrimiçi arşiv {'açık' if p['arsiv'] else 'kapalı'}."


def yazici_durumu(o: Ortam, kid: str) -> str:
    y = o.tek("SELECT y.* FROM yazici y JOIN calisan c ON c.yazici=y.kod WHERE c.id=?", kid)
    isler = o.hepsi("SELECT * FROM yazici_is WHERE yazici=?", y["kod"])
    kagit = "KÂĞIT YOK" if y["durum"] == "kagit_yok" else "donanım hazır"
    kuyruk = "kuyruk boş"
    if isler:
        kimin = "sizin" if all(i["calisan"] == kid for i in isler) else "başka bir çalışanın"
        kuyruk = f"kuyrukta TAKILI iş var: {isler[0]['belge'] if kimin == 'sizin' else 'belge adı gizli'} ({kimin})"
    return f"{y['kod']} ({y['konum']}): {kagit}, {kuyruk}."


ARACLAR: dict[str, tuple[Callable[[Ortam, str], str], str, str]] = {
    "hesap_durumu": (hesap_durumu, "Hesap durumu", "Hesap kilitli mi, parola süresi dolmuş mu?"),
    "kimlik_kayitlari": (kimlik_kayitlari, "Kimlik kayıtları", "Oturum açma kayıtları: hesabın NEDEN kilitlendiğini gösterir."),
    "vpn_durumu": (vpn_durumu, "VPN oturumları", "Açık veya asılı kalmış VPN oturumu var mı?"),
    "servis_durumu": (servis_durumu, "Servis durumu", "Kurum servislerinde (VPN geçidi, e-posta, yazdırma) kesinti var mı?"),
    "cihaz_durumu": (cihaz_durumu, "Cihaz durumu", "Dizüstünün disk doluluğu ve geçici dosyaları."),
    "eposta_durumu": (eposta_durumu, "Posta kutusu", "Posta kutusu kotası ve arşiv durumu."),
    "yazici_durumu": (yazici_durumu, "Yazıcı durumu", "Yazıcının kâğıt, donanım ve kuyruk durumu."),
}


def calistir(ortam: Ortam, kisi_id: str, arac: str) -> str:
    """Aracı çalıştırır. Araç hatası akışı durdurmaz, kanıt olarak kaydedilir."""
    try:
        return ARACLAR[arac][0](ortam, kisi_id)
    except AracHatasi as hata:
        return f"ARAÇ YANIT VERMEDİ: {hata}. Bu kaynaktan bilgi alınamadı."
