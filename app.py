import streamlit as st
from core import analisis_layanan_akademik

st.set_page_config(
    page_title="Pengarahan Layanan Akademik AI",
    layout="centered",
)

st.title("Klasifikasi FAQ & Pengarahan Layanan Akademik")
st.caption(
    "Bantu memilah pertanyaan mahasiswa (KRS, cuti kuliah, transkrip, surat keterangan, "
    "atau jadwal administrasi) ke unit layanan yang sesuai. Verifikasi berkas dan "
    "keputusan resmi tetap dilakukan oleh staf akademik."
)

with st.sidebar:
    st.header("Petunjuk Singkat")
    st.markdown(
        "- Masukkan satu pertanyaan atau keluhan mahasiswa per analisis.\n"
        "- Hindari menuliskan data sensitif seperti password atau nomor pribadi.\n"
        "- Informasi yang tidak disebut akan ditandai sebagai **Tidak Diketahui**.\n"
        "- Keputusan akhir selalu melalui staf bagian akademik."
    )
    st.divider()
    st.subheader("Contoh Input Cepat")
    if st.button("Contoh Normal (Cuti & Transkrip)", use_container_width=True):
        st.session_state["input_pertanyaan"] = (
            "Halo admin akademik, saya mahasiswa semester 5 mau tanya jadwal pengajuan "
            "cuti kuliah untuk semester depan, dan berkas transkrip nilai sementara apa "
            "saja yang perlu saya bawa ke bagian akademik?"
        )
        st.rerun()
    if st.button("Contoh Parsial (Beasiswa)", use_container_width=True):
        st.session_state["input_pertanyaan"] = (
            "Saya mau mengajukan surat keterangan aktif kuliah dan cetak transkrip "
            "nilai untuk keperluan beasiswa, tapi saya belum melampirkan KHS semester lalu."
        )
        st.rerun()
    if st.button("Contoh Ambigu", use_container_width=True):
        st.session_state["input_pertanyaan"] = "min ini gimana ya lanjutnya"
        st.rerun()

if "input_pertanyaan" not in st.session_state:
    st.session_state["input_pertanyaan"] = ""

pertanyaan = st.text_area(
    "Pertanyaan / Keluhan Mahasiswa",
    height=130,
    placeholder="Contoh: Saya ingin mengurus surat keterangan aktif kuliah dan mengecek jadwal KRS...",
    key="input_pertanyaan",
)

col_aksi, col_reset = st.columns([3, 1])
with col_aksi:
    klik_analisis = st.button("Arahkan Layanan", type="primary", use_container_width=True)
with col_reset:
    if st.button("Bersihkan", use_container_width=True):
        st.session_state.pop("hasil_analisis", None)
        st.session_state["input_pertanyaan"] = ""
        st.rerun()

if klik_analisis:
    if not pertanyaan.strip():
        st.warning(
            "Pertanyaan masih kosong. Silakan isi teks pertanyaan mahasiswa atau pilih "
            "salah satu contoh input di sidebar."
        )
    else:
        with st.spinner("Menganalisis pertanyaan dan menentukan unit tujuan..."):
            try:
                hasil = analisis_layanan_akademik(pertanyaan)
                st.session_state["hasil_analisis"] = hasil
                st.session_state["teks_teranalisis"] = pertanyaan.strip()
            except Exception:
                st.error(
                    "Layanan analisis belum dapat memproses permintaan saat ini. "
                    "Periksa koneksi internet atau konfigurasi API di lingkungan lokal, "
                    "lalu coba lagi."
                )
                st.stop()

if "hasil_analisis" in st.session_state:
    hasil = st.session_state["hasil_analisis"]

    st.subheader("Ringkasan Pengarahan Layanan")
    baris_1_kiri, baris_1_kanan = st.columns(2)
    baris_1_kiri.metric("Topik Layanan", str(hasil.get("topik_layanan", "Tidak Diketahui")))
    baris_1_kanan.metric("Unit Tujuan", str(hasil.get("unit_tujuan", "Tidak Diketahui")))

    st.markdown("**Kebutuhan Utama**")
    st.info(str(hasil.get("kebutuhan_utama", "Tidak Diketahui")))

    st.markdown("**Kelengkapan Informasi**")
    st.write(str(hasil.get("kelengkapan_informasi", "Tidak Diketahui")))

    nilai_cek = " ".join(str(v).lower() for v in hasil.values())
    if "tidak diketahui" in nilai_cek:
        st.warning(
            "Catatan Konfirmasi (Human-in-the-Loop): Ada informasi yang belum lengkap atau "
            "ambigu. Staf administrasi akademik perlu memverifikasi berkas dan meminta "
            "klarifikasi sebelum menetapkan keputusan resmi."
        )
    else:
        st.caption(
            "Pengingat Human-in-the-Loop: Hasil ini hanya triase awal; validasi berkas "
            "dan keputusan resmi tetap berada pada staf bagian akademik."
        )

    with st.expander("Lihat data teknis (JSON)"):
        st.json(hasil)
else:
    st.info(
        "Belum ada hasil analisis. Ketik pertanyaan mahasiswa di atas lalu klik "
        "**Arahkan Layanan**, atau gunakan tombol contoh di panel kiri."
    )