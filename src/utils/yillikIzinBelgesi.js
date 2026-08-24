import html2pdf from "html2pdf.js";

const KURUM =
  "LULUS ARTISAN FIRIN GIDA SANAYI VE TICARET ANONIM SIRKETI";

const ADRES_MAX = 70;

function formatTrDate(yyyyMmDd) {
  if (!yyyyMmDd) return "";
  const [y, m, d] = yyyyMmDd.split("-");
  return `${d}.${m}.${y}`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Yıllık izin dilekçesini PDF olarak indirir.
 * Tarihler forma girildiği gibi yazılır (İş Başı = seçilen bitiş tarihi).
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
  const adresClean = String(adres || "").trim().slice(0, ADRES_MAX);
  const safeName = (adSoyad || "calisan")
    .trim()
    .replace(/\s+/g, "_")
    .replace(/[^a-zA-Z0-9çÇğĞıİöÖşŞüÜ_-]/g, "");

  const container = document.createElement("div");
  container.style.cssText =
    "position:fixed;left:-10000px;top:0;width:210mm;background:#fff;color:#000;";
  container.innerHTML = `
    <div style="font-family:'Times New Roman',Times,serif;font-size:12pt;line-height:1.45;padding:24px 28px;color:#000;">
      <h1 style="text-align:center;font-size:16pt;letter-spacing:0.5px;margin:0 0 28px;">YILLIK İZİN DİLEKÇESİ</h1>

      <div style="margin:0 0 10px;"><b>Kurum/Kuruluş :</b> ${escapeHtml(KURUM)}</div>
      <div style="margin:0 0 10px;"><b>Adı Soyadı :</b> ${escapeHtml(adSoyad)}</div>
      <div style="margin:0 0 10px;"><b>TC Kimlik Numarası :</b> ${escapeHtml(tcKimlik)}</div>
      <div style="margin:0 0 10px;"><b>Telefon Numarası :</b> ${escapeHtml(telefon)}</div>
      <div style="margin:0 0 10px;"><b>Adres :</b> ${escapeHtml(adresClean)}</div>
      <div style="margin:0 0 10px;"><b>Görevi :</b> ${escapeHtml(gorev)}</div>

      <div style="margin:18px 0;">
        <div style="margin:0 0 10px;"><b>Konu :</b> Yıllık İzin Talebi</div>
        <div style="margin:0 0 10px;"><b>Açıklamalar :</b></div>
        <div style="margin:0 0 10px;">
          Yukarıda bilgileri verilen çalışan olarak, yasal haklarım çerçevesinde yıllık izin kullanmak istediğimi arz ederim.
        </div>
      </div>

      <div style="margin:18px 0;">
        <div style="margin:0 0 10px;"><b>İzin Süresi :</b> ${escapeHtml(sure != null ? `${sure} gün` : "")}</div>
        <div style="margin:0 0 10px;"><b>İzin Başlangıç Tarihi :</b> ${escapeHtml(formatTrDate(baslangic))}</div>
        <div style="margin:0 0 10px;"><b>İş Başı Tarihi :</b> ${escapeHtml(formatTrDate(bitis))}</div>
      </div>

      <div style="margin:0 0 10px;">Bilgilerinize arz ederim.</div>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:36px;">
        <div>
          <div style="font-weight:700;margin-bottom:18px;">İzin Talep Eden</div>
          <div style="margin:12px 0;">İmza : _________________________</div>
          <div style="margin:12px 0;">Ad Soyad : ${escapeHtml(adSoyad || "_________________________")}</div>
        </div>
        <div>
          <div style="font-weight:700;margin-bottom:18px;">Yönetici Onayı</div>
          <div style="margin:12px 0;">İmza : _________________________</div>
          <div style="margin:12px 0;">Ad Soyad : _________________________</div>
        </div>
      </div>
    </div>
  `;

  document.body.appendChild(container);

  try {
    await html2pdf()
      .set({
        margin: [12, 12, 12, 12],
        filename: `Yillik_Izin_Dilekcesi_${safeName || "belge"}.pdf`,
        image: { type: "jpeg", quality: 0.98 },
        html2canvas: { scale: 2, useCORS: true, backgroundColor: "#ffffff" },
        jsPDF: { unit: "mm", format: "a4", orientation: "portrait" },
      })
      .from(container)
      .save();
  } finally {
    container.remove();
  }
}

export { ADRES_MAX };
