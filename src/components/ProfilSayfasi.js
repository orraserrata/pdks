import React, { useState } from "react";
import { supabase } from "../supabaseClient";
import { ADRES_MAX, TELEFON_MAX } from "../utils/yillikIzinBelgesi";
import {
  GOREV_MAX,
  isMissingColumnError,
  normalizeAdres,
  normalizeGorev,
  normalizeTelefon,
  readIletisim,
} from "../utils/profilIletisim";

export default function ProfilSayfasi({ session, userProfile, onSaved }) {
  const saved = readIletisim(session?.user, userProfile);
  const [gorev, setGorev] = useState(saved.gorev);
  const [telefon, setTelefon] = useState(saved.telefon);
  const [adres, setAdres] = useState(saved.adres);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const adSoyad = `${userProfile?.isim || ""} ${userProfile?.soyisim || ""}`.trim();

  async function handleSubmit(e) {
    e.preventDefault();
    const nextGorev = normalizeGorev(gorev).trim();
    const nextTelefon = normalizeTelefon(telefon);
    const nextAdres = normalizeAdres(adres).trim();

    if (!nextGorev) {
      setSuccess("");
      setError("Görev gerekli.");
      return;
    }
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

    const fields = { gorev: nextGorev, telefon: nextTelefon, adres: nextAdres };

    try {
      const { data, error: updateError } = await supabase.auth.updateUser({ data: fields });

      if (updateError) {
        setError(updateError.message || "Profil kaydedilemedi.");
        return;
      }

      let tableWarning = "";
      if (userProfile?.id && userProfile.id !== -1) {
        const { error: rowError } = await supabase
          .from("kullanici_profilleri")
          .update(fields)
          .eq("id", userProfile.id);

        if (rowError && !isMissingColumnError(rowError)) {
          tableWarning = rowError.message || "Profil tablosuna yazılamadı.";
        }
      }

      const user = {
        ...(session?.user || {}),
        ...(data?.user || {}),
        user_metadata: {
          ...(session?.user?.user_metadata || {}),
          ...(data?.user?.user_metadata || {}),
          ...fields,
        },
      };

      setGorev(nextGorev);
      setTelefon(nextTelefon);
      setAdres(nextAdres);
      onSaved?.(user, fields);

      if (tableWarning) {
        setError(`Hesabınıza kaydedildi. Profil tablosu güncellenemedi: ${tableWarning}`);
        return;
      }

      setSuccess("Görev, telefon ve adres kaydedildi. İzin talebinde bu bilgiler otomatik dolacak.");
    } catch (err) {
      setError(err.message || "Profil kaydedilemedi.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="profil-form" onSubmit={handleSubmit}>
      <p className="profil-hint">
        Buraya kaydettiğiniz görev, telefon ve adres, izin talebi formunda kendiliğinden dolar.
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
        <label htmlFor="profil-gorev">
          Görevi{" "}
          <span className="profil-count">
            ({gorev.length}/{GOREV_MAX})
          </span>
        </label>
        <input
          id="profil-gorev"
          type="text"
          value={gorev}
          onChange={(e) => {
            setGorev(normalizeGorev(e.target.value));
            setSuccess("");
          }}
          placeholder="Örn: Fırın Ustası"
          maxLength={GOREV_MAX}
          autoComplete="organization-title"
        />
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
