import { ADRES_MAX, TELEFON_MAX } from "./yillikIzinBelgesi";

export const GOREV_MAX = 80;

export function normalizeTelefon(value) {
  return String(value || "").replace(/\D/g, "").slice(0, TELEFON_MAX);
}

export function normalizeAdres(value) {
  return String(value || "").slice(0, ADRES_MAX);
}

export function normalizeGorev(value) {
  return String(value || "").slice(0, GOREV_MAX);
}

function firstFilled(...values) {
  for (const value of values) {
    if (value != null && String(value).trim() !== "") return value;
  }
  return "";
}

export function readIletisim(user, profile) {
  const meta = user?.user_metadata || {};
  return {
    telefon: normalizeTelefon(firstFilled(profile?.telefon, meta.telefon)),
    adres: normalizeAdres(firstFilled(profile?.adres, meta.adres)),
    gorev: normalizeGorev(firstFilled(profile?.gorev, meta.gorev)),
  };
}

export function isMissingColumnError(error) {
  return error?.code === "42703" || /column .* does not exist/i.test(error?.message || "");
}
