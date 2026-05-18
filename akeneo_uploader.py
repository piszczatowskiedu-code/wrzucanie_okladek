import streamlit as st
import requests
import base64
import json
import os
from pathlib import Path

# ── Helper do pobierania configu ──────────────────────────────────────────────
def get_config(key_secret: str, key_env: str = "", default: str = "") -> str:
    """Pobiera wartość z secrets -> env -> default"""
    try:
        val = st.secrets.get(key_secret, None)
        if val not in [None, ""]:
            return str(val)
    except Exception:
        pass

    if key_env:
        env_val = os.environ.get(key_env, "")
        if env_val:
            return env_val

    return default

# ── Konfiguracja z secrets ────────────────────────────────────────────────────
AKENEO_BASE_URL = get_config("akeneo_base_url", "AKENEO_BASE_URL", "https://pimbl.mhost.eu")
AKENEO_USERNAME = get_config("akeneo_username", "AKENEO_USERNAME", "")
AKENEO_PASSWORD = get_config("akeneo_password", "AKENEO_PASSWORD", "")
AKENEO_CLIENT_ID = get_config("akeneo_client_id", "AKENEO_CLIENT_ID", "")
AKENEO_SECRET = get_config("akeneo_secret", "AKENEO_SECRET", "")

# ── Session state init ────────────────────────────────────────────────────────
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0

if "results" not in st.session_state:
    st.session_state.results = []

if "upload_done" not in st.session_state:
    st.session_state.upload_done = False

def clear_uploader():
    """Czyści uploader i wyniki"""
    st.session_state.uploader_key += 1
    st.session_state.results = []
    st.session_state.upload_done = False

# ── Logika atrybutu obrazka ───────────────────────────────────────────────────
def get_attribute(name_no_ext: str) -> str:
    if name_no_ext.endswith("_1"):
        return "image2"
    elif name_no_ext.endswith("_2"):
        return "image3"
    elif name_no_ext.endswith("_3"):
        return "image4"
    elif name_no_ext.endswith("_4"):
        return "image5"
    return "base_image"

def get_identifier(name_no_ext: str) -> str:
    for suffix in ["_1", "_2", "_3", "_4"]:
        name_no_ext = name_no_ext.replace(suffix, "")
    return name_no_ext

def is_valid_image(data: bytes) -> bool:
    b64 = base64.b64encode(data).decode()
    return b64.startswith("/9j/") or b64.startswith("iVBOR")

# ── Akeneo API ────────────────────────────────────────────────────────────────
@st.cache_data(ttl=3500, show_spinner=False)
def get_token(base_url: str, username: str, password: str, client_id: str, client_secret: str) -> str | None:
    if not all([username, password, client_id, client_secret]):
        return None

    basic_auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()

    try:
        r = requests.post(
            f"{base_url}/api/oauth/v1/token",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Basic {basic_auth}",
            },
            json={
                "username": username,
                "password": password,
                "grant_type": "password"
            },
            timeout=15,
        )
        r.raise_for_status()
        return r.json()["access_token"]
    except Exception:
        return None

def upload_to_akeneo(base_url: str, token: str, file_bytes: bytes, filename: str, identifier: str, attribute: str):
    r = requests.post(
        f"{base_url}/api/rest/v1/media-files",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "product": (
                None,
                json.dumps({
                    "identifier": identifier,
                    "attribute": attribute,
                    "scope": None,
                    "locale": None,
                })
            ),
            "file": (filename, file_bytes),
        },
        timeout=60,
    )
    return r.status_code, r.text

# ── UI ────────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="Akeneo Image Uploader", page_icon="🖼️", layout="centered")

st.title("🖼️ Akeneo Image Uploader")
st.caption("Wrzuć grafiki okładek — aplikacja wyśle je bezpośrednio do Akeneo PIM.")

# ── Sprawdzenie konfiguracji i pobranie tokenu ────────────────────────────────
config_ok = all([AKENEO_BASE_URL, AKENEO_USERNAME, AKENEO_PASSWORD, AKENEO_CLIENT_ID, AKENEO_SECRET])

if config_ok:
    token = get_token(AKENEO_BASE_URL, AKENEO_USERNAME, AKENEO_PASSWORD, AKENEO_CLIENT_ID, AKENEO_SECRET)
else:
    token = None

# ── Sidebar: tylko status i legenda ───────────────────────────────────────────
with st.sidebar:
    st.header("📡 Status")
    
    if not config_ok:
        st.error("❌ Brak konfiguracji w secrets")
    elif token:
        st.success("✅ Połączono z Akeneo")
    else:
        st.error("❌ Błąd autoryzacji")

    st.divider()
    st.markdown("**Logika nazw plików:**")
    st.markdown("""
| Suffix | Atrybut |
|--------|---------|
| *(brak)* | `base_image` |
| `_1` | `image2` |
| `_2` | `image3` |
| `_3` | `image4` |
| `_4` | `image5` |
""")

# ── Upload plików ─────────────────────────────────────────────────────────────
if not config_ok:
    st.error("⚠️ Brak konfiguracji — skontaktuj się z administratorem.")
    st.stop()

if not token:
    st.error("⚠️ Nie udało się połączyć z Akeneo — sprawdź konfigurację.")
    st.stop()

uploaded_files = st.file_uploader(
    "Przeciągnij lub wybierz pliki (JPG / PNG)",
    type=["jpg", "jpeg", "png"],
    accept_multiple_files=True,
    key=f"uploader_{st.session_state.uploader_key}",
)

# Przycisk wysyłania
if uploaded_files and not st.session_state.upload_done:
    st.divider()
    
    col_info, col_btn = st.columns([3, 1])
    col_info.write(f"📁 Wybrano **{len(uploaded_files)}** plików")
    
    if col_btn.button("🚀 Wyślij", type="primary", use_container_width=True):
        st.session_state.results = []
        
        st.subheader("Przesyłanie...")
        progress_bar = st.progress(0)
        
        for i, uploaded_file in enumerate(uploaded_files):
            file_bytes = uploaded_file.read()
            filename = uploaded_file.name
            name_no_ext = Path(filename).stem

            col1, col2, col3 = st.columns([3, 2, 3])
            col1.write(f"**{filename}**")

            if not is_valid_image(file_bytes):
                col2.warning("⚠️ Zły format")
                col3.write("Plik nie jest JPG/PNG")
                st.session_state.results.append({"plik": filename, "status": "Zły format", "kod": "-"})
            else:
                identifier = get_identifier(name_no_ext)
                attribute = get_attribute(name_no_ext)
                col2.info(f"→ `{attribute}`")

                with col3:
                    with st.spinner("Wysyłanie..."):
                        status_code, response_text = upload_to_akeneo(
                            AKENEO_BASE_URL, token, file_bytes, filename, identifier, attribute
                        )

                    if status_code == 201:
                        st.success("✅ Dodano")
                        st.session_state.results.append({"plik": filename, "status": "Dodano", "kod": 201})
                    elif status_code == 422:
                        st.error("❌ Produkt nie istnieje")
                        st.session_state.results.append({"plik": filename, "status": "Produkt nie istnieje", "kod": 422})
                    else:
                        st.warning(f"⚠️ Błąd {status_code}")
                        st.session_state.results.append({"plik": filename, "status": f"Błąd: {response_text[:80]}", "kod": status_code})

            progress_bar.progress((i + 1) / len(uploaded_files))
        
        st.session_state.upload_done = True
        st.rerun()

# ── Podsumowanie ──────────────────────────────────────────────────────────────
if st.session_state.upload_done and st.session_state.results:
    st.divider()
    st.subheader("📋 Podsumowanie")
    
    results = st.session_state.results
    ok = sum(1 for r in results if r["kod"] == 201)
    err = len(results) - ok
    
    c1, c2, c3 = st.columns(3)
    c1.metric("Łącznie", len(results))
    c2.metric("✅ Dodano", ok)
    c3.metric("❌ Błędy", err)
    
    st.dataframe(results, width="stretch")
    
    st.divider()
    if st.button("🔄 Wyczyść i wrzuć kolejne pliki", type="primary"):
        clear_uploader()
        st.rerun()