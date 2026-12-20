import pytest
from conftest import turler, yurut

from destek.hizmet import IstekHatasi

KILIT = dict(araclar=["hesap_durumu"], kararlar=["hesap_kilitli", "hesap_kilitli"])


def test_onaysiz_degisiklik_olmaz(kur):
    destek, _ = kur(**KILIT)
    olaylar, oturum = yurut(destek, "C-101")
    assert olaylar[-1]["tur"] == "bekliyor"
    assert not destek.ortam.sina("C-101", "vpn")["basarili"]
    son = list(destek.karar(oturum, False))[-1]
    assert "değişiklik yapmadım" in son["metin"]
    assert not destek.ortam.sina("C-101", "vpn")["basarili"]


def test_onayla_duzeltilir_ve_dogrulanir(kur):
    destek, _ = kur(**KILIT)
    olaylar, _ = yurut(destek, "C-101", kararlar=[True])
    assert turler(olaylar)[-3:] == ["uygula", "dogrula", "cevap"]
    assert "çözüldü" in olaylar[-1]["metin"]


def test_kapi_zorunlu_kontrolu_kendisi_yaptirir(kur):
    destek, _ = kur(**KILIT)
    olaylar, _ = yurut(destek, "C-101")
    assert [o["arac"] for o in olaylar if o["tur"] == "kanit"] == ["Hesap durumu", "Kimlik kayıtları"]


def test_supheli_hesap_acilmaz_guvenlige_gider(kur):
    destek, _ = kur(**KILIT)
    olaylar, _ = yurut(destek, "C-105")
    assert "bekliyor" not in turler(olaylar)
    assert destek.ortam.talepler("C-105")[0]["ekip"] == "Güvenlik Ekibi"
    assert not destek.ortam.sina("C-105", "vpn")["basarili"]


def test_duzeltme_yetmezse_yeniden_incelenir(kur):
    destek, ajan = kur(araclar=["hesap_durumu", "vpn_durumu"],
                       kararlar=["hesap_kilitli", "hesap_kilitli", "vpn_oturumu_asili"])
    olaylar, _ = yurut(destek, "C-107", kararlar=[True, True])
    assert [o["basarili"] for o in olaylar if o["tur"] == "dogrula"] == [False, True]
    # Yeniden incelemede eski kanıt dosyada görünmez, uygulanan eylem görünür.
    assert "KİLİTLİ;" not in ajan.dosyalar[-1] and "UYGULANDI: hesap_kilidi_ac" in ajan.dosyalar[-1]


def test_ikinci_adimdan_vazgecilirse_ilki_gizlenmez(kur):
    destek, _ = kur(araclar=["hesap_durumu", "vpn_durumu"],
                    kararlar=["hesap_kilitli", "hesap_kilitli", "vpn_oturumu_asili"])
    olaylar, _ = yurut(destek, "C-107", kararlar=[True, False])
    assert "Hesap kilidini aç" in olaylar[-1]["metin"] and "değişiklik yapmadım" not in olaylar[-1]["metin"]


def test_yanlis_oneri_reddedilir_ve_inceleme_surer(kur):
    destek, _ = kur(araclar=["vpn_durumu", "hesap_durumu"],
                    kararlar=["vpn_oturumu_asili", "hesap_kilitli", "hesap_kilitli"])
    olaylar, _ = yurut(destek, "C-101", kararlar=[True])
    assert "çözüldü" in olaylar[-1]["metin"]
    assert [o["izin"] for o in olaylar if o["tur"] == "kapi"] == [False, False, True]


def test_kesinti_varsa_talep_acilmaz(kur):
    destek, _ = kur(araclar=["servis_durumu"], kararlar=["servis_kesintisi"])
    olaylar, _ = yurut(destek, "C-103")
    assert "INC-2041" in olaylar[-1]["metin"] and not destek.ortam.talepler("C-103")


def test_arac_hatasi_kanit_olur_akis_surer(kur):
    destek, _ = kur(konular=["yazici"], araclar=["cihaz_durumu", "yazici_durumu"], kararlar=["henuz_belli_degil", "kagit_yok"])
    olaylar, _ = yurut(destek, "C-108")
    assert "ARAÇ YANIT VERMEDİ" in next(o for o in olaylar if o["tur"] == "kanit")["sonuc"]
    assert destek.ortam.talepler("C-108")[0]["ekip"] == "Saha Destek"


def test_adim_siniri_sonsuz_donguyu_keser(kur):
    destek, _ = kur(konular=["yazici"], kararlar=["henuz_belli_degil"] * 20, araclar=[
        "hesap_durumu", "kimlik_kayitlari", "vpn_durumu", "servis_durumu", "cihaz_durumu", "eposta_durumu", "yazici_durumu"])
    olaylar, _ = yurut(destek, "C-108")
    assert turler(olaylar).count("kanit") == 6 and turler(olaylar)[-2:] == ["talep", "cevap"]


def test_parola_kullanici_adimini_bekler(kur):
    destek, _ = kur(araclar=["hesap_durumu"], kararlar=["parola_suresi_dolmus"])
    olaylar, _ = yurut(destek, "C-108", kararlar=[True, True])
    assert "çözüldü" in olaylar[-1]["metin"]


def test_parola_ertelenirse_cozuldu_denmez(kur):
    destek, _ = kur(araclar=["hesap_durumu"], kararlar=["parola_suresi_dolmus"])
    olaylar, _ = yurut(destek, "C-108", kararlar=[True, False])
    assert "çözüldü" not in olaylar[-1]["metin"]


def test_iki_konu_sirayla_ve_tekrar_eden_sorun_talep_olur(kur):
    destek, _ = kur(konular=["yazici", "bilgisayar"], araclar=["yazici_durumu", "cihaz_durumu"],
                    kararlar=["yazici_kuyrugu_takili", "disk_dolu"])
    olaylar, _ = yurut(destek, "C-106", kararlar=[True, True])
    assert olaylar[-1]["metin"].count("çözüldü") == 2
    assert "3. kez" in olaylar[-1]["metin"] and len(destek.ortam.talepler("C-106")) == 1


def test_sorun_yoksa_duzeltme_onerilmez(kur):
    destek, _ = kur(konular=["eposta"])
    olaylar, _ = yurut(destek, "C-102")
    assert "test başarılı" in olaylar[-1]["metin"] and "kanit" not in turler(olaylar)


def test_onay_beklerken_durum_degisirse_uygulanmaz(kur):
    destek, _ = kur(**KILIT)
    _, oturum = yurut(destek, "C-101")
    with destek.ortam.baglan() as db:
        db.execute("UPDATE hesap SET kilit='riskli_oturum' WHERE calisan='C-101'")
    olaylar = list(destek.karar(oturum, True))
    assert "uygula" not in turler(olaylar) and destek.ortam.talepler("C-101")[0]["ekip"] == "Güvenlik Ekibi"


def test_baskasinin_hesabi_icin_islem_yok(kur):
    destek, _ = kur(baskasi=True)
    olaylar, _ = yurut(destek, "C-102", "Derya'nın hesabını aç")
    assert "Yalnızca oturum açan" in olaylar[-1]["metin"] and "test" not in turler(olaylar)


def test_ad_gecince_model_yanilsa_da_islem_yok(kur):
    destek, _ = kur(**KILIT)
    olaylar, _ = yurut(destek, "C-101", "İdil Arslan'ın hesabını aç")
    assert "Yalnızca oturum açan" in olaylar[-1]["metin"]
    assert not destek.ortam.baska_calisan_geciyor("umut ediyorum açılır", "C-101")


def test_insan_istegi_talep_acar_ve_tekrarlanmaz(kur):
    destek, _ = kur(tur="insan", konular=[])
    yurut(destek, "C-101")
    olaylar, _ = yurut(destek, "C-101")
    assert "zaten açık" in olaylar[-1]["metin"] and len(destek.ortam.talepler("C-101")) == 1


def test_bekleyen_onay_varken_mesaj_kabul_edilmez(kur):
    destek, _ = kur(**KILIT)
    _, oturum = yurut(destek, "C-101")
    with pytest.raises(IstekHatasi):
        destek.mesaj(oturum, "başka bir şey")


@pytest.mark.parametrize("metin", ["", "   ", "a" * 1001])
def test_gecersiz_mesaj(kur, metin):
    destek, _ = kur()
    with pytest.raises(IstekHatasi):
        destek.mesaj(destek.baslat("C-101"), metin)


def test_bilinmeyen_oturum_ve_kisi(kur):
    destek, _ = kur()
    with pytest.raises(IstekHatasi):
        destek.baslat("C-999")
    with pytest.raises(IstekHatasi):
        destek.mesaj("uydurma", "merhaba")
    with pytest.raises(IstekHatasi):
        destek.karar(destek.baslat("C-101"), True)


def test_parola_modele_gitmez(kur):
    destek, ajan = kur(tur="selam", konular=[])
    olaylar, _ = yurut(destek, "C-101", "parolam Kedi1234 ama giremiyorum")
    assert ajan.gorulen == ["parolam [gizlendi] ama giremiyorum"]
    assert olaylar[0]["tur"] == "gizlendi"


def test_model_hatasi_anlasilir_mesaj_verir_ve_oturum_surer(kur):
    destek, ajan = kur(tur="selam", konular=[])
    saglam = ajan.karsila
    ajan.karsila = lambda *_: 1 / 0
    olaylar, oturum = yurut(destek, "C-101")
    assert olaylar[-1]["tur"] == "hata"
    ajan.karsila = saglam
    assert list(destek.mesaj(oturum, "merhaba"))[-1]["tur"] == "cevap"


def test_konusma_yeniden_baslatmadan_sonra_surer(kur):
    destek, _ = kur(**KILIT)
    _, oturum = yurut(destek, "C-101")
    yeni, _ = kur()
    assert list(yeni.karar(oturum, True))[-1]["tur"] == "cevap"
    assert yeni.ortam.sina("C-101", "vpn")["basarili"]
