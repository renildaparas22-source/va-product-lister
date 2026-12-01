from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import re
import time
from google import genai
import pandas as pd
import streamlit as st

st.set_page_config(page_title="VA Product Listing AI", layout="wide")
st.title("AI Product Listing Generator for VAs")
st.write("I-upload ang raw supplier CSV para gumawa ng accurate at SEO-optimized Shopify o WooCommerce listings.")

# --- 1. ACCESS & API CONFIGURATION ---
api_key = st.secrets.get("GEMINI_API_KEY", "")
raw_codes = st.secrets.get("ALLOWED_CODES", "")
allowed_list = [c.strip() for c in raw_codes.split(",") if c.strip()]

user_code = st.text_input("Ilagay ang iyong VA Access Code:", type="password")

if not user_code:
  st.info("Maglagay ng Access Code para magamit ang tool.")
  st.stop()
elif user_code.strip() not in allowed_list:
  st.error("Invalid o expired na ang Access Code mo. Kontakin ang admin para sa access.")
  st.stop()

if not api_key:
  st.error("Walang nakitang GEMINI_API_KEY sa Streamlit Secrets. Kontakin ang admin.")
  st.stop()

st.success(f"Access granted! Welcome ({user_code.strip()}).")

# --- 2. ALL-IN-ONE SETTINGS SA UI ---
col_set1, col_set2 = st.columns(2)
with col_set1:
    platform = st.selectbox("1. Export Format:", ["Shopify", "WooCommerce"])
with col_set2:
    output_lang = st.selectbox("2. Listing Language:", ["English (Standard E-commerce)", "Taglish (PH Market)"])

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
)

# --- 3. CSV UPLOAD & COLUMN MAPPING ---
uploaded_file = st.file_uploader("Mag-upload ng Raw Product CSV", type=["csv"])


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


if uploaded_file:
  df = pd.read_csv(uploaded_file)
  st.subheader("1. Preview ng Uploaded CSV")
  st.dataframe(df.head())

  cols = list(df.columns)
  st.subheader("2. Piliin ang Katumbas na Columns sa File Mo")
  col1, col2 = st.columns(2)
  with col1:
    title_col = st.selectbox("Column para sa Product Name / Title:", cols)
    specs_col = st.selectbox("Column para sa Specs / Raw Description:", cols, index=min(1, len(cols) - 1))
  with col2:
    price_col = st.selectbox("Column para sa Price (Optional):", ["(None)"] + cols)
    img_col = st.selectbox("Column para sa Image URL (Optional):", ["(None)"] + cols)

  keep_extra = st.checkbox("Isama ang lahat ng iba pang columns sa output CSV", value=True)

  if st.button("Generate SEO Listings", type="primary"):
    start_time = time.time()
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    progress = st.progress(0)
    status_text = st.empty()
    mapped_cols = {title_col, specs_col, price_col, img_col}
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

    unique_items = {}
    for _, row in df.iterrows():
      raw_t = str(row.get(title_col, "")).strip()
      raw_s = str(row.get(specs_col, "")).strip()
      cache_key = f"{raw_t}||{raw_s}"
      if cache_key not in unique_items:
        unique_items[cache_key] = (raw_t, raw_s)

    unique_list = list(unique_items.items())
    batches = [unique_list[i : i + BATCH_SIZE] for i in range(0, len(unique_list), BATCH_SIZE)]

    def process_batch(batch_items):
      payload = []
      id_map = {}
      for local_id, (c_key, (raw_t, raw_s)) in enumerate(batch_items):
        id_map[local_id] = (c_key, raw_t, raw_s)
        payload.append({"id": local_id, "product": raw_t, "specs": raw_s})

      prompt = (
          "Gumawa ng accurate at SEO-friendly e-commerce product listings para sa BAWAT item sa input list.\n"
          f"Target Language: {output_lang}\n"
          f"INPUT PRODUCTS (JSON): {json.dumps(payload, ensure_ascii=False)}\n"
          "STRICT RULES:\n"
          "- Gamitin LAMANG ang facts sa input ng bawat product. HUWAG mag-imbento ng features, specs, dimensions, o warranty.\n"
          "- Gumamit ng maayos na Title Case para sa product title (huwag ALL CAPS).\n"
          "- Ibalik bilang VALID JSON ARRAY na may keys: "
          '"id" (integer id), "title" (clean SEO title), "description_html" (<p> intro at <ul><li> bullets), '
          '"tags" (5-8 SEO keywords), "seo_title" (max 60 chars), "seo_description" (max 155 chars).'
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
          last_error = str(e)
          if any(k in last_error.lower() for k in ["429", "503", "quota", "overloaded"]):
            time.sleep(2.5 * (attempt + 1))
          elif "404" in last_error:
            continue
          else:
            time.sleep(0.5)

      batch_results = {}
      batch_errors = []

      if parsed_list:
        returned_by_id = {item.get("id"): item for item in parsed_list if isinstance(item, dict) and "id" in item}
        for local_id, (c_key, raw_t, raw_s) in id_map.items():
          if local_id in returned_by_id and "title" in returned_by_id[local_id]:
            batch_results[c_key] = returned_by_id[local_id]
          else:
            batch_results[c_key] = build_fallback(raw_t, raw_s)
            batch_errors.append(f"{raw_t[:30]}: Missing item in batch response")
      else:
        for local_id, (c_key, raw_t, raw_s) in id_map.items():
          batch_results[c_key] = build_fallback(raw_t, raw_s)
          batch_errors.append(f"{raw_t[:30]}: {last_error}")

      return batch_results, batch_errors, len(batch_items)

    cache = {}
    fallback_logs = []
    total_unique = len(unique_list)
    completed_items = 0

    status_text.text(f"Turbo-generating {total_unique} products in {len(batches)} fast batches...")

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
      futures = [executor.submit(process_batch, b) for b in batches]
      for future in as_completed(futures):
        b_res, b_err, count = future.result()
        cache.update(b_res)
        fallback_logs.extend(b_err)
        completed_items += count
        status_text.text(f"Generated {min(completed_items, total_unique)} of {total_unique} unique products...")
        progress.progress(min(completed_items / max(total_unique, 1), 1.0))

    results = []
    for _, row in df.iterrows():
      raw_t = str(row.get(title_col, "")).strip()
      raw_s = str(row.get(specs_col, "")).strip()
      ai_data = cache[f"{raw_t}||{raw_s}"]
      price_val = row.get(price_col, "") if price_col != "(None)" else ""
      img_val = row.get(img_col, "") if img_col != "(None)" else ""

      if platform == "Shopify":
        item = {
            "Handle": make_clean_handle(ai_data["title"]),
            "Title": ai_data["title"],
            "Body (HTML)": ai_data["description_html"],
            "Tags": ai_data["tags"],
            "SEO Title": str(ai_data.get("seo_title", ai_data["title"]))[:60],
            "SEO Description": str(ai_data.get("seo_description", ""))[:155],
            "Published": "TRUE",
            "Variant Price": price_val,
            "Image Src": img_val,
        }
      else:
        item = {
            "Name": ai_data["title"],
            "Description": ai_data["description_html"],
            "Tags": ai_data["tags"],
            "Meta: _yoast_wpseo_title": str(ai_data.get("seo_title", ai_data["title"]))[:60],
            "Meta: _yoast_wpseo_metadesc": str(ai_data.get("seo_description", ""))[:155],
            "Regular price": price_val,
            "Images": img_val,
        }

      if keep_extra:
        for c in cols:
          if c not in mapped_cols and c not in item:
            item[c] = row.get(c, "")

      results.append(item)

    elapsed = round(time.time() - start_time, 1)
    status_text.empty()
    st.session_state["generated_df"] = pd.DataFrame(results)
    st.session_state["export_platform"] = platform
    st.session_state["fallback_logs"] = fallback_logs
    st.session_state["elapsed_time"] = elapsed

# --- 4. REVIEW, EDIT & DOWNLOAD ---
if "generated_df" in st.session_state:
  fb_logs = st.session_state.get("fallback_logs", [])
  total_rows = len(st.session_state["generated_df"])
  elapsed = st.session_state.get("elapsed_time", 0)

  if not fb_logs:
    st.success(f"Tapos na! Lahat ng {total_rows} listings ay nagawa sa loob lang ng {elapsed} segundo!")
  else:
    st.warning(f"Tapos na ang {total_rows} listings sa loob ng {elapsed}s, pero {len(fb_logs)} item(s) ang gumamit ng basic formatting.")
    with st.expander("Tingnan ang detalye ng API notice"):
      for log in fb_logs:
        st.text(log)

  st.subheader("3. I-review o I-edit ang Generated Listings (Double-click sa cell para mag-edit)")
  edited_df = st.data_editor(st.session_state["generated_df"], num_rows="dynamic")

  plat = st.session_state["export_platform"]
  csv_data = edited_df.to_csv(index=False).encode("utf-8")

   # Create Formatted Excel (.xlsx) - ALL COLUMNS INCLUDED
  excel_buffer = io.BytesIO()
  with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
      edited_df.to_excel(writer, index=False, sheet_name="Product Listings")
      ws = writer.sheets["Product Listings"]
      ws.freeze_panes = "A2"

      from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
      header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
      header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
      cell_font = Font(name="Calibri", size=10)
      thin_border = Border(
          left=Side(style="thin", color="D1D5DB"),
          right=Side(style="thin", color="D1D5DB"),
          top=Side(style="thin", color="D1D5DB"),
          bottom=Side(style="thin", color="D1D5DB")
      )

      for col_idx, col in enumerate(ws.columns, 1):
          col_letter = ws.cell(row=1, column=col_idx).column_letter
          header_val = str(ws.cell(row=1, column=col_idx).value or "")
          max_len = len(header_val)

          for row_idx, cell in enumerate(col, 1):
              cell.border = thin_border
              if row_idx == 1:
                  cell.fill = header_fill
                  cell.font = header_font
                  cell.alignment = Alignment(horizontal="center", vertical="center")
              else:
                  cell.font = cell_font
                  cell.alignment = Alignment(vertical="top", wrap_text=True)
                  if "price" in header_val.lower() or "cost" in header_val.lower():
                      try:
                          cell.value = float(str(cell.value).replace(",", "").replace("₱", "").replace("$", ""))
                          cell.number_format = "#,##0.00"
                          cell.alignment = Alignment(horizontal="right", vertical="top")
                      except ValueError:
                          pass
                  val_len = len(str(cell.value or ""))
                  if val_len > max_len:
                      max_len = val_len

          ws.column_dimensions[col_letter].width = min(max_len + 5, 35)
      ws.row_dimensions.height = 28


  col_dl1, col_dl2 = st.columns(2)
  with col_dl1:
      st.download_button(
          label=f"Download Final {plat} CSV (For Store Upload)",
          data=csv_data,
          file_name=f"{plat.lower()}_listings.csv",
          mime="text/csv",
          type="primary",
          use_container_width=True
      )
  with col_dl2:
      st.download_button(
          label=f"Download Formatted {plat} Excel (Client Ready)",
          data=excel_buffer.getvalue(),
          file_name=f"{plat.lower()}_listings_formatted.xlsx",
          mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          use_container_width=True
      )


