import React, { useState } from "react";
import { supabase } from "../supabaseClient";
import { ADRES_MAX, TELEFON_MAX } from "../utils/yillikIzinBelgesi";
import { normalizeAdres, normalizeTelefon, readIletisim } from "../utils/profilIletisim";

export default function ProfilSayfasi({ session, userProfile }) {
  const saved = readIletisim(session?.user);
  const [telefon, setTelefon] = useState(saved.telefon);
  const [adres, setAdres] = useState(saved.adres);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const adSoyad = `${userProfile?.isim || ""} ${userProfile?.soyisim || ""}`.trim();

  async function handleSubmit(e) {
    e.preventDefault();
    const nextTelefon = normalizeTelefon(telefon);
    const nextAdres = normalizeAdres(adres).trim();

    if (nextTelefon.length !== TELEFON_MAX) {
      setSuccess("");
      setError(`Telefon numarası ${TELEFON_MAX} haneli olmalıdır.`);
      return;
    }
    if (!nextAdres) {
      setSuccess("");
      setError("Adres gerekli.");
      return;
    }

    setLoading(true);
    setError("");
    setSuccess("");

    try {
      const { error: updateError } = await supabase.auth.updateUser({
        data: { telefon: nextTelefon, adres: nextAdres },
      });

      if (updateError) {
        setError(updateError.message || "Profil kaydedilemedi.");
        return;
      }

      setTelefon(nextTelefon);
      setAdres(nextAdres);
      setSuccess("Telefon ve adres kaydedildi. İzin talebinde bu bilgiler otomatik dolacak.");
    } catch (err) {
      setError(err.message || "Profil kaydedilemedi.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="profil-form" onSubmit={handleSubmit}>
      <p className="profil-hint">
        Buraya kaydettiğiniz telefon ve adres, izin talebi formunda kendiliğinden dolar.
      </p>

      {adSoyad && (
        <div>
          <div className="profil-label">Ad Soyad</div>
          <div className="profil-readonly">{adSoyad}</div>
        </div>
      )}

      <div>
        <div className="profil-label">E-posta</div>
        <div className="profil-readonly">{session?.user?.email || "—"}</div>
      </div>

      <div>
        <label htmlFor="profil-telefon">Telefon</label>
        <input
          id="profil-telefon"
          type="tel"
          inputMode="numeric"
          value={telefon}
          onChange={(e) => {
            setTelefon(normalizeTelefon(e.target.value));
            setSuccess("");
          }}
          placeholder="05xxxxxxxxx"
          maxLength={TELEFON_MAX}
          autoComplete="tel"
        />
      </div>

      <div>
        <label htmlFor="profil-adres">
          Adres{" "}
          <span className="profil-count">
            ({adres.length}/{ADRES_MAX})
          </span>
        </label>
        <input
          id="profil-adres"
          type="text"
          value={adres}
          onChange={(e) => {
            setAdres(normalizeAdres(e.target.value));
            setSuccess("");
          }}
          placeholder={`Maks. ${ADRES_MAX} karakter`}
          maxLength={ADRES_MAX}
          autoComplete="street-address"
        />
      </div>

      {error && <div className="profil-message profil-message--error">{error}</div>}
      {success && <div className="profil-message profil-message--ok">{success}</div>}

      <button type="submit" className="maas-btn maas-btn--primary" disabled={loading}>
        {loading ? "Kaydediliyor..." : "Kaydet"}
      </button>
    </form>
  );
}
