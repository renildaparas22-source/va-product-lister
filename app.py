import json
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
    client = genai.Client(api_key=api_key)
    results = []
    progress = st.progress(0)
    mapped_cols = {title_col, specs_col, price_col, img_col}

    for idx, row in df.iterrows():
      raw_t = str(row.get(title_col, ""))
      raw_s = str(row.get(specs_col, ""))

      prompt = f"""
            Gumawa ng accurate at SEO-friendly e-commerce product listing mula LAMANG sa facts na ito:
            Product: {raw_t}
            Specs: {raw_s}
            
            STRICT RULES:
            - HUWAG mag-imbento ng features, specs, dimensions, o warranty na hindi nabanggit sa itaas.
            - Panatilihing factual at malinaw ang pagsulat.
            
            Ibalik ang sagot bilang valid JSON na may keys:
            "title" (clean SEO title),
            "description_html" (HTML formatted description na may <p> at <ul> bullet points base lamang sa specs),
            "tags" (comma-separated SEO tags)
            """
      try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        ai_data = json.loads(response.text)
      except Exception:
        ai_data = {
            "title": raw_t,
            "description_html": f"<p>{raw_s}</p>",
            "tags": "",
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
            "Published": "TRUE",
            "Variant Price": price_val,
            "Image Src": img_val,
        }
      else:
        item = {
            "Name": ai_data["title"],
            "Description": ai_data["description_html"],
            "Tags": ai_data["tags"],
            "Regular price": price_val,
            "Images": img_val,
        }

      if keep_extra:
        for c in cols:
          if c not in mapped_cols and c not in item:
            item[c] = row.get(c, "")

      results.append(item)
      progress.progress((idx + 1) / len(df))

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
