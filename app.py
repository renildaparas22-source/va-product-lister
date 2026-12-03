from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import re
import time
from google import genai
import pandas as pd
import streamlit as st

st.set_page_config(page_title="VA All-in-One E-Commerce Suite", layout="wide")

col_top1, col_top2 = st.columns([3, 1])
with col_top1:
    st.title("VA All-in-One E-Commerce Suite")
with col_top2:
    ui_lang = st.selectbox(
        "Interface Language:",
        ["English (Professional)", "Taglish"],
        index=0,
    )

is_en = ui_lang == "English (Professional)"

if is_en:
    st.write("Complete E-Commerce & General VA Workspace: Product Research, Product Listing, Order Fulfillment, Customer Helpdesk, and Data Entry.")
else:
    st.write("Kumpletong E-Commerce & General VA Workspace: Product Research, Product Listing, Order Fulfillment, Customer Helpdesk, at Data Entry.")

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

st.success("Welcome! Access granted!" if is_en else "Welcome! Bukas na ang lahat ng VA tools.")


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

        for i in range(len(df.columns)):
            col_series = df.iloc[:, i].astype(str)
            max_len = max(int(col_series.str.len().max()) if len(df) > 0 else 0, len(str(df.columns[i]))) + 5
            col_width = min(max(max_len, 14), 45)
            worksheet.set_column(i, i, col_width)

    return output.getvalue()


tab_research, tab_lister, tab_fulfill, tab_helpdesk, tab_data = st.tabs([
    "🔍 1. Product Research",
    "🛒 2. Product Lister",
    "📦 3. Order Fulfillment",
    "💬 4. Order Helpdesk & Email",
    "🗂️ 5. Data Entry Mapper",
])

with tab_research:
    st.subheader("🔍 Product Research & Profit Calculator" if is_en else "🔍 Product Research & Profit Calculator (Winning Product Finder)")
    st.write("Check if a product is profitable before listing and analyze competitor reviews or specs to find winning selling angles." if is_en else "I-compute agad kung kikita ang produkto bago i-list at ipa-analyze sa AI ang reviews o specs ng kalaban.")

    st.markdown("### 1. Dropshipping / E-Commerce Profit & Margin Calculator")
    col_pr1, col_pr2, col_pr3 = st.columns(3)
    with col_pr1:
        currency_sym = st.selectbox("Currency:", ["$", "₱", "£", "€"], key="pr_curr")
        selling_price = st.number_input("Target Selling Price:" if is_en else "Presyong Ibebenta (Selling Price):", min_value=0.0, value=29.99, step=1.0, key="pr_sell")
        supplier_cost = st.number_input("Supplier Product Cost:" if is_en else "Puhunan sa Supplier (Cost):", min_value=0.0, value=9.50, step=0.5, key="pr_cost")
    with col_pr2:
        shipping_cost = st.number_input("Shipping / 3PL Cost:" if is_en else "Shipping / Packaging Cost:", min_value=0.0, value=4.00, step=0.5, key="pr_ship")
        platform_fee_pct = st.number_input("Platform & Payment Fee (%):" if is_en else "Platform / Transaction Fee (%):", min_value=0.0, max_value=100.0, value=13.0, step=0.5, key="pr_fee")
    with col_pr3:
        ad_cost_per_sale = st.number_input("Est. Ad / Marketing Cost per Order:" if is_en else "Est. Ads / Marketing per Order:", min_value=0.0, value=5.00, step=0.5, key="pr_ads")
        target_orders = st.number_input("Target Monthly Orders (Units):" if is_en else "Target Orders kada Buwan:", min_value=1, value=100, step=10, key="pr_units")

    fee_amount = selling_price * (platform_fee_pct / 100.0)
    total_cost = supplier_cost + shipping_cost + fee_amount + ad_cost_per_sale
    net_profit = selling_price - total_cost
    margin_pct = (net_profit / selling_price * 100.0) if selling_price > 0 else 0.0
    monthly_profit = net_profit * target_orders

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Net Profit / Unit", f"{currency_sym}{net_profit:,.2f}")
    m2.metric("Profit Margin", f"{margin_pct:.1f}%")
    m3.metric("Total Cost / Unit", f"{currency_sym}{total_cost:,.2f}")
    m4.metric(f"Est. Monthly Profit ({target_orders} orders)", f"{currency_sym}{monthly_profit:,.2f}")

    if margin_pct >= 25:
        st.success("✅ Strong profit margin (25%+). Good candidate for testing!" if is_en else "✅ Maganda ang tubo (25%+). Pwedeng-pwede itong i-test ibenta!")
    elif margin_pct > 0:
        st.warning("⚠️ Thin margin (under 25%). Watch out for ad costs or returns." if is_en else "⚠️ Medyo manipis ang tubo (wala pang 25%). Ingat sa gastos sa ads o returns.")
    else:
        st.error("❌ Losing money at this price. Increase selling price or find a cheaper supplier." if is_en else "❌ Lugi sa presyong ito. Taasan ang selling price o maghanap ng mas murang supplier.")

    st.divider()
    st.markdown("### 2. AI Competitor & Review Angle Analyzer" if is_en else "### 2. AI Competitor & Review Analyzer (Hanapin ang Bentahe)")
    research_input = st.text_area(
        "Paste competitor product description, supplier details, or customer reviews:" if is_en else "I-paste ang product description o customer reviews ng kalaban:",
        height=160,
        placeholder="Example: Customers love how quiet this portable blender is, but many complain the battery dies after 3 blends and the lid leaks if tilted...",
        key="pr_text",
    )

    if st.button("🧠 Analyze Winning Angles & Pain Points" if is_en else "🧠 I-analyze ang Winning Angles & Pain Points", type="primary", key="btn_pr"):
        if not research_input.strip():
            st.warning("Please paste product details or reviews first." if is_en else "Mag-paste muna ng product details o reviews.")
        else:
            with st.spinner("Analyzing market angles..." if is_en else "Ina-analyze ng AI..."):
                client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
                models_to_try = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash"]
                prompt = (
                    "You are an expert E-Commerce Product Researcher.\n"
                    f"Analyze the following product information / customer reviews and respond in {'English' if is_en else 'Taglish'}.\n"
                    "Provide a clear, structured report with:\n"
                    "1. **Target Audience** (Who buys this and why)\n"
                    "2. **Top 3 Winning Angles / Hooks** (What to highlight in ads & listings)\n"
                    "3. **Competitor Weaknesses / Customer Pain Points** (Complaints to solve or avoid)\n"
                    "4. **Verdict & Bundle Ideas** (How to stand out from competitors)\n\n"
                    f"INPUT:\n{research_input}"
                )
                analysis_out = ""
                for attempt in range(4):
                    current_model = models_to_try[attempt % len(models_to_try)]
                    try:
                        resp = client.models.generate_content(model=current_model, contents=prompt)
                        analysis_out = resp.text
                        break
                    except BaseException:
                        time.sleep(1.5)
                if analysis_out:
                    st.markdown(analysis_out)
                else:
                    st.error("Unable to generate analysis right now. Please try again.")


with tab_lister:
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
                    except BaseException as e:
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

            status_text.text(f"Processing {total_unique} unique products in {len(batches)} batches...")

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [executor.submit(process_prod_batch, b) for b in batches]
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
                        "Variant Price": price_val,
                        "Image Src": img_val,
                    }
                else:
                    item = {
                        "Name": ai_data["title"],
                        "Description": ai_data["description_html"],
                        "Short description": str(ai_data.get("seo_description", ""))[:155],
                        "Tags": ai_data["tags"],
                        "Regular price": price_val,
                        "Images": img_val,
                    }

                if keep_extra:
                    for c in cols:
                        if c not in mapped_cols and c not in item:
                            item[c] = row.get(c, "")

                results.append(item)

            out_df = pd.DataFrame(results)
            elapsed = round(time.time() - start_time, 1)
            status_text.empty()
            st.success(f"Completed in {elapsed}s! ({len(out_df)} listings ready)" if is_en else f"Tapos na sa loob ng {elapsed}s! ({len(out_df)} listings)")
            st.dataframe(out_df.head(10), use_container_width=True)

            col_d1, col_d2 = st.columns(2)
            with col_d1:
                st.download_button(
                    label=f"📊 Download Formatted Excel ({platform})",
                    data=to_formatted_excel(out_df, sheet_title=f"{platform} Listings"),
                    file_name=f"{platform.lower()}_ready_listings.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
            with col_d2:
                st.download_button(
                    label=f"📁 Download Import CSV ({platform})",
                    data=out_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"{platform.lower()}_import_listings.csv",
                    mime="text/csv",
                    use_container_width=True,
                )


with tab_fulfill:
    st.subheader("📦 Order Fulfillment & Supplier Pick-List Organizer" if is_en else "📦 Order Fulfillment & Supplier Pick-List Organizer")
    st.write("Upload exported orders from Shopee, Lazada, TikTok Shop, or Shopify to check missing shipping details (anti-RTS) and summarize items to order from suppliers." if is_en else "Mag-upload ng exported orders (Shopee, Lazada, TikTok, Shopify) para ma-check ang kulang na address/phone (iwas RTS) at makita ang total items per SKU para sa supplier.")

    sample_orders_df = pd.DataFrame({
        "Order ID": ["ORD-1001", "ORD-1002", "ORD-1003"],
        "Customer Name": ["Maria Santos", "Juan Dela Cruz", "Ana Reyes"],
        "Phone": ["09171234567", "", "09189876543"],
        "Shipping Address": ["123 Rizal St, Angeles, Pampanga 2009", "45 Mabini Ave, Makati", ""],
        "SKU / Product": ["EB-53-BLK", "EB-53-BLK", "Watch-SLV"],
               "Quantity": ["2", "1", "3"],
        "Order Status": ["To Ship", "To Ship", "Pending"],
        "Tracking Number": ["JT882910", "", ""],
    })
    st.download_button(
        label="Download Sample Orders CSV Template",
        data=sample_orders_df.to_csv(index=False).encode("utf-8"),
        file_name="sample_orders_fulfillment.csv",
        mime="text/csv",
        key="dl_sample_ord",
    )

    ord_file = st.file_uploader("Upload Exported Orders File (.csv or .xlsx)" if is_en else "Mag-upload ng Orders File (.csv o .xlsx)", type=["csv", "xlsx"], key="up_ord")

    if ord_file:
        if ord_file.name.endswith(".csv"):
            ord_df = pd.read_csv(ord_file, dtype=str).fillna("")
        else:
            ord_df = pd.read_excel(ord_file, dtype=str).fillna("")

        st.session_state["shared_orders_df"] = ord_df
        ord_cols = list(ord_df.columns)

        c_of1, c_of2, c_of3, c_of4 = st.columns(4)
        with c_of1:
            sku_col = st.selectbox("Product / SKU Column:", ord_cols, index=min(4, len(ord_cols) - 1), key="of_sku")
        with c_of2:
            qty_col = st.selectbox("Quantity Column:", ["(Count as 1)"] + ord_cols, index=min(6, len(ord_cols)), key="of_qty")
        with c_of3:
            phone_col = st.selectbox("Phone Column (for RTS Check):", ["(None)"] + ord_cols, index=min(3, len(ord_cols)), key="of_phone")
        with c_of4:
            addr_col = st.selectbox("Address Column (for RTS Check):", ["(None)"] + ord_cols, index=min(4, len(ord_cols)), key="of_addr")

        def check_rts_risk(row):
            issues = []
            if phone_col != "(None)":
                ph = str(row.get(phone_col, "")).strip()
                if not ph or ph.lower() in ["nan", "none", "n/a"] or len(re.sub(r"\D", "", ph)) < 7:
                    issues.append("Missing/Short Phone")
            if addr_col != "(None)":
                ad = str(row.get(addr_col, "")).strip()
                if not ad or ad.lower() in ["nan", "none", "n/a"] or len(ad) < 10:
                    issues.append("Incomplete Address")
            return "⚠️ " + ", ".join(issues) if issues else "✅ Ready to Ship"

        checked_df = ord_df.copy()
        checked_df["Fulfillment Check"] = checked_df.apply(check_rts_risk, axis=1)

        flagged_count = checked_df["Fulfillment Check"].str.startswith("⚠️").sum()
        ready_count = len(checked_df) - flagged_count

        k1, k2, k3 = st.columns(3)
        k1.metric("Total Orders", len(checked_df))
        k2.metric("✅ Ready to Ship", ready_count)
        k3.metric("⚠️ Needs Attention (Anti-RTS)", flagged_count)

        st.markdown("#### 1. Supplier Pick-List / Bulk Order Summary (By Product/SKU)")
        temp_pick = checked_df.copy()
        if qty_col == "(Count as 1)":
            temp_pick["_qty_num"] = 1
        else:
            temp_pick["_qty_num"] = pd.to_numeric(temp_pick[qty_col], errors="coerce").fillna(1).astype(int)

        pick_summary = temp_pick.groupby(sku_col, as_index=False)["_qty_num"].sum().rename(columns={sku_col: "Product / SKU", "_qty_num": "Total Units Needed"})
        st.dataframe(pick_summary, use_container_width=True)

        st.markdown("#### 2. Order Verification Table (Check Flagged Rows)")
        st.dataframe(checked_df, use_container_width=True)

        col_fd1, col_fd2 = st.columns(2)
        with col_fd1:
            st.download_button(
                label="📊 Download Supplier Pick-List (.xlsx)",
                data=to_formatted_excel(pick_summary, sheet_title="Supplier Pick List"),
                file_name="supplier_pick_list.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dl_pick_xlsx",
            )
        with col_fd2:
            st.download_button(
                label="📊 Download Verified Orders Report (.xlsx)",
                data=to_formatted_excel(checked_df, sheet_title="Verified Orders"),
                file_name="verified_orders_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dl_ord_xlsx",
            )

with tab_helpdesk:
    st.subheader("💬 E-Commerce Order Helpdesk & Email Responder" if is_en else "💬 E-Commerce Order Helpdesk & Email Responder (Zaapi-Style)")
    st.write("Look up customer order details on the left and generate instant, polite customer support or email replies on the right." if is_en else "I-search ang order ng buyer sa kaliwa at gumawa agad ng magalang na sagot sa chat o email sa kanan.")

    col_hd_left, col_hd_right = st.columns([1, 1.3])

    found_order_context = ""
    with col_hd_left:
        st.markdown("#### 🔎 Quick Order Lookup")
        hd_file = st.file_uploader(
            "Upload Orders CSV/Excel (or use file from Tab 3):" if is_en else "Mag-upload ng Orders CSV/Excel (o gamitin ang file sa Tab 3):",
            type=["csv", "xlsx"],
            key="up_hd",
        )
        active_ord_df = None
        if hd_file:
            if hd_file.name.endswith(".csv"):
                active_ord_df = pd.read_csv(hd_file, dtype=str).fillna("")
            else:
                active_ord_df = pd.read_excel(hd_file, dtype=str).fillna("")
        elif "shared_orders_df" in st.session_state:
            active_ord_df = st.session_state["shared_orders_df"]
            st.caption("✅ Using orders loaded from Tab 3." if is_en else "✅ Gamit ang orders mula sa Tab 3.")

        if active_ord_df is not None:
            search_query = st.text_input(
                "Search Order ID, Buyer Name, or Tracking #:" if is_en else "I-type ang Order ID, Pangalan ng Buyer, o Tracking #:",
                placeholder="Example: ORD-1001 or Maria",
                key="hd_search",
            )
            if search_query.strip():
                mask = active_ord_df.apply(lambda r: r.astype(str).str.contains(search_query.strip(), case=False, na=False).any(), axis=1)
                matched = active_ord_df[mask]
                if len(matched) > 0:
                    st.success(f"Found {len(matched)} matching order(s):")
                    st.dataframe(matched, use_container_width=True)
                    first_rec = matched.iloc[0].to_dict()
                    found_order_context = " | ".join([f"{k}: {v}" for k, v in first_rec.items() if str(v).strip()])
                else:
                    st.warning("No matching order found." if is_en else "Walang nahanap na katugmang order.")
        else:
            st.info("Upload an orders file above to search buyer status & tracking numbers while replying, or use the Email Responder directly on the right." if is_en else "Mag-upload ng orders file sa itaas para makita ang tracking/status habang sumasagot, o direktang gamitin ang Email Responder sa kanan.")

    with col_hd_right:
        st.markdown("#### ✉️ AI Customer Chat & Email Reply")
        col_em1, col_em2 = st.columns(2)
        with col_em1:
            email_tone = st.selectbox(
                "1. Select Reply Tone:" if is_en else "1. Piliin ang Tono ng Reply:",
                [
                    "Professional & Polite (Standard Business)",
                    "Empathetic & Apologetic (Customer Support / Complaints)",
                    "Friendly & Warm (Shopee/Lazada/TikTok Chat)",
                    "Direct & Concise (Short & Executive)",
                    "Persuasive & Sales-Oriented (Lead Follow-up)",
                ],
                key="em_tone",
            )
        with col_em2:
            reply_lang = st.selectbox(
                "2. Reply Language:" if is_en else "2. Wika ng Reply:",
                ["English (Professional)", "Taglish (PH Customer Support)"],
                index=0,
                key="em_lang",
            )

        received_email = st.text_area(
            "3. Paste Customer Chat or Email Here:" if is_en else "3. I-paste Dito ang Chat o Email ng Customer:",
            height=150,
            placeholder="Example: Hi, I ordered wireless earbuds (Order #ORD-1001). Is my order shipping today?",
            key="em_input",
        )

        default_notes = found_order_context if found_order_context else ""
        key_points = st.text_area(
            "4. Order Details / Facts to Include (Auto-filled if order found on left):" if is_en else "4. Order Details / Impormasyong Isasama sa Sagot:",
            value=default_notes,
            height=80,
            placeholder="Example: Order #ORD-1001 is To Ship via J&T, tracking is JT882910.",
            key="em_notes",
        )

        if st.button("✨ Generate Reply Suggestions" if is_en else "✨ Gumawa ng Reply Suggestions", type="primary", key="btn_em"):
            if not received_email.strip():
                st.warning("Please paste the received message first." if is_en else "Pakilagay muna ang natanggap na message o email.")
            else:
                with st.spinner("Drafting 3 reply options..." if is_en else "Gumagawa ng 3 reply options..."):
                    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
                    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash"]

                    prompt = (
                        "You are an expert Executive Virtual Assistant and E-Commerce Customer Support Specialist.\n"
                        "Read the received message/email below and generate 3 distinct, ready-to-send reply suggestions.\n"
                        f"Tone: {email_tone}\n"
                        f"Language: {reply_lang}\n"
                        f"Key Facts/Order Details to include: {key_points if key_points.strip() else 'None specified - respond appropriately based on context.'}\n"
                        f"RECEIVED MESSAGE:\n{received_email}\n\n"
                        "STRICT RULES:\n"
                        "- Do NOT invent order numbers, tracking numbers, prices, dates, or policies not mentioned in the input or key facts.\n"
                        "- Use placeholders like [Your Name] or [Store Name] where appropriate.\n"
                        '- Return ONLY a VALID JSON ARRAY of 3 objects, each with keys: "option_title" (e.g., "Option 1: Polite Marketplace Chat Reply"), "subject" (suggested email subject line), and "body" (complete formatted email reply).'
                    )

                    suggestions = None
                    last_err = ""
                    for attempt in range(4):
                        current_model = models_to_try[attempt % len(models_to_try)]
                        try:
                            response = client.models.generate_content(
                                model=current_model,
                                contents=prompt,
                                config={"response_mime_type": "application/json"},
                            )
                            data = parse_ai_json(response.text)
                            if isinstance(data, list) and len(data) > 0:
                                suggestions = data
                                break
                        except BaseException as err:
                            last_err = str(err)
                            if any(k in last_err.lower() for k in ["429", "503", "quota", "overloaded"]):
                                time.sleep(2.5 * (attempt + 1))
                            elif "404" in last_err:
                                continue
                            else:
                                time.sleep(0.5)

                    if suggestions:
                        st.success("✅ Here are 3 ready-to-send reply options!" if is_en else "✅ Narito ang 3 reply options!")
                        for idx, item in enumerate(suggestions):
                            st.markdown(f"**{item.get('option_title', f'Option {idx + 1}')}**")
                            full_email_text = f"Subject: {item.get('subject', 'Re: Your Order Inquiry')}\n\n{item.get('body', '')}"
                            st.code(full_email_text, language="text")
                    else:
                        st.error(f"Could not generate replies right now: {last_err}")

with tab_data:
    st.subheader("🗂️ Data Entry & Lead Generation Mapper")
    st.write("Upload unorganized CSV or Excel files (even if names, addresses, and phone numbers are mixed together), select a template, and let AI structure and format them into a client-ready spreadsheet." if is_en else "Mag-upload ng magulong file (kahit halo-halo ang pangalan, address, at phone sa iisang cell), pumili ng template, at ifo-format ito ng AI nang Client-Ready.")

    CATEGORY_TEMPLATES = {
        "1. Personal Information (Basic Contacts)": [
            "Full Name",
            "First Name",
            "Last Name",
            "Phone Number",
            "Email Address",
            "Street Address",
            "Barangay / District",
            "City / Province",
            "Zip Code",
            "Country",
        ],
        "2. B2B / Business Lead Generation": [
            "Company Name",
            "Contact Person",
            "Job Title / Position",
            "Business Email",
            "Direct Phone / Mobile",
            "Company Website",
            "LinkedIn URL",
            "Industry / Niche",
            "Company Size",
            "City / Country",
        ],
        "3. Real Estate & Property Leads": [
            "Owner / Agent Name",
            "Role (Owner/Agent/Broker)",
            "Property Address",
            "City / State",
            "Zip Code",
            "Phone Number",
            "Email Address",
            "Property Type",
            "Bedrooms / Bathrooms",
            "Asking Price / Estimated Value",
            "Listing Link / Notes",
        ],
        "4. Influencer & Social Media Creators": [
            "Creator / Brand Name",
            "Handle / Username",
            "Primary Platform",
            "Profile URL",
            "Secondary Social Link",
            "Followers / Subscribers Count",
            "Engagement / Niche",
            "Contact Email",
            "Location / Country",
        ],
        "5. E-commerce / Suppliers & Wholesale Leads": [
            "Supplier / Store Name",
            "Contact Person",
            "Product Category / Niche",
            "Website / Store URL",
            "Email Address",
            "Phone / WhatsApp / Viber",
            "Minimum Order Quantity (MOQ)",
            "Location / Country",
            "Notes",
        ],
        "6. Local Businesses / Clinics / Restaurants": [
            "Business Name",
            "Category / Specialty",
            "Complete Address",
            "City / Area",
            "Phone Number",
            "Email Address",
            "Website / FB Page",
            "Operating Hours",
            "Rating / Reviews",
        ],
        "7. HR / Job Applicants & Recruitment": [
            "Applicant Full Name",
            "Desired Position / Role",
            "Phone Number",
            "Email Address",
            "Current Address / City",
            "Years of Experience",
            "Key Skills",
            "Portfolio / LinkedIn / Resume Link",
            "Application Status / Notes",
        ],
        "8. Event / Webinar Attendees & RSVPs": [
            "Attendee Name",
            "Email Address",
            "Phone Number",
            "Company / Organization",
            "Job Title",
            "Ticket Type / Tier",
            "Registration Date",
            "Dietary / Special Notes",
        ],
        "9. Custom Template (Enter your own columns)": [],
    }

    col_de1, col_de2 = st.columns([2, 1])
    with col_de1:
        selected_category = st.selectbox(
            "1. Select Lead Gen / Data Entry Template:" if is_en else "1. Piliin ang Lead Gen / Data Entry Template:",
            options=list(CATEGORY_TEMPLATES.keys()),
            key="de_cat",
        )
    with col_de2:
        remove_duplicates = st.checkbox("Auto-remove Duplicate Rows", value=True, key="de_dedup")

    if selected_category == "9. Custom Template (Enter your own columns)":
        custom_cols_input = st.text_input(
            "Enter exact column names (separated by commas):" if is_en else "I-type ang mga eksaktong column names (paghiwalayin ng comma):",
            placeholder="Example: Business Name, Owner Name, Mobile Number, Website, City, Notes",
            key="de_custom_cols",
        )
        target_columns = [c.strip() for c in custom_cols_input.split(",") if c.strip()]
    else:
        target_columns = CATEGORY_TEMPLATES[selected_category]

    if target_columns:
        st.info(f"**Target Columns ({len(target_columns)}):** {'  |  '.join(target_columns)}")

    de_file = st.file_uploader("2. Upload Raw Data File (.csv or .xlsx)" if is_en else "2. Mag-upload ng Magulong File (.csv o .xlsx)", type=["csv", "xlsx"], key="up_de")

    if de_file and target_columns:
        if de_file.name.endswith(".csv"):
            raw_df = pd.read_csv(de_file, dtype=str).fillna("")
        else:
            raw_df = pd.read_excel(de_file, dtype=str).fillna("")

        raw_df = raw_df[raw_df.apply(lambda r: r.str.strip().any(), axis=1)].reset_index(drop=True)

        with st.expander(f"👀 Preview Raw File ({len(raw_df)} total rows)" if is_en else f"👀 Preview ng Magulong File ({len(raw_df)} total rows)"):
            st.dataframe(raw_df.head(5), use_container_width=True)

        if st.button("🚀 Start AI Mapping & Formatting" if is_en else "🚀 Simulan ang AI Mapping & Formatting", type="primary", key="btn_de"):
            start_de = time.time()
            client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
            DE_BATCH_SIZE = 20
            de_workers = 3
            models_to_try = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash"]

            total_rows = len(raw_df)
            batches = [(i, raw_df.iloc[i : i + DE_BATCH_SIZE]) for i in range(0, total_rows, DE_BATCH_SIZE)]
            progress_de = st.progress(0)
            status_de = st.empty()

            def process_de_batch(batch_tuple):
                start_idx, b_df = batch_tuple
                raw_text_rows = b_df.to_dict(orient="records")

                prompt = (
                    "You are an expert Data Entry and Lead Generation Specialist.\n"
                    f"Analyze each row in the provided raw data and extract the information into these exact column keys: {json.dumps(target_columns)}\n"
                    "Strict Rules:\n"
                    "1. Return ONLY a valid JSON array (list of objects) where each object has the exact keys from the list above.\n"
                    "2. If no information is found for a column, enter 'N/A'.\n"
                    "3. Preserve leading zeros in phone numbers (e.g., '09171234567' or '+639171234567').\n"
                    "4. Clean up extra spaces and unnecessary symbols, and apply proper Title Case for names and addresses.\n"
                    "5. Ensure every input row has a corresponding output object in the exact same order.\n"
                    f"Raw Data: {json.dumps(raw_text_rows, ensure_ascii=False)}"
                )

                parsed_list = None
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
                    except BaseException as err:
                        err_str = str(err).lower()
                        if any(k in err_str for k in ["429", "503", "quota", "overloaded"]):
                            time.sleep(2.5 * (attempt + 1))
                        elif "404" in err_str:
                            continue
                        else:
                            time.sleep(0.5)

                if not parsed_list:
                    parsed_list = [{col: "N/A" for col in target_columns} for _ in range(len(b_df))]

                return start_idx, parsed_list, len(b_df)

            batch_outputs = {}
            completed_de = 0
            status_de.text(f"Mapping and structuring {total_rows} rows...")

            with ThreadPoolExecutor(max_workers=de_workers) as executor:
                futures = [executor.submit(process_de_batch, b) for b in batches]
                for future in as_completed(futures):
                    s_idx, p_list, count = future.result()
                    batch_outputs[s_idx] = p_list
                    completed_de += count
                    status_de.text(f"Mapped {min(completed_de, total_rows)} of {total_rows} rows...")
                    progress_de.progress(min(completed_de / max(total_rows, 1), 1.0))

            all_records = []
            for s_idx in sorted(batch_outputs.keys()):
                all_records.extend(batch_outputs[s_idx])

            clean_df = pd.DataFrame(all_records)
            for col in target_columns:
                if col not in clean_df.columns:
                    clean_df[col] = "N/A"
            clean_df = clean_df[target_columns].fillna("N/A")

            if remove_duplicates:
                before_cnt = len(clean_df)
                clean_df = clean_df.drop_duplicates().reset_index(drop=True)
                removed_cnt = before_cnt - len(clean_df)
                if removed_cnt > 0:
                    st.info(f"🧹 Removed {removed_cnt} duplicate row(s)." if is_en else f"🧹 Tinanggal ang {removed_cnt} duplicate row(s).")
            st.session_state["de_cleaned_data"] = clean_df
            st.session_state["de_cat_name"] = selected_category
            status_de.empty()
            st.success(f"✅ Completed in {round(time.time() - start_de, 1)}s! ({len(clean_df)} clean records ready)" if is_en else f"✅ Tapos na sa loob ng {round(time.time() - start_de, 1)}s! ({len(clean_df)} malinis na records)")

    if "de_cleaned_data" in st.session_state:
        st.subheader("3. Review or Edit Before Downloading (Optional)" if is_en else "3. I-review o I-edit Bago I-download (Optional)")
        st.caption("Double-click any cell below if you need to make quick manual edits." if is_en else "Pwede mong i-double click ang kahit anong cell sa ibaba kung may gusto kang itama.")
        edited_de_df = st.data_editor(
            st.session_state["de_cleaned_data"],
            use_container_width=True,
            num_rows="dynamic",
            key="de_editor",
        )

        clean_cat_name = st.session_state["de_cat_name"].split(".", 1)[-1].strip()
        safe_prefix = "".join(c for c in clean_cat_name if c.isalnum() or c in (" ", "_")).replace(" ", "_")

        col_dl1, col_dl2 = st.columns(2)
        with col_dl1:
            st.download_button(
                label="📊 Download Client-Ready Excel (.xlsx)",
                data=to_formatted_excel(edited_de_df, sheet_title=clean_cat_name),
                file_name=f"{safe_prefix}_Client_Ready.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dl_de_xlsx",
            )
        with col_dl2:
            st.download_button(
                label="📁 Download Clean CSV (.csv)",
                data=edited_de_df.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"{safe_prefix}_Clean.csv",
                mime="text/csv",
                use_container_width=True,
                key="dl_de_csv",
            )
