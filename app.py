from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import re
import time
from google import genai
import pandas as pd
import streamlit as st

st.set_page_config(page_title="VA All-in-One AI Suite", layout="wide")

col_top1, col_top2 = st.columns([3, 1])
with col_top1:
    st.title("VA All-in-One AI Suite")
with col_top2:
    ui_lang = st.selectbox(
        "Interface Language:",
        ["English (Professional)", "Taglish"],
        index=0,
    )

is_en = ui_lang == "English (Professional)"

if is_en:
    st.write("Select a tool below: E-commerce Product Listing or Data Entry & Lead Generation Mapping.")
else:
    st.write("Pumili ng tool sa ibaba: E-commerce Product Listing o Data Entry & Lead Generation Mapping.")

api_key = st.secrets.get("GEMINI_API_KEY", "")
raw_codes = st.secrets.get("ALLOWED_CODES", "")
allowed_list = [c.strip() for c in raw_codes.split(",") if c.strip()]

user_code = st.text_input(
    "Enter your VA Access Code:" if is_en else "Ilagay ang iyong VA Access Code:",
    type="password",
)

if not user_code:
    st.info("Please enter an Access Code to unlock the tools." if is_en else "Maglagay ng Access Code para magamit ang mga tools.")
    st.stop()
elif user_code.strip() not in allowed_list:
    st.error("Invalid or expired Access Code. Please contact the administrator." if is_en else "Invalid o expired na ang Access Code mo. Kontakin ang admin para sa access.")
    st.stop()

if not api_key:
    st.error("GEMINI_API_KEY not found in Streamlit Secrets. Please contact the administrator." if is_en else "Walang nakitang GEMINI_API_KEY sa Streamlit Secrets. Kontakin ang admin.")
    st.stop()

st.success("Access granted!")


def make_clean_handle(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:60]


def parse_ai_json(raw_text):
    cleaned = raw_text.strip()
    fence = chr(96) * 3
    if cleaned.startswith(fence):
        cleaned = re.sub(rf"^{fence}(?:json)?\s*|\s*{fence}$", "", cleaned, flags=re.DOTALL)
    return json.loads(cleaned)


def build_fallback(raw_t, raw_s):
    clean_words = [w.lower() for w in raw_t.split() if len(w) > 2][:6]
    return {
        "title": raw_t.title(),
        "description_html": f"<p>{raw_s}</p>",
        "tags": ", ".join(clean_words),
        "seo_title": raw_t.title()[:60],
        "seo_description": raw_s[:155],
    }


def to_formatted_excel(df, sheet_title="Client Ready Data"):
    output = io.BytesIO()
    safe_sheet = "".join(c for c in sheet_title if c.isalnum() or c in (" ", "_"))[:30].strip()
    if not safe_sheet:
        safe_sheet = "Client Ready Data"

    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False, sheet_name=safe_sheet)
        workbook = writer.book
        worksheet = writer.sheets[safe_sheet]

        header_format = workbook.add_format({
            "bold": True,
            "text_wrap": True,
            "valign": "vcenter",
            "align": "center",
            "fg_color": "#1F4E78",
            "font_color": "#FFFFFF",
            "border": 1,
            "font_size": 11,
            "font_name": "Calibri",
        })

        cell_format_even = workbook.add_format({
            "text_wrap": True,
            "valign": "top",
            "border": 1,
            "font_size": 10,
            "font_name": "Calibri",
            "fg_color": "#FFFFFF",
        })

        cell_format_odd = workbook.add_format({
            "text_wrap": True,
            "valign": "top",
            "border": 1,
            "font_size": 10,
            "font_name": "Calibri",
            "fg_color": "#F2F6FA",
        })

        worksheet.freeze_panes(1, 0)
        if len(df) > 0 and len(df.columns) > 0:
            worksheet.autofilter(0, 0, len(df), len(df.columns) - 1)

        worksheet.set_row(0, 32)
        for col_num, value in enumerate(df.columns.values):
            worksheet.write(0, col_num, value, header_format)

        for row_num in range(len(df)):
            row_style = cell_format_even if row_num % 2 == 0 else cell_format_odd
            for col_num in range(len(df.columns)):
                val = str(df.iloc[row_num, col_num])
                worksheet.write_string(row_num + 1, col_num, val, row_style)

        for i, col in enumerate(df.columns):
            max_len = max(df[col].astype(str).map(len).max() if len(df) > 0 else 0, len(col)) + 5
            col_width = min(max(max_len, 14), 45)
            worksheet.set_column(i, i, col_width)

    return output.getvalue()


tab1, tab2 = st.tabs([
    "🛒 Tool 1: VA Product Lister",
    "🗂️ Tool 2: Data Entry & Lead Gen Mapper",
])


with tab1:
    st.subheader("🛒 VA Product Lister")
    st.write("Upload a raw supplier CSV to generate accurate, SEO-optimized Shopify or WooCommerce product listings." if is_en else "I-upload ang raw supplier CSV para gumawa ng accurate at SEO-optimized Shopify o WooCommerce listings.")

    col_set1, col_set2 = st.columns(2)
    with col_set1:
        platform = st.selectbox("1. Export Format:", ["Shopify", "WooCommerce"])
    with col_set2:
        output_lang = st.selectbox("2. Listing Language:", ["English (Standard E-commerce)", "Taglish (PH Market)"], index=0)

    BATCH_SIZE = 10
    max_workers = 3

    sample_df = pd.DataFrame({
        "raw_title": ["Wireless Earbuds BT 5.3"],
        "raw_specs": ["Noise cancelling, 24hr battery, waterproof IPX5, black"],
        "price": ["799.00"],
        "image_url": ["https://example.com"],
        "SKU": ["EB-53-BLK"],
    })
    st.download_button(
        label="Download Sample Input CSV Template",
        data=sample_df.to_csv(index=False).encode("utf-8"),
        file_name="sample_raw_products.csv",
        mime="text/csv",
        key="dl_sample_prod",
    )

    uploaded_file = st.file_uploader("Upload Raw Product CSV" if is_en else "Mag-upload ng Raw Product CSV", type=["csv"], key="up_prod")

    if uploaded_file:
        df = pd.read_csv(uploaded_file)
        st.subheader("1. Uploaded CSV Preview" if is_en else "1. Preview ng Uploaded CSV")
        st.dataframe(df.head())

        cols = list(df.columns)
        st.subheader("2. Map Your File Columns" if is_en else "2. Piliin ang Katumbas na Columns sa File Mo")
        col1, col2 = st.columns(2)
        with col1:
            title_col = st.selectbox("Product Name / Title Column:" if is_en else "Column para sa Product Name / Title:", cols, key="p_title")
            specs_col = st.selectbox("Specs / Raw Description Column:" if is_en else "Column para sa Specs / Raw Description:", cols, index=min(1, len(cols) - 1), key="p_specs")
        with col2:
            price_col = st.selectbox("Price Column (Optional):" if is_en else "Column para sa Price (Optional):", ["(None)"] + cols, key="p_price")
            img_col = st.selectbox("Image URL Column (Optional):" if is_en else "Column para sa Image URL (Optional):", ["(None)"] + cols, key="p_img")

        keep_extra = st.checkbox("Include all remaining columns in output file" if is_en else "Isama ang lahat ng iba pang columns sa output CSV", value=True, key="p_extra")

        if st.button("Generate SEO Listings", type="primary", key="btn_gen_prod"):
            start_time = time.time()
            client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
            progress = st.progress(0)
            status_text = st.empty()
            mapped_cols = {title_col, specs_col, price_col, img_col}
            models_to_try = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash"]

            unique_items = {}
            for _, row in df.iterrows():
                raw_t = str(row.get(title_col, "")).strip()
                raw_s = str(row.get(specs_col, "")).strip()
                cache_key = f"{raw_t}||{raw_s}"
                if cache_key not in unique_items:
                    unique_items[cache_key] = (raw_t, raw_s)

            unique_list = list(unique_items.items())
            batches = [unique_list[i : i + BATCH_SIZE] for i in range(0, len(unique_list), BATCH_SIZE)]

            def process_prod_batch(batch_items):
                payload = []
                id_map = {}
                for local_id, (c_key, (raw_t, raw_s)) in enumerate(batch_items):
                    id_map[local_id] = (c_key, raw_t, raw_s)
                    payload.append({"id": local_id, "product": raw_t, "specs": raw_s})

                prompt = (
                    "Generate accurate and SEO-friendly e-commerce product listings for EACH item in the input list.\n"
                    f"Target Language: {output_lang}\n"
                    f"INPUT PRODUCTS (JSON): {json.dumps(payload, ensure_ascii=False)}\n"
                    "STRICT RULES:\n"
                    "- Use ONLY facts present in each product's input. Do NOT invent features, specs, dimensions, or warranties.\n"
                    "- Use proper Title Case for the product title (avoid ALL CAPS).\n"
                    '- Return as a VALID JSON ARRAY with keys: "id" (integer id), "title" (clean SEO title), "description_html" (<p> intro and <ul><li> bullets), "tags" (5-8 SEO keywords), "seo_title" (max 60 chars), "seo_description" (max 155 chars).'
                )

                parsed_list = None
                last_error = ""

                for attempt in range(4):
                    current_model = models_to_try[attempt % len(models_to_try)]
                    try:
                        response = client.models.generate_content(
                            model=current_model,
                            contents=prompt,
                            config={"response_mime_type": "application/json"},
                        )
                        data = parse_ai_json(response.text)
                        if isinstance(data, list):
                            parsed_list = data
                            break
                    except Exception as e:
