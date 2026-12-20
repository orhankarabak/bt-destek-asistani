"use strict";
const $ = (id) => document.getElementById(id);
const ORNEKLER = ["VPN'e bağlanamıyorum", "E-posta gönderemiyorum", "Yazıcı basmıyor, bilgisayarım da çok yavaş", "Parolam en az kaç karakter olmalı?"];
let oturum = null;
let mesgul = false;
let bekliyor = false;

// Metinler her zaman textContent ile yazılır; kayıtlardan gelen HTML çalışmaz.
function oge(etiket, sinif, metin) {
  const e = document.createElement(etiket);
  if (sinif) e.className = sinif;
  if (metin !== undefined) e.textContent = metin;
  return e;
}

function durumla() {
  const kapali = mesgul || bekliyor || !oturum;
  $("metin").disabled = kapali;
  document.querySelector("#form button").disabled = kapali;
  document.querySelectorAll("#ornekler button").forEach((b) => { b.disabled = kapali; });
  document.querySelectorAll(".karar button").forEach((b) => { b.disabled = mesgul; });
  for (const id of ["kisi", "yeni", "sifirla"]) $(id).disabled = mesgul;
}

function mesajEkle(metin, sinif = "") {
  const m = oge("div", `mesaj ${sinif}`, metin);
  $("mesajlar").append(m);
  m.scrollIntoView({ block: "end" });
  return m;
}

function izEkle(baslik, satirlar = [], sinif = "") {
  $("bos").hidden = true;
  const li = oge("li", sinif);
  li.append(oge("strong", "", baslik));
  for (const [metin, tur] of satirlar) if (metin) li.append(oge("p", tur, metin));
  $("iz").append(li);
  li.scrollIntoView({ block: "nearest" });
}

const IZLER = {
  karsilama: (o) => izEkle("Talep anlaşıldı", [[o.konular.join(", ") || o.ozet]]),
  test: (o) => izEkle(`Belirti testi: ${o.konu}`, [[o.mesaj]], o.basarili ? "iyi" : "kotu"),
  kanit: (o) => izEkle(`${o.no} ${o.arac}`, [[o.suphe, "dusunce"], [o.sonuc]]),
  karar: (o) => izEkle(o.belli ? `Teşhis: ${o.neden}` : "Neden henüz belli değil", [[o.gerekce, "dusunce"]]),
  kapi: (o) => izEkle(`Güvenlik kapısı: ${o.izin ? "uygun" : "durdurdu"}`, [[o.eylem], [o.sebep]], o.izin ? "iyi" : "kotu"),
  uygula: (o) => izEkle("Uygulandı", [[o.eylem]]),
  dogrula: (o) => izEkle(`Yeniden test: ${o.konu}`, [[o.mesaj]], o.basarili ? "iyi" : "kotu"),
  kesinti: (o) => izEkle(`Kayıtlı kesinti ${o.no}`, [[o.aciklama]], "kotu"),
  talep: (o) => izEkle(`Talep açıldı: ${o.no}`, [[o.ekip]]),
  rehber: (o) => izEkle("Rehberde arandı", [[o.basliklar.join(", ")]]),
  gizlendi: (o) => {
    const benim = [...document.querySelectorAll(".mesaj.ben")].pop();
    if (benim) benim.textContent = o.metin;
    izEkle("Parola gizlendi", [["Mesajınızdaki parola kaydedilmedi. Parolanızı kimseyle paylaşmayın."]]);
  },
  cevap: (o) => mesajEkle(o.metin),
  hata: (o) => mesajEkle(o.metin, "hata"),
  bekliyor: (o) => kararSor(o.adim),
};

function kararSor(adim) {
  bekliyor = true;
  const kutu = mesajEkle("", "karar");
  kutu.append(oge("strong", "", adim.baslik));
  for (const satir of [adim.neden, adim.etki]) if (satir) kutu.append(oge("p", "", satir));
  const dugmeler = oge("div");
  const onayMi = adim.tur === "onay";
  for (const [ad, kabul] of [[onayMi ? "Onayla" : "Parolamı yeniledim", true], [onayMi ? "Vazgeç" : "Sonra yapacağım", false]]) {
    const d = oge("button", kabul ? "ana" : "", ad);
    d.type = "button";
    d.onclick = () => {
      dugmeler.replaceWith(oge("p", "", `Yanıtınız: ${ad}`));
      bekliyor = false;
      gonder("/api/karar", { kabul });
    };
    dugmeler.append(d);
  }
  kutu.append(dugmeler);
  kutu.scrollIntoView({ block: "end" });
}

function istek(yol, govde) {
  return fetch(yol, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govde) });
}

async function gonder(yol, govde) {
  mesgul = true;
  durumla();
  const bekleme = mesajEkle("İnceleniyor…");
  try {
    const yanit = await istek(yol, { oturum, ...govde });
    if (!yanit.ok) throw new Error((await yanit.json()).hata);
    const okuyucu = yanit.body.pipeThrough(new TextDecoderStream()).getReader();
    let tampon = "";
    for (;;) {
      const { value, done } = await okuyucu.read();
      if (done) break;
      tampon += value;
      const satirlar = tampon.split("\n");
      tampon = satirlar.pop();
      for (const s of satirlar) {
        const o = JSON.parse(s);
        if (["cevap", "hata", "bekliyor"].includes(o.tur)) bekleme.remove();
        IZLER[o.tur]?.(o);
      }
    }
  } catch (e) {
    mesajEkle(e.message || "Sunucuya ulaşılamadı.", "hata");
  }
  bekleme.remove();
  mesgul = false;
  durumla();
  if (!bekliyor) $("metin").focus();
}

async function basla() {
  oturum = null;
  bekliyor = false;
  $("mesajlar").replaceChildren();
  $("iz").replaceChildren();
  $("bos").hidden = false;
  $("ornekler").hidden = false;
  durumla();
  try {
    const veri = await (await istek("/api/oturum", { kisi: $("kisi").value })).json();
    oturum = veri.oturum;
    mesajEkle(`Merhaba ${veri.kisi.ad}. Ne çalışmıyor? Sorunu test edip nedenini bulacağım, düzeltmeden önce onayınızı alacağım.`);
  } catch {
    mesajEkle("Sunucuya ulaşılamadı.", "hata");
  }
  durumla();
}

function yolla(metin) {
  metin = metin.trim();
  if (!metin || mesgul || bekliyor) return;
  $("ornekler").hidden = true;
  $("iz").replaceChildren();
  mesajEkle(metin, "ben");
  $("metin").value = "";
  gonder("/api/mesaj", { metin });
}

(async () => {
  for (const metin of ORNEKLER) {
    const d = oge("button", "", metin);
    d.type = "button";
    d.onclick = () => yolla(metin);
    $("ornekler").append(d);
  }
  $("form").onsubmit = (e) => { e.preventDefault(); yolla($("metin").value); };
  $("kisi").onchange = basla;
  $("yeni").onclick = basla;
  $("sifirla").onclick = async () => { await istek("/api/sifirla", {}); await basla(); };
  for (const k of await (await fetch("/api/kisiler")).json()) {
    const s = oge("option", "", `${k.ad}, ${k.birim}`);
    s.value = k.id;
    $("kisi").append(s);
  }
  await basla();
})();
