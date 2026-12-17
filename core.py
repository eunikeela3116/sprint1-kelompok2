import json
import os
import re
from typing import Any
from dotenv import load_dotenv
import requests

load_dotenv()

REQUIRED_KEYS = [
    "topik_layanan",
    "kebutuhan_utama",
    "kelengkapan_informasi",
    "unit_tujuan",
]

SYSTEM_PROMPT = """Anda adalah asisten klasifikasi FAQ dan pengarahan layanan akademik tingkat perguruan tinggi.
Tugas Anda adalah menganalisis pertanyaan/keluhan mahasiswa (terkait KRS, cuti kuliah, transkrip nilai, surat keterangan, atau jadwal administrasi) dan mengembalikan HANYA objek JSON murni yang valid tanpa teks pembuka/penutup maupun blok markdown.

Skema JSON wajib:
{
  "topik_layanan": "string — salah satu dari: KRS, Cuti Kuliah, Transkrip, Surat Keterangan, Jadwal Administrasi, atau Tidak Diketahui",
  "kebutuhan_utama": "string — ringkasan singkat kebutuhan mahasiswa berdasarkan teks masukan; gunakan 'Tidak Diketahui' jika tidak jelas/tidak disebutkan",
  "kelengkapan_informasi": "string — jelaskan informasi/berkas apa yang sudah ada dan apa yang masih kurang atau 'Tidak Diketahui' jika tidak dapat dipastikan",
  "unit_tujuan": "string — unit layanan akademik yang sesuai (misalnya: Bagian Akademik / Kemahasiswaan / BAAK / Prodi) atau 'Tidak Diketahui' jika ambigu"
}

Aturan ketat (Guardrails & Anti-Karangan):
1. DILARANG mengarang aturan, tenggat waktu, prosedur, atau keputusan akademik yang tidak tertulis di masukan pengguna.
2. Jika informasi tertentu tidak disebutkan atau terlalu ambigu/singkat, isi nilainya dengan "Tidak Diketahui" atau nyatakan keterbatasan tanpa berspekulasi.
3. Hasil akhir hanya untuk membantu triase awal; verifikasi berkas dan keputusan resmi tetap dilakukan oleh staf administrasi akademik.
4. Keluaran WAJIB berupa JSON valid dengan keempat kunci di atas.
"""


def _ekstrak_json_teks(teks: str) -> str:
    bersih = teks.strip()
    if bersih.startswith("```"):
        bersih = re.sub(r"^```(?:json)?\s*", "", bersih)
        bersih = re.sub(r"\s*```$", "", bersih)
    return bersih.strip()


def _bersihkan_url(raw_url: str) -> str:
    bersih = raw_url.strip().strip('"').strip("'")
    match_md = re.match(r"^\[[^\]]*\]\(([^)]+)\)$", bersih)
    if match_md:
        bersih = match_md.group(1).strip()
    return bersih.rstrip("/")


def _fallback_aman(catatan: str) -> dict[str, str]:
    return {
        "topik_layanan": "Tidak Diketahui",
        "kebutuhan_utama": catatan,
        "kelengkapan_informasi": "Tidak Diketahui",
        "unit_tujuan": "Tidak Diketahui",
    }


def _ekstrak_teks_respons(data: dict[str, Any]) -> str:
    if isinstance(data.get("output"), str) and data["output"].strip():
        return data["output"]

    outputs = data.get("outputs")
    if isinstance(outputs, list):
        for item in outputs:
            if isinstance(item, dict):
                if isinstance(item.get("text"), str) and item["text"].strip():
                    return item["text"]
                content = item.get("content")
                if isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and isinstance(part.get("text"), str):
                            return part["text"]

    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(f"Struktur respons API tidak dapat dibaca: {data}") from exc


def analisis_layanan_akademik(teks_pertanyaan: str, timeout: int = 30) -> dict[str, Any]:
    """Menganalisis pertanyaan mahasiswa via API LLM dan mengembalikan dict sesuai skema JSON."""
    teks_bersih = (teks_pertanyaan or "").strip()
    if not teks_bersih:
        return _fallback_aman("Tidak Diketahui (masukan kosong)")

    api_key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or os.getenv("API_KEY")
        or ""
    ).strip()
    if not api_key:
        raise RuntimeError(
            "API key tidak ditemukan. Salin .env.example menjadi .env lalu isi GEMINI_API_KEY."
        )

    model = (os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip()
    base_url = _bersihkan_url(
        os.getenv("GEMINI_BASE_URL") or "[https://generativelanguage.googleapis.com/v1beta](https://generativelanguage.googleapis.com/v1beta)"
    )

    kandidat_header = [
        {"Content-Type": "application/json", "x-goog-api-key": api_key},
        {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    ]

    prompt_gabungan = f"{SYSTEM_PROMPT}\n\nPertanyaan mahasiswa:\n{teks_bersih}"

    percobaan = [
        (
            f"{base_url}/models/{model}:generateContent",
            {
                "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [{"parts": [{"text": teks_bersih}]}],
                "generationConfig": {
                    "temperature": 0.1,
                    "responseMimeType": "application/json",
                },
            },
        ),
        (
            f"{base_url}/interactions",
            {
                "model": model,
                "input": prompt_gabungan,
            },
        ),
    ]

    ringkasan_error: list[str] = []
    data: dict[str, Any] | None = None

    for url, payload in percobaan:
        for headers in kandidat_header:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.ok:
                data = resp.json()
                break
            auth_label = "Authorization: Bearer" if "Authorization" in headers else "x-goog-api-key"
            ringkasan_error.append(f"{resp.status_code} ({url} | {auth_label}): {resp.text[:180]}")
        if data is not None:
            break

    if data is None:
        raise RuntimeError("Gagal memanggil API. Detail percobaan:\n  - " + "\n  - ".join(ringkasan_error))

    raw_text = _ekstrak_teks_respons(data)
    json_str = _ekstrak_json_teks(raw_text)
    parsed = json.loads(json_str)

    if not isinstance(parsed, dict):
        raise ValueError("Keluaran model bukan objek JSON (dict).")

    hasil: dict[str, Any] = {}
    for kunci in REQUIRED_KEYS:
        nilai = parsed.get(kunci)
        hasil[kunci] = (
            nilai if (nilai is not None and str(nilai).strip() != "") else "Tidak Diketahui"
        )

    return hasil


if __name__ == "__main__":
    print("=== Uji Core Logic: Klasifikasi FAQ & Pengarahan Layanan Akademik ===")
    print("Ketik pertanyaan mahasiswa (atau 'exit' untuk keluar):\n")
    while True:
        try:
            masukan = input("Input Mahasiswa> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSelesai.")
            break

        if not masukan:
            continue
        if masukan.lower() in {"exit", "quit", "keluar"}:
            print("Keluar dari mode uji terminal.")
            break

        try:
            output_dict = analisis_layanan_akademik(masukan)
            print(json.dumps(output_dict, ensure_ascii=False, indent=2))
        except Exception as err:
            print(f"[Error] {err}")