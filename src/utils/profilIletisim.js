import { ADRES_MAX, TELEFON_MAX } from "./yillikIzinBelgesi";

export function normalizeTelefon(value) {
  return String(value || "").replace(/\D/g, "").slice(0, TELEFON_MAX);
}

export function normalizeAdres(value) {
  return String(value || "").slice(0, ADRES_MAX);
}

export function readIletisim(user) {
  const meta = user?.user_metadata || {};
  return {
    telefon: normalizeTelefon(meta.telefon),
    adres: normalizeAdres(meta.adres),
  };
}
