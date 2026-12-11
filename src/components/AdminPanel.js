import React from "react";
import SifreYonetimi from "./SifreYonetimi";
import KullaniciHesaplariYonetimi from "./KullaniciHesaplariYonetimi";
import AdminSettings from "./AdminSettings";

export default function AdminPanel() {
  return (
    <div className="admin-page">
      <h2>Admin</h2>
      <div className="admin-download">
        <a className="maas-btn maas-btn--danger" href="/pdks_setup.exe" download="pdks_setup.exe">
          PDKS uygulamasını indir
        </a>
      </div>
      <SifreYonetimi />
      <KullaniciHesaplariYonetimi />
      <AdminSettings />
    </div>
  );
}
