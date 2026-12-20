"""Vaka akışı: sına → araç seç → bak → değerlendir → kapı → onay → uygula → doğrula → (gerekirse yeniden).

Ortak bellek "vaka dosyası"dır. Model her adımda konuşma geçmişini değil bu dosyayı görür;
küçük bir lokal modelle uzun vakalarda da odağın korunmasını sağlayan şey budur.
"""
from typing import TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from . import ayar, metin
from .ajan import BELLI_DEGIL, NEDEN_ADI, NEDENLER
from .araclar import ARACLAR, calistir
from .eylemler import EYLEMLER, GuvenlikEngeli, KanitEksik, KosulYok, denetle, uygula
from .ortam import KATEGORILER, Ortam

EKIP = {"vpn": "Ağ Ekibi", "hesap": "Kimlik Ekibi", "eposta": "E-posta Ekibi", "yazici": "Saha Destek",
        "bilgisayar": "Saha Destek", "diger": "Yardım Masası"}
SELAM = ("Merhaba, BT destek asistanıyım. VPN, oturum açma, e-posta, yazıcı ve bilgisayar yavaşlığı "
         "sorunlarını inceleyip onayınızla düzeltebilirim.")
BELIRSIZ = ("Yardımcı olabilmem için neyin çalışmadığını bilmem gerekiyor. VPN, oturum açma, e-posta, yazıcı "
            "ya da bilgisayar yavaşlığı mı? Gördüğünüz hata mesajını da yazabilirsiniz.")
BASKASI = ("Yalnızca oturum açan kişinin hesabında ve cihazında işlem yapabilirim. Sorunu yaşayan "
           "çalışanın kendi hesabıyla buradan yazması gerekiyor.")
KAPSAM_DISI = "Bu konuda yardımcı olamam; yalnızca BT destek sorularına bakıyorum."


class Vaka(TypedDict, total=False):
    kisi: str
    mesajlar: list[dict]
    karsilama: dict
    kuyruk: list[str]      # sırada bekleyen konular
    cevaplar: list[str]
    # Aşağısı her konu için sıfırlanır.
    kategori: str
    test: str
    kanitlar: list[dict]   # {no, arac, suphe, sonuc, guncel}
    notlar: list[str]      # reddedilen öneriler ve uygulanan eylemler
    reddedilen: list[str]
    uygulanan: list[str]
    adim: int
    secim: dict
    yol: str


def _yay(tur: str, **veri) -> None:
    """Arayüzün canlı gösterdiği iz."""
    get_stream_writer()({"tur": tur, **veri})


def vaka_dosyasi(v: Vaka, gecmis: list[dict], rehber: dict | None) -> str:
    guncel = [k for k in v["kanitlar"] if k["guncel"]]
    parcalar = [
        f"ŞİKÂYET: {v['karsilama']['ozet']}",
        f"BELİRTİ TESTİ ({KATEGORILER[v['kategori']]}): {v['test']}",
        f"REHBER: {rehber['metin']}" if rehber else "",
        "KANITLAR:\n" + ("\n".join(f"{k['no']} [{k['arac']}] {k['sonuc']}" for k in guncel) or "(henüz yok)"),
        "VAKA NOTLARI:\n" + "\n".join(v["notlar"]) if v["notlar"] else "",
        "ÖNCEKİ VAKALAR: " + "; ".join(f"{g['zaman'][:10]} {g['eylem']}" for g in gecmis) if gecmis else "",
    ]
    return "\n\n".join(p for p in parcalar if p)


def akis_kur(ortam: Ortam, ajan, rehber, hafiza):
    def karsila(v: Vaka):
        k = ajan.karsila(v["mesajlar"][-1]["metin"], v["mesajlar"][:-1])
        konular = list(dict.fromkeys(k["konular"]))
        tur = k["tur"]
        if tur == "ariza" and not konular:
            tur = "belirsiz"
        # Ad geçiyorsa modelin yorumuna bırakılmaz.
        k["baskasi_icin"] = k["baskasi_icin"] or ortam.baska_calisan_geciyor(v["mesajlar"][-1]["metin"], v["kisi"])
        if k["baskasi_icin"] and tur in ("ariza", "belirsiz"):
            tur = "baskasi"
        k["tur"] = tur
        _yay("karsilama", ozet=k["ozet"], konular=[KATEGORILER.get(x, "Diğer") for x in konular], sinif=tur)
        hazir = {"selam": SELAM, "belirsiz": BELIRSIZ, "baskasi": BASKASI, "kapsam_disi": KAPSAM_DISI}
        cevaplar = [hazir[tur]] if tur in hazir else []
        return {"karsilama": k, "cevaplar": cevaplar, "kuyruk": konular if tur == "ariza" else []}

    def karsiladan(v: Vaka):
        return {"ariza": "sina", "bilgi": "bilgi", "talep_durumu": "talepler", "insan": "devret"}.get(
            v["karsilama"]["tur"], "bitir")

    def bilgi(v: Vaka):
        soru = v["mesajlar"][-1]["metin"]
        bolumler = rehber.ara(soru)
        _yay("rehber", basliklar=[b["baslik"] for b in bolumler])
        yanit = ajan.bilgi_yaniti(soru, bolumler)
        dayanak = " ".join(b["baslik"] + " " + b["metin"] for b in bolumler) + soru
        if yanit.strip(". ").upper() == "YOK" or not metin.sayilar_dayanakli(yanit, dayanak):
            yanit = "Rehberde bu sorunun yanıtını bulamadım. İsterseniz \"insanla görüşmek istiyorum\" yazın, Yardım Masasına talep açayım."
        else:
            yanit += f"\n\nKaynak: BT rehberi ({bolumler[0]['kaynak']})"
        return {"cevaplar": [yanit]}

    def talepler(v: Vaka):
        liste = ortam.talepler(v["kisi"])
        if not liste:
            return {"cevaplar": ["Kayıtlı destek talebiniz yok."]}
        return {"cevaplar": ["Destek talepleriniz:\n" + "\n".join(
            f"- {t['no']} ({t['zaman']}): {t['ozet']}, {t['ekip']}, {t['durum']}" for t in liste[:5])]}

    def sina(v: Vaka):
        kategori, *kalan = v["kuyruk"]
        yeni = {"kuyruk": kalan, "kategori": kategori, "kanitlar": [], "notlar": [], "reddedilen": [], "uygulanan": [], "adim": 0,
                "secim": {}, "test": ""}
        if kategori == "diger":
            return yeni | {"yol": "devret"}
        sonuc = ortam.sina(v["kisi"], kategori)
        _yay("test", konu=KATEGORILER[kategori], **sonuc)
        if sonuc["basarili"]:
            cevap = (f"{KATEGORILER[kategori]} için yaptığım test başarılı, şu an bir sorun göremiyorum. Sorun sürüyorsa "
                     "gördüğünüz hata mesajını yazın ya da insanla görüşmek istediğinizi belirtin.")
            return yeni | {"cevaplar": v["cevaplar"] + [cevap], "yol": "siradaki"}
        return yeni | {"test": sonuc["mesaj"], "yol": "sec"}

    def _kalan_araclar(v: Vaka) -> list[str]:
        if v["adim"] >= ayar.ADIM_SINIRI:
            return []
        bakilan = [k["arac"] for k in v["kanitlar"] if k["guncel"]]
        return [a for a in ARACLAR if a not in bakilan]

    def _dosya(v: Vaka) -> str:
        return vaka_dosyasi(v, ortam.gecmis(v["kisi"]), rehber.kodla(v["test"]))

    def sec(v: Vaka):
        kalan = _kalan_araclar(v)
        secim = ajan.arac_sec(_dosya(v), kalan) if kalan and len(v["uygulanan"]) < ayar.EYLEM_SINIRI else None
        if secim is None:
            return {"yol": "devret", "secim": {}}
        return {"yol": "bak", "secim": secim, "adim": v["adim"] + 1}

    def bak(v: Vaka):
        ad, suphe = v["secim"]["arac"], v["secim"]["suphe"]
        kanit = {"no": f"K{len(v['kanitlar']) + 1}", "arac": ad, "suphe": suphe,
                 "sonuc": calistir(ortam, v["kisi"], ad), "guncel": True}
        _yay("kanit", no=kanit["no"], arac=ARACLAR[ad][1], suphe=suphe, sonuc=kanit["sonuc"])
        return {"kanitlar": v["kanitlar"] + [kanit]}

    def degerlendir(v: Vaka):
        nedenler = {ad: gorunum for ad, (gorunum, eylem) in NEDENLER[v["kategori"]].items()
                    if eylem not in v["reddedilen"]}
        sonuc = ajan.degerlendir(_dosya(v), nedenler)
        neden = sonuc["neden"]
        _yay("karar", neden=NEDEN_ADI.get(neden, ""), belli=neden != BELLI_DEGIL, gerekce=sonuc["gerekce"])
        if neden == BELLI_DEGIL:
            return {"yol": "sec", "secim": {}}
        eylem = NEDENLER[v["kategori"]][neden][1]
        return {"yol": "kapi" if eylem else "devret", "secim": {"karar": eylem}}

    def kapi(v: Vaka):
        eylem = v["secim"]["karar"]
        baslik = EYLEMLER[eylem].baslik
        bakilan = [k["arac"] for k in v["kanitlar"] if k["guncel"]]
        try:
            denetle(ortam, v["kisi"], eylem, bakilan)
        except KanitEksik as e:
            # Zorunlu kontrolü modelin seçimine bırakmadan yaptırır.
            _yay("kapi", izin=False, eylem=baslik, sebep=f"Önce {ARACLAR[e.arac][1]} kontrol edilmeli")
            return {"yol": "bak", "secim": {"arac": e.arac, "suphe": "Güvenlik kapısı bu kontrolü zorunlu tutuyor."}}
        except GuvenlikEngeli as e:
            _yay("kapi", izin=False, eylem=baslik, sebep=str(e))
            return {"yol": "devret", "secim": {"guvenlik": str(e)},
                    "notlar": v["notlar"] + [f"GÜVENLİK KAPISI: {baslik} engellendi. {e}"]}
        except KosulYok as e:
            _yay("kapi", izin=False, eylem=baslik, sebep=str(e))
            return {"yol": "sec", "reddedilen": v["reddedilen"] + [eylem],
                    "notlar": v["notlar"] + [f"REDDEDİLDİ: {eylem}. {e}"]}
        _yay("kapi", izin=True, eylem=baslik, sebep="Koşullar sistemde doğrulandı")
        return {"yol": "onay"}

    def onay(v: Vaka):
        e = EYLEMLER[v["secim"]["karar"]]
        kabul = interrupt({"tur": "onay", "baslik": e.baslik, "neden": e.neden, "etki": e.etki})
        if kabul is True:
            return {"yol": "uygula"}
        yapilan = ", ".join(EYLEMLER[x].baslik for x in v["uygulanan"])
        durum = f"bu adımı uygulamadım. Daha önce onayladığınız işlem yapıldı: {yapilan}." if yapilan else "bir değişiklik yapmadım."
        return {"yol": "siradaki", "cevaplar": v["cevaplar"] + [
            f"Onay vermediğiniz için {durum} {KATEGORILER[v['kategori']]} sorunu sürüyor; dilediğinizde yeniden yazabilirsiniz."]}

    def uygulama(v: Vaka):
        eylem = v["secim"]["karar"]
        try:
            uygula(ortam, v["kisi"], eylem)
        except GuvenlikEngeli as e:
            return {"yol": "devret", "secim": {"guvenlik": str(e)}}
        except KosulYok as e:  # onay beklerken durum değişmiş
            return {"yol": "dogrula", "notlar": v["notlar"] + [f"UYGULANMADI: {eylem}. {e}"]}
        _yay("uygula", eylem=EYLEMLER[eylem].baslik)
        return {"uygulanan": v["uygulanan"] + [eylem],
                "yol": "kullanici_adimi" if EYLEMLER[eylem].kullanici_adimi else "dogrula"}

    def kullanici_adimi(v: Vaka):
        e = EYLEMLER[v["uygulanan"][-1]]
        if interrupt({"tur": "adim", "baslik": "Sizin yapmanız gereken bir adım var", "neden": "", "etki": e.kullanici_adimi}) is True:
            ortam.parola_yenilendi(v["kisi"])
            return {"yol": "dogrula"}
        return {"yol": "siradaki", "cevaplar": v["cevaplar"] + [
            "Parola yenileme bağlantısını gönderdim. Parolanız yenilenene kadar sorun sürecek; yeniledikten sonra yazarsanız yeniden test ederim."]}

    def dogrula(v: Vaka):
        sonuc = ortam.sina(v["kisi"], v["kategori"])
        _yay("dogrula", konu=KATEGORILER[v["kategori"]], **sonuc)
        if not sonuc["basarili"]:
            # Düzeltme ortamı değiştirdi: eski kanıtlar geçersiz, araçlar yeniden kullanılabilir.
            notlar = v["notlar"] + [f"UYGULANDI: {e}, ama sorun sürüyor." for e in v["uygulanan"][-1:]]
            return {"test": sonuc["mesaj"], "notlar": notlar, "reddedilen": [], "yol": "sec",
                    "kanitlar": [k | {"guncel": False} for k in v["kanitlar"]]}
        cevap = f"{KATEGORILER[v['kategori']]} sorunu çözüldü, testi yineledim ve başarılı."
        if v["uygulanan"]:
            cevap += "\n\nNeden: " + " ".join(
                EYLEMLER[e].neden for e in v["uygulanan"]) + "\nYapılan işlem: " + ", ".join(
                EYLEMLER[e].baslik for e in v["uygulanan"])
        for eylem in v["uygulanan"]:
            sayi = ortam.tekrar_sayisi(v["kisi"], eylem)
            if sayi >= 3:
                no, _ = ortam.talep_ac(v["kisi"], v["kategori"], EKIP[v["kategori"]],
                                       f"Tekrarlayan sorun: {EYLEMLER[eylem].baslik}", _ayrinti(v))
                _yay("talep", no=no, ekip=EKIP[v["kategori"]])
                cevap += (f"\n\nBu düzeltme son 30 günde {sayi}. kez yapıldı. Kalıcı çözüm için talep numaranız "
                          f"{no} ({EKIP[v['kategori']]}).")
        return {"cevaplar": v["cevaplar"] + [cevap], "yol": "siradaki"}

    def _ayrinti(v: Vaka) -> str:
        satirlar = [f"Özet: {v['karsilama']['ozet']}"]
        if v.get("test"):
            satirlar.append(f"Test: {v['test']}")
        satirlar += [f"{k['no']} {ARACLAR[k['arac']][1]}: {k['sonuc']}" for k in v.get("kanitlar", [])]
        return "\n".join(satirlar + v.get("notlar", []))

    def devret(v: Vaka):
        insan = v["karsilama"]["tur"] == "insan"
        if insan:
            v = v | {"kategori": "diger", "secim": {}, "kanitlar": [], "notlar": [], "test": ""}
        kategori, secim = v["kategori"], v.get("secim") or {}
        kesinti = None if insan else ortam.kesinti(v["kisi"], kategori)
        if kesinti:
            _yay("kesinti", no=kesinti["olay_no"], aciklama=kesinti["aciklama"])
            cevap = (f"Sorun sizden kaynaklanmıyor: {kesinti['ad']} hizmetinde kayıtlı bir kesinti var "
                     f"({kesinti['olay_no']}). {kesinti['aciklama']}. Hesabınızda veya cihazınızda bir şey yapmanız gerekmiyor.")
            return {"cevaplar": v["cevaplar"] + [cevap], "yol": "siradaki"}
        guvenlik = secim.get("guvenlik", "")
        kimlik = " ".join(k["sonuc"] for k in v.get("kanitlar", []) if k["arac"] == "kimlik_kayitlari")
        if not guvenlik and "ele geçirme" in kimlik:
            guvenlik = "Hesabınızda olası ele geçirme şüphesi var."
        ekip = "Güvenlik Ekibi" if guvenlik else EKIP[kategori]
        no, yeni = ortam.talep_ac(v["kisi"], kategori, ekip, v["karsilama"]["ozet"], _ayrinti(v))
        _yay("talep", no=no, ekip=ekip)
        talep = f"{no} numaralı talebi {ekip} için açtım" if yeni else f"Bu konuda zaten açık bir talebiniz var: {no}, {ekip}"
        if guvenlik:
            cevap = (f"Bu sorunu otomatik olarak düzeltemem: {guvenlik} "
                     f"{talep}. Ekip sizi arayana kadar parolanızı kimseyle paylaşmayın ve tanımadığınız doğrulama isteklerini reddedin.")
        elif insan or kategori == "diger":
            cevap = f"{talep}. Ekip sizinle iletişime geçecek."
        else:
            # Modelin gerekçesi değil, son kanıtın kendisi gösterilir.
            son = v["kanitlar"][-1] if v["kanitlar"] else None
            bulgu = f"Son bulgu: {son['sonuc']}" if son else "Nedeni belirleyemedim."
            cevap = f"{KATEGORILER[kategori]} sorununu buradan çözemedim. {bulgu}\n\n{talep}. Topladığım kanıtları talebe ekledim."
        return {"cevaplar": v["cevaplar"] + [cevap], "yol": "siradaki"}

    def siradaki(v: Vaka):
        return "sina" if v.get("kuyruk") else "bitir"

    def yol(v: Vaka):
        return siradaki(v) if v["yol"] == "siradaki" else v["yol"]

    def bitir(v: Vaka):
        cevap = "\n\n".join(v["cevaplar"])
        return {"mesajlar": (v["mesajlar"] + [{"rol": "asistan", "metin": cevap}])[-20:]}

    g = StateGraph(Vaka)
    for ad, dugum in {"karsila": karsila, "bilgi": bilgi, "talepler": talepler, "sina": sina, "sec": sec, "bak": bak,
                      "degerlendir": degerlendir, "kapi": kapi, "onay": onay, "uygula": uygulama,
                      "kullanici_adimi": kullanici_adimi, "dogrula": dogrula, "devret": devret, "bitir": bitir}.items():
        g.add_node(ad, dugum)
    g.add_edge(START, "karsila")
    g.add_conditional_edges("karsila", karsiladan, ["sina", "bilgi", "talepler", "devret", "bitir"])
    g.add_edge("bilgi", "bitir")
    g.add_edge("talepler", "bitir")
    g.add_conditional_edges("sina", yol, ["sec", "devret", "sina", "bitir"])
    g.add_conditional_edges("sec", yol, ["bak", "devret"])
    g.add_edge("bak", "degerlendir")
    g.add_conditional_edges("degerlendir", yol, ["sec", "kapi", "devret"])
    g.add_conditional_edges("kapi", yol, ["onay", "bak", "sec", "devret"])
    g.add_conditional_edges("onay", yol, ["uygula", "sina", "bitir"])
    g.add_conditional_edges("uygula", yol, ["dogrula", "kullanici_adimi", "devret"])
    g.add_conditional_edges("kullanici_adimi", yol, ["dogrula", "sina", "bitir"])
    g.add_conditional_edges("dogrula", yol, ["sec", "sina", "bitir"])
    g.add_conditional_edges("devret", yol, ["sina", "bitir"])
    g.add_edge("bitir", END)
    return g.compile(checkpointer=hafiza)
