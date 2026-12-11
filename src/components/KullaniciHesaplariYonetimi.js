import React, { useEffect, useState } from "react";
import { supabase } from "../supabaseClient";
import Modal from "./Modal";

function getDisplayName(profile) {
  const fullName = `${profile.isim || ""} ${profile.soyisim || ""}`.trim();
  return fullName || profile.email || "Kullanıcı";
}

export default function KullaniciHesaplariYonetimi() {
  const [kullaniciProfilleri, setKullaniciProfilleri] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [detailProfile, setDetailProfile] = useState(null);
  const [search, setSearch] = useState("");

  const visibleProfiller = kullaniciProfilleri.filter((profile) => {
    const query = search.trim().toLocaleLowerCase("tr-TR");
    if (!query) return true;
    return `${profile.isim || ""} ${profile.soyisim || ""} ${profile.email || ""}`
      .toLocaleLowerCase("tr-TR")
      .includes(query);
  });

  async function loadKullaniciProfilleri() {
    try {
      const { data, error: loadError } = await supabase
        .from("kullanici_profilleri")
        .select("*")
        .order("created_at", { ascending: false });

      if (!loadError && data) {
        setKullaniciProfilleri(data);
      }
    } catch (err) {
      console.warn("Kullanıcı profilleri yükleme hatası:", err);
    }
  }

  useEffect(() => {
    loadKullaniciProfilleri();
  }, []);

  async function handleToggleAdmin(email, currentAdminStatus) {
    const newAdminStatus = !currentAdminStatus;
    const action = newAdminStatus ? "admin yetkisi vermek" : "admin yetkisini kaldırmak";

    if (!window.confirm(`Bu kullanıcıya ${action} istediğinize emin misiniz?`)) return;

    setLoading(true);
    setError("");
    try {
      const { error: updateError } = await supabase
        .from("kullanici_profilleri")
        .update({ is_admin: newAdminStatus })
        .eq("email", email);

      if (updateError) {
        setError(updateError.message || "Admin yetkisi güncelleme başarısız");
      } else {
        await loadKullaniciProfilleri();
        setDetailProfile(null);
        alert(`Admin yetkisi ${newAdminStatus ? "verildi" : "kaldırıldı"}!`);
      }
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="admin-section">
      <h3 className="admin-section-title">Kullanıcı Hesapları Yönetimi</h3>
      <input
        className="list-search"
        type="search"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Kullanıcı ara"
        aria-label="Kullanıcı ara"
      />

      {error && <div className="personel-error">{error}</div>}

      {kullaniciProfilleri.length === 0 ? (
        <div className="personel-empty">Kullanıcı bulunamadı.</div>
      ) : visibleProfiller.length === 0 ? (
        <div className="personel-empty">Aramaya uygun kullanıcı bulunamadı.</div>
      ) : (
        <div className="personel-mobile-list">
          {visibleProfiller.map((profile) => (
            <button
              key={profile.id}
              type="button"
              className="personel-collapsed-card personel-collapsed-card--name-only"
              onClick={() => setDetailProfile(profile)}
            >
              <div className="personel-collapsed-card-name">{getDisplayName(profile)}</div>
            </button>
          ))}
        </div>
      )}

      <Modal
        open={!!detailProfile}
        onClose={() => setDetailProfile(null)}
        title={detailProfile ? getDisplayName(detailProfile) : "Kullanıcı Detayı"}
      >
        {detailProfile && (
          <div className="personel-detail-dialog">
            <div className="personel-detail-grid">
              <div className="personel-detail-item personel-detail-item--full">
                <span className="personel-detail-label">E-posta</span>
                <span className="personel-detail-value">{detailProfile.email}</span>
              </div>
              <div className="personel-detail-item">
                <span className="personel-detail-label">İsim</span>
                <span className="personel-detail-value">{detailProfile.isim || "-"}</span>
              </div>
              <div className="personel-detail-item">
                <span className="personel-detail-label">Soyisim</span>
                <span className="personel-detail-value">{detailProfile.soyisim || "-"}</span>
              </div>
              <div className="personel-detail-item">
                <span className="personel-detail-label">Kullanıcı ID</span>
                <span className="personel-detail-value">{detailProfile.kullanici_id ?? "-"}</span>
              </div>
              <div className="personel-detail-item">
                <span className="personel-detail-label">Rol</span>
                <span className={`personel-status-badge${detailProfile.is_admin ? " personel-status-badge--active" : " personel-status-badge--inactive"}`}>
                  {detailProfile.is_admin ? "Admin" : "Kullanıcı"}
                </span>
              </div>
              <div className="personel-detail-item personel-detail-item--full">
                <span className="personel-detail-label">Kayıt Tarihi</span>
                <span className="personel-detail-value">
                  {new Date(detailProfile.created_at).toLocaleDateString("tr-TR")}
                </span>
              </div>
            </div>
            <div className="personel-detail-actions">
              <button
                type="button"
                className="btn-primary"
                disabled={loading}
                onClick={() => handleToggleAdmin(detailProfile.email, detailProfile.is_admin)}
              >
                {detailProfile.is_admin ? "Admin Yetkisini Kaldır" : "Admin Yap"}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
