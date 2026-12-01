import json
import time
from google import genai
import pandas as pd
import streamlit as st

st.set_page_config(page_title="VA Product Listing AI", layout="wide")
st.title("AI Product Listing Generator for VAs")
st.write(
    "I-upload ang raw supplier CSV para gumawa ng accurate at SEO-optimized"
    " Shopify o WooCommerce listings."
)

api_key = st.secrets.get("GEMINI_API_KEY", "")
raw_codes = st.secrets.get("ALLOWED_CODES", "")
allowed_list = [c.strip() for c in raw_codes.split(",") if c.strip()]

user_code = st.text_input("Ilagay ang iyong VA Access Code:", type="password")

if not user_code:
  st.info("Maglagay ng Access Code para magamit ang tool.")
  st.stop()
elif user_code.strip() not in allowed_list:
  st.error(
      "Invalid o expired na ang Access Code mo. Kontakin ang admin para sa"
      " access."
  )
  st.stop()

st.success(f"Access granted! Welcome ({user_code.strip()}).")
platform = st.selectbox("Piliin ang Export Format:", ["Shopify", "WooCommerce"])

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

uploaded_file = st.file_uploader(
    "Mag-upload ng Raw Product CSV", type=["csv"]
)

if uploaded_file and api_key:
  df = pd.read_csv(uploaded_file)
  st.subheader("1. Preview ng Uploaded CSV")
  st.dataframe(df.head())

  cols = list(df.columns)
  st.subheader("2. Piliin ang Katumbas na Columns sa File Mo")
  col1, col2 = st.columns(2)
  with col1:
    title_col = st.selectbox("Column para sa Product Name / Title:", cols)
    specs_col = st.selectbox(
        "Column para sa Specs / Raw Description:",
        cols,
        index=min(1, len(cols) - 1),
    )
  with col2:
    price_col = st.selectbox(
        "Column para sa Price (Optional):", ["(None)"] + cols
    )
    img_col = st.selectbox(
        "Column para sa Image URL (Optional):", ["(None)"] + cols
    )

  keep_extra = st.checkbox(
      "Isama ang lahat ng iba pang columns sa output CSV", value=True
  )

  if st.button("Generate SEO Listings"):
    # Ginamit ang v1beta endpoint para suportado ang lahat ng bagong Gemini models
    client = genai.Client(
        api_key=api_key, http_options={"api_version": "v1beta"}
    )
    results = []
    progress = st.progress(0)
    status_text = st.empty()
    mapped_cols = {title_col, specs_col, price_col, img_col}
    cache = {}
    # Pinalitan ng valid at active models ang listahan
    models_to_try = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]

    for idx, row in df.iterrows():
      raw_t = str(row.get(title_col, ""))
      raw_s = str(row.get(specs_col, ""))
      status_text.text(
          f"Generating listing {idx + 1} of {len(df)}: {raw_t[:40]}..."
      )

      cache_key = f"{raw_t}||{raw_s}"
      if cache_key in cache:
        ai_data = cache[cache_key]
      else:
        prompt = f"""
                Gumawa ng accurate at SEO-friendly e-commerce product listing mula LAMANG sa facts na ito:
                Product: {raw_t}
                Specs: {raw_s}
                
                STRICT RULES:
                - HUWAG mag-imbento ng features, specs, dimensions, o warranty na hindi nabanggit sa itaas.
                - Gumamit ng maayos na Title Case (huwag ALL CAPS).
                
                Ibalik ang sagot bilang valid JSON na may keys:
                "title" (clean SEO product title),
                "description_html" (persuasive HTML description na may <p> intro at <ul><li> bullet points base lamang sa specs),
                "tags" (5-8 comma-separated SEO keywords),
                "seo_title" (Google meta title, max 60 characters),
                "seo_description" (Google meta description, max 155 characters)
                """
        ai_data = None
        for attempt in range(4):
          current_model = models_to_try[attempt % len(models_to_try)]
          try:
            response = client.models.generate_content(
                model=current_model,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            ai_data = json.loads(response.text)
            cache[cache_key] = ai_data
            time.sleep(1.5)
            break
          except Exception as e:
            err_msg = str(e)
            if (
                "503" in err_msg
                or "429" in err_msg
                or "overloaded" in err_msg.lower()
                or "quota" in err_msg.lower()
            ):
              time.sleep(5 * (attempt + 1))
            elif "404" in err_msg and attempt < len(models_to_try) - 1:
              # Subukan agad ang susunod na model kung hindi makita ang unang model
              continue
            else:
              st.warning(f"Row {idx + 1} API notice ({current_model}): {e}")
              break

        if not ai_data:
          clean_words = [w.lower() for w in raw_t.split() if len(w) > 2][:6]
          ai_data = {
              "title": raw_t.title(),
              "description_html": f"<p>{raw_s}</p>",
              "tags": ", ".join(clean_words),
              "seo_title": raw_t.title()[:60],
              "seo_description": raw_s[:155],
          }

      price_val = row.get(price_col, "") if price_col != "(None)" else ""
      img_val = row.get(img_col, "") if img_col != "(None)" else ""

      if platform == "Shopify":
        item = {
            "Handle": (
                ai_data["title"]
                .lower()
                .replace(" ", "-")
                .replace("/", "-")[:50]
            ),
            "Title": ai_data["title"],
            "Body (HTML)": ai_data["description_html"],
            "Tags": ai_data["tags"],
            "SEO Title": ai_data.get("seo_title", ai_data["title"]),
            "SEO Description": ai_data.get("seo_description", ""),
            "Published": "TRUE",
            "Variant Price": price_val,
            "Image Src": img_val,
        }
      else:
        item = {
            "Name": ai_data["title"],
            "Description": ai_data["description_html"],
            "Tags": ai_data["tags"],
            "Meta: _yoast_wpseo_title": ai_data.get(
                "seo_title", ai_data["title"]
            ),
            "Meta: _yoast_wpseo_metadesc": ai_data.get("seo_description", ""),
            "Regular price": price_val,
            "Images": img_val,
        }

      if keep_extra:
        for c in cols:
          if c not in mapped_cols and c not in item:
            item[c] = row.get(c, "")

      results.append(item)
      progress.progress((idx + 1) / len(df))

    status_text.empty()
    st.session_state["generated_df"] = pd.DataFrame(results)
    st.session_state["export_platform"] = platform

if "generated_df" in st.session_state:
  st.subheader(
      "3. I-review o I-edit ang Generated Listings (Double-click sa cell para"
      " mag-edit)"
  )
  edited_df = st.data_editor(
      st.session_state["generated_df"], num_rows="dynamic"
  )

  plat = st.session_state["export_platform"]
  csv_data = edited_df.to_csv(index=False).encode("utf-8")
  st.download_button(
      label=f"Download Final {plat} CSV",
      data=csv_data,
      file_name=f"{plat.lower()}_listings.csv",
      mime="text/csv",
  )
