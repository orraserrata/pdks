import PizZip from "pizzip";
import Docxtemplater from "docxtemplater";
import { saveAs } from "file-saver";

const KURUM =
  "LULUS ARTISAN FIRIN GIDA SANAYI VE TICARET ANONIM SIRKETI";

const ADRES_MAX = 70;

function formatTrDate(yyyyMmDd) {
  if (!yyyyMmDd) return "";
  const [y, m, d] = yyyyMmDd.split("-");
  return `${d}.${m}.${y}`;
}

/** Uygulamadaki exclusive bitiş → dilekçedeki son izin günü */
function toLastLeaveDay(exclusiveBitisYmd) {
  if (!exclusiveBitisYmd) return "";
  const [y, m, d] = exclusiveBitisYmd.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  dt.setDate(dt.getDate() - 1);
  const yy = dt.getFullYear();
  const mm = String(dt.getMonth() + 1).padStart(2, "0");
  const dd = String(dt.getDate()).padStart(2, "0");
  return `${yy}-${mm}-${dd}`;
}

/**
 * Yıllık izin dilekçesini Word şablonundan üretip indirir.
 * Database'e kayıt yapmaz.
 */
export async function generateYillikIzinBelgesi({
  adSoyad,
  gorev,
  tcKimlik,
  telefon,
  adres,
  baslangic,
  bitis,
  sure,
}) {
  const response = await fetch(`${process.env.PUBLIC_URL || ""}/yillik-izin-dilekcesi.docx`);
  if (!response.ok) {
    throw new Error("İzin dilekçesi şablonu yüklenemedi.");
  }

  const buffer = await response.arrayBuffer();
  const zip = new PizZip(buffer);
  const doc = new Docxtemplater(zip, {
    paragraphLoop: true,
    linebreaks: true,
    delimiters: { start: "{", end: "}" },
    // tire içeren tag'ler (tc-kimlik) için
    parser: (tag) => ({
      get: (scope) => (scope == null ? "" : scope[tag]),
    }),
  });

  const adresClean = String(adres || "").trim().slice(0, ADRES_MAX);

  doc.render({
    kurum: KURUM,
    ad_soyad: adSoyad || "",
    gorev: (gorev || "").trim(),
    "tc-kimlik": String(tcKimlik || "").trim(),
    telefon: String(telefon || "").trim(),
    adres: adresClean,
    baslangic: formatTrDate(baslangic),
    bitis: formatTrDate(toLastLeaveDay(bitis)),
    sure: sure != null ? String(sure) : "",
  });

  const out = doc.getZip().generate({
    type: "blob",
    mimeType:
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  });

  const safeName = (adSoyad || "calisan")
    .trim()
    .replace(/\s+/g, "_")
    .replace(/[^a-zA-Z0-9çÇğĞıİöÖşŞüÜ_-]/g, "");

  saveAs(out, `Yillik_Izin_Dilekcesi_${safeName || "belge"}.docx`);
}

export { ADRES_MAX };
