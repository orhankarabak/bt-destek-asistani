import pytest
from starlette.testclient import TestClient

from destek.ajan import NEDEN_ADI, NEDENLER
from destek.araclar import ARACLAR, calistir
from destek.bilgi import Rehber
from destek.eylemler import EYLEMLER, GuvenlikEngeli, KanitEksik, KosulYok, denetle, uygula
from destek.metin import parolayi_gizle, sayilar_dayanakli
from destek.ortam import Ortam
from web.sunucu import uygulama


@pytest.fixture
def ortam(tmp_path):
    return Ortam(tmp_path / "o.db")


@pytest.mark.parametrize("kisi,kod", [("C-101", "VPN-691"), ("C-102", "VPN-619"), ("C-103", "VPN-809"),
                                      ("C-105", "VPN-691"), ("C-107", "VPN-691"), ("C-108", "VPN-691")])
def test_ayni_belirtinin_farkli_kodlari(ortam, kisi, kod):
    assert ortam.sina(kisi, "vpn")["mesaj"].startswith(kod)


@pytest.mark.parametrize("kisi,konu,eylem", [
    ("C-101", "vpn", "hesap_kilidi_ac"), ("C-102", "vpn", "vpn_oturumu_kapat"),
    ("C-104", "eposta", "eposta_arsivi_ac"), ("C-106", "yazici", "yazici_kuyrugu_temizle"),
    ("C-106", "bilgisayar", "gecici_dosya_temizle")])
def test_dogru_duzeltme_testi_gecirir(ortam, kisi, konu, eylem):
    assert not ortam.sina(kisi, konu)["basarili"]
    uygula(ortam, kisi, eylem)
    assert ortam.sina(kisi, konu)["basarili"]


@pytest.mark.parametrize("eylem", EYLEMLER)
def test_kosulu_olmayan_eylem_uygulanmaz(ortam, eylem):
    with pytest.raises(KosulYok):
        uygula(ortam, "C-103", eylem)


def test_kanitsiz_oneri_gecmez(ortam):
    with pytest.raises(KanitEksik):
        denetle(ortam, "C-101", "hesap_kilidi_ac", ["hesap_durumu"])


def test_riskli_hesapta_parola_da_gonderilmez(ortam):
    for eylem in ("hesap_kilidi_ac", "parola_baglantisi_gonder"):
        with pytest.raises(GuvenlikEngeli):
            denetle(ortam, "C-105", eylem, list(ARACLAR))


def test_baskasinin_yazici_isi_silinmez(ortam):
    with ortam.baglan() as db:
        db.execute("UPDATE calisan SET yazici='IST-3K' WHERE id='C-101'")
    with pytest.raises(GuvenlikEngeli):
        uygula(ortam, "C-101", "yazici_kuyrugu_temizle")
    assert "sevkiyat" not in calistir(ortam, "C-101", "yazici_durumu")


def test_her_hata_kodunun_rehberi_var(ortam):
    rehber = Rehber()
    for kisi in ortam.kisiler():
        for konu in NEDENLER:
            sonuc = ortam.sina(kisi["id"], konu)
            assert sonuc["basarili"] or rehber.kodla(sonuc["mesaj"]), sonuc


@pytest.mark.parametrize("metin,gizli", [
    ("parolam Kedi1234", True), ("şifrem: gizli", True), ("parolamı unuttum", False),
    ("parolam çalışmıyor", False), ("şifremi 3 kez denedim", False)])
def test_parola_gizleme(metin, gizli):
    sonuc, bulundu = parolayi_gizle(metin)
    assert bulundu is gizli and ("[gizlendi]" in sonuc) is gizli


def test_her_nedenin_duzeltmesi_tanimli():
    eylemler = {e for konu in NEDENLER.values() for _, e in konu.values() if e}
    assert eylemler == set(EYLEMLER)
    assert {n for konu in NEDENLER.values() for n in konu} == set(NEDEN_ADI)


def test_uydurma_sayi_yakalanir():
    assert sayilar_dayanakli("en az 12 karakter", "12 karakter, 90 gün")
    assert not sayilar_dayanakli("en az 8 karakter", "12 karakter")


def test_web(kur):
    destek, _ = kur(tur="selam", konular=[])
    istemci = TestClient(uygulama(destek))
    assert "BT Destek" in istemci.get("/").text and len(istemci.get("/api/kisiler").json()) == 8
    oturum = istemci.post("/api/oturum", json={"kisi": "C-101"}).json()["oturum"]
    assert "asistanıyım" in istemci.post("/api/mesaj", json={"oturum": oturum, "metin": "selam"}).text
    assert istemci.post("/api/mesaj", json={"oturum": "yok", "metin": "selam"}).status_code == 400
    assert istemci.post("/api/mesaj", content="oturum=1", headers={"content-type": "text/plain"}).status_code == 400
    assert istemci.post("/api/mesaj", content="{", headers={"content-type": "application/json"}).status_code == 400
    assert istemci.get("/", headers={"host": "kotu.example"}).status_code == 400
