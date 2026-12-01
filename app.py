import json
from google import genai
import pandas as pd
import streamlit as st

st.set_page_config(page_title="VA Product Listing AI", layout="wide")
st.title("AI Product Listing Generator for VAs")
st.write(
    "I-upload ang raw supplier CSV para gumawa ng ready-to-import Shopify o"
    " WooCommerce listings."
)

# Kunin ang nakatagong API key at password mula sa Streamlit Secrets
api_key = st.secrets.get("GEMINI_API_KEY", "")
correct_password = st.secrets.get("VA_PASSWORD", "")

# Password check para sa mga VA
user_password = st.text_input("Ilagay ang iyong VA Access Code:", type="password")

if not user_password:
  st.info("Maglagay ng Access Code para magamit ang tool.")
  st.stop()
elif user_password != correct_password:
  st.error("Maling Access Code. Kontakin ang admin para makakuha ng access.")
  st.stop()

st.success("Access granted! Pwede ka nang mag-upload ng products.")
platform = st.selectbox("Piliin ang Export Format:", ["Shopify", "WooCommerce"])

sample_df = pd.DataFrame({
    "raw_title": ["Wireless Earbuds BT 5.3"],
    "raw_specs": ["Noise cancelling, 24hr battery, waterproof IPX5, black"],
    "price": ["799.00"],
    "image_url": ["https://example.com"],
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
  st.subheader("Preview ng Raw Data")
  st.dataframe(df.head())

  if st.button("Generate SEO Listings"):
    client = genai.Client(api_key=api_key)
    results = []
    progress = st.progress(0)

    for idx, row in df.iterrows():
      prompt = f"""
            Gumawa ng e-commerce product listing mula sa data na ito:
            Product: {row.get('raw_title', '')}
            Specs: {row.get('raw_specs', '')}
            
            Ibalik ang sagot bilang valid JSON na may keys:
            "title" (SEO friendly title),
            "description_html" (HTML formatted description na may <p> at <ul> bullet points),
            "tags" (comma-separated SEO tags)
            """
      try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        ai_data = json.loads(response.text)
      except Exception as e:
        ai_data = {
            "title": row.get("raw_title", ""),
            "description_html": f"<p>{row.get('raw_specs', '')}</p>",
            "tags": "",
        }

      if platform == "Shopify":
        results.append({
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
            "Variant Price": row.get("price", ""),
            "Image Src": row.get("image_url", ""),
        })
      else:
        results.append({
            "Name": ai_data["title"],
            "Description": ai_data["description_html"],
            "Tags": ai_data["tags"],
            "Regular price": row.get("price", ""),
            "Images": row.get("image_url", ""),
        })

      progress.progress((idx + 1) / len(df))

    out_df = pd.DataFrame(results)
    st.success("Tapos na ang pag-generate! Pwede mo nang i-download.")
    st.dataframe(out_df)

    csv_data = out_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label=f"Download {platform} Ready CSV",
        data=csv_data,
        file_name=f"{platform.lower()}_listings.csv",
        mime="text/csv",
    )
