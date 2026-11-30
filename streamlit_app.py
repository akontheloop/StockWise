import csv
import io
import os
from datetime import date, datetime, timedelta

import streamlit as st

from app import create_app, db
from app.models import Business, Product, StockMovement, Supplier


st.set_page_config(page_title="StockWise", page_icon="📦", layout="wide")

PAGES = (
    "Overview",
    "Inventory",
    "Add product",
    "Import inventory",
    "Stock movements",
    "Suppliers",
    "Intelligence",
    "Alerts",
    "Settings",
    "Search",
)


@st.cache_resource
def get_flask_app():
    return create_app()


def money(value, business):
    return f"{business.currency} {value:,.2f}"


def get_products(business):
    return Product.query.filter_by(business_id=business.id).order_by(
        Product.created_at.desc()
    ).all()


def product_status(product):
    if product.quantity <= 0:
        return "Out of stock"
    if product.quantity <= product.reorder_level:
        return "Low stock"
    return "Healthy"


def product_rows(products, business):
    return [
        {
            "Product": product.name,
            "SKU": product.sku or "—",
            "Category": product.category or "Uncategorized",
            "Quantity": product.quantity,
            "Reorder at": product.reorder_level,
            "Cost": money(product.cost_price or 0, business),
            "Price": money(product.price or 0, business),
            "Status": product_status(product),
        }
        for product in products
    ]


def show_setup(business=None):
    st.title("Set up your StockWise workspace")
    st.caption("Configure your business and inventory preferences.")
    with st.form("business_setup"):
        name = st.text_input("Business name", value=business.name if business else "")
        left, right = st.columns(2)
        with left:
            business_type = st.selectbox(
                "Industry",
                ("retail", "fashion", "electronics", "pharmacy", "grocery",
                 "warehouse", "beauty", "manufacturing", "other"),
                index=(
                    ("retail", "fashion", "electronics", "pharmacy", "grocery",
                     "warehouse", "beauty", "manufacturing", "other").index(
                        business.business_type
                    )
                    if business and business.business_type in
                    ("retail", "fashion", "electronics", "pharmacy", "grocery",
                     "warehouse", "beauty", "manufacturing", "other")
                    else 0
                ),
            )
        with right:
            currencies = ("INR", "USD", "EUR", "GBP", "AED", "CAD", "AUD")
            currency = st.selectbox(
                "Currency",
                currencies,
                index=currencies.index(business.currency)
                if business and business.currency in currencies else 0,
            )
        threshold = st.number_input(
            "Default low-stock threshold",
            min_value=0,
            value=business.low_stock_threshold if business else 10,
            step=1,
        )
        expiry_tracking = st.checkbox(
            "Track expiry dates",
            value=business.expiry_tracking if business else False,
        )
        variant_tracking = st.checkbox(
            "Track product variants",
            value=business.variant_tracking if business else False,
        )
        saved = st.form_submit_button("Save workspace", type="primary")
    if saved:
        if not name.strip():
            st.error("Business name is required.")
        else:
            if business is None:
                business = Business(name=name.strip())
                db.session.add(business)
            business.name = name.strip()
            business.business_type = business_type
            business.currency = currency
            business.low_stock_threshold = threshold
            business.expiry_tracking = expiry_tracking
            business.variant_tracking = variant_tracking
            db.session.commit()
            st.success("Workspace saved.")
            st.rerun()


def product_form(business, product=None, key="add_product"):
    suppliers = Supplier.query.filter_by(business_id=business.id).order_by(
        Supplier.name
    ).all()
    supplier_options = [None] + suppliers
    selected_supplier_id = product.supplier_id if product else None
    selected_supplier_index = next(
        (
            index for index, supplier in enumerate(supplier_options)
            if supplier and supplier.id == selected_supplier_id
        ),
        0,
    )
    with st.form(key):
        name = st.text_input("Product name", value=product.name if product else "")
        sku = st.text_input("SKU", value=product.sku or "" if product else "")
        category = st.text_input(
            "Category", value=product.category or "" if product else ""
        )
        description = st.text_area(
            "Description", value=product.description or "" if product else ""
        )
        variant = st.text_input(
            "Variant", value=product.variant or "" if product else ""
        )
        first, second = st.columns(2)
        with first:
            price = st.number_input(
                "Sale price",
                min_value=0.0,
                value=float(product.price or 0) if product else 0.0,
                step=1.0,
            )
            quantity = st.number_input(
                "Quantity",
                min_value=0,
                value=product.quantity if product else 0,
                step=1,
            )
        with second:
            cost_price = st.number_input(
                "Cost price",
                min_value=0.0,
                value=float(product.cost_price or 0) if product else 0.0,
                step=1.0,
            )
            reorder_level = st.number_input(
                "Reorder level",
                min_value=0,
                value=(
                    product.reorder_level if product
                    else business.low_stock_threshold
                ),
                step=1,
            )
        supplier = st.selectbox(
            "Supplier",
            supplier_options,
            index=selected_supplier_index,
            format_func=lambda item: item.name if item else "No supplier",
        )
        expiry_date = st.date_input(
            "Expiry date",
            value=product.expiry_date if product and product.expiry_date else None,
            disabled=not business.expiry_tracking,
        )
        submitted = st.form_submit_button(
            "Save changes" if product else "Add product",
            type="primary",
        )
    if submitted:
        if not name.strip():
            st.error("Product name is required.")
            return
        if product is None:
            product = Product(business_id=business.id)
            db.session.add(product)
        product.name = name.strip()
        product.sku = sku.strip() or None
        product.category = category.strip() or None
        product.description = description.strip() or None
        product.variant = variant.strip() or None
        product.price = price
        product.cost_price = cost_price
        product.quantity = quantity
        product.reorder_level = reorder_level
        product.supplier_id = supplier.id if supplier else None
        product.expiry_date = expiry_date if business.expiry_tracking else None
        db.session.commit()
        st.success(f"{product.name} saved.")
        st.rerun()


def show_overview(business, products):
    st.title(f"{business.name} · Overview")
    st.caption("A clear picture of your inventory. Better decisions, fewer surprises.")
    total_stock = sum(product.quantity for product in products)
    inventory_value = sum(
        product.quantity * (product.cost_price or 0) for product in products
    )
    attention = [product for product in products
                 if product.quantity <= product.reorder_level]
    metrics = st.columns(4)
    metrics[0].metric("Total products", len(products))
    metrics[1].metric("Units in stock", total_stock)
    metrics[2].metric("Inventory value", money(inventory_value, business))
    metrics[3].metric(
        "Stock attention",
        len(attention),
        delta=f"{sum(p.quantity <= 0 for p in products)} out of stock",
        delta_color="inverse",
    )
    left, right = st.columns([1.6, 1])
    with left:
        st.subheader("Inventory overview")
        st.dataframe(product_rows(products[:8], business), width="stretch")
    with right:
        st.subheader("Needs attention")
        if attention:
            for product in attention[:8]:
                st.warning(
                    f"**{product.name}** — {product.quantity} units "
                    f"(reorder at {product.reorder_level})"
                )
        else:
            st.success("No stock alerts.")


def show_inventory(business, products):
    st.title("Inventory")
    search_col, status_col, category_col = st.columns([2, 1, 1])
    search = search_col.text_input("Search products, SKU, or category")
    status = status_col.selectbox(
        "Stock status", ("All", "Healthy", "Low stock", "Out of stock")
    )
    categories = sorted({product.category for product in products if product.category})
    category = category_col.selectbox("Category", ("All", *categories))
    filtered = products
    if search:
        needle = search.casefold()
        filtered = [
            product for product in filtered
            if needle in product.name.casefold()
            or needle in (product.sku or "").casefold()
            or needle in (product.category or "").casefold()
        ]
    if category != "All":
        filtered = [product for product in filtered if product.category == category]
    if status != "All":
        filtered = [product for product in filtered if product_status(product) == status]
    st.caption(
        f"{len(products)} products · "
        f"{sum(p.quantity for p in products)} units · "
        f"{money(sum(p.quantity * (p.cost_price or 0) for p in products), business)}"
    )
    st.dataframe(product_rows(filtered, business), width="stretch")
    if products:
        st.subheader("Edit or remove a product")
        selected = st.selectbox(
            "Product",
            products,
            format_func=lambda item: f"{item.name} · {item.sku or 'No SKU'}",
            key="inventory_product",
        )
        with st.expander("Edit selected product"):
            product_form(business, selected, key=f"edit_product_{selected.id}")
        confirm_delete = st.checkbox(
            f"Confirm deleting {selected.name}", key=f"confirm_delete_{selected.id}"
        )
        if st.button(
            "Delete product",
            disabled=not confirm_delete,
            key=f"delete_product_{selected.id}",
        ):
            db.session.delete(selected)
            db.session.commit()
            st.success(f"{selected.name} deleted.")
            st.rerun()


def show_import(business):
    st.title("Import inventory")
    st.write(
        "Upload a CSV with a `name` column. Supported optional columns: "
        "`sku`, `category`, `description`, `price`, `cost_price`, `quantity`, "
        "`reorder_level`, `variant`, and `expiry_date` (YYYY-MM-DD)."
    )
    uploaded = st.file_uploader("Inventory CSV", type=["csv"])
    if uploaded and st.button("Import products", type="primary"):
        try:
            content = uploaded.getvalue().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(content))
            if not reader.fieldnames:
                st.error("The CSV file is empty.")
                return
            headers = {header.strip().lower(): header for header in reader.fieldnames
                       if header and header.strip()}
            if "name" not in headers:
                st.error("CSV must contain a 'name' column.")
                return
            imported = skipped = 0
            for row in reader:
                def value(column, default=""):
                    original = headers.get(column)
                    return (row.get(original) or default).strip() if original else default

                name = value("name")
                sku = value("sku")
                if not name or (sku and Product.query.filter_by(
                    business_id=business.id, sku=sku
                ).first()):
                    skipped += 1
                    continue
                try:
                    quantity = int(value("quantity", "0"))
                    price = float(value("price", "0"))
                    cost_price = float(value("cost_price", "0"))
                    reorder_level = int(value(
                        "reorder_level", str(business.low_stock_threshold)
                    ))
                    expiry = value("expiry_date")
                    expiry_date = datetime.strptime(expiry, "%Y-%m-%d").date() \
                        if expiry else None
                    if min(quantity, price, cost_price, reorder_level) < 0:
                        raise ValueError("Inventory values cannot be negative.")
                except (TypeError, ValueError):
                    skipped += 1
                    continue
                db.session.add(Product(
                    business_id=business.id,
                    name=name,
                    sku=sku or None,
                    category=value("category") or None,
                    description=value("description") or None,
                    price=price,
                    cost_price=cost_price,
                    quantity=quantity,
                    reorder_level=reorder_level,
                    variant=value("variant") or None,
                    expiry_date=expiry_date,
                ))
                imported += 1
            db.session.commit()
            st.success(f"Import complete: {imported} imported, {skipped} skipped.")
        except UnicodeDecodeError:
            db.session.rollback()
            st.error("Could not read the file as UTF-8 CSV.")
        except csv.Error as error:
            db.session.rollback()
            st.error(f"Could not parse the CSV file: {error}")


def show_movements(business, products):
    st.title("Stock movements")
    if not products:
        st.info("Add a product before recording stock movements.")
        return
    with st.form("stock_movement"):
        product = st.selectbox(
            "Product", products, format_func=lambda item: item.name
        )
        movement_type = st.radio("Movement", ("IN", "OUT"), horizontal=True)
        quantity = st.number_input("Quantity", min_value=1, value=1, step=1)
        note = st.text_input("Note (optional)")
        submitted = st.form_submit_button("Record movement", type="primary")
    if submitted:
        if movement_type == "OUT" and quantity > product.quantity:
            st.error("Not enough stock available.")
        else:
            product.quantity += quantity if movement_type == "IN" else -quantity
            db.session.add(StockMovement(
                business_id=business.id,
                product_id=product.id,
                movement_type=movement_type,
                quantity=quantity,
                note=note.strip() or None,
            ))
            db.session.commit()
            st.success("Stock movement recorded.")
            st.rerun()
    st.subheader("Recent movements")
    movements = StockMovement.query.filter_by(
        business_id=business.id
    ).order_by(StockMovement.created_at.desc()).limit(100).all()
    st.dataframe([
        {
            "Date": movement.created_at.strftime("%Y-%m-%d %H:%M"),
            "Product": movement.product.name,
            "Type": movement.movement_type,
            "Quantity": movement.quantity,
            "Note": movement.note or "",
        }
        for movement in movements
    ], width="stretch")


def show_suppliers(business):
    st.title("Suppliers")
    with st.expander("Add supplier", expanded=False):
        with st.form("add_supplier"):
            name = st.text_input("Supplier name")
            email = st.text_input("Email")
            phone = st.text_input("Phone")
            lead_time = st.number_input("Lead time (days)", min_value=0, value=7)
            submitted = st.form_submit_button("Add supplier", type="primary")
        if submitted:
            if not name.strip():
                st.error("Supplier name is required.")
            else:
                db.session.add(Supplier(
                    business_id=business.id,
                    name=name.strip(),
                    email=email.strip() or None,
                    phone=phone.strip() or None,
                    lead_time_days=lead_time,
                ))
                db.session.commit()
                st.success("Supplier added.")
                st.rerun()
    suppliers = Supplier.query.filter_by(business_id=business.id).order_by(
        Supplier.name
    ).all()
    st.dataframe([
        {
            "Supplier": supplier.name,
            "Email": supplier.email or "—",
            "Phone": supplier.phone or "—",
            "Lead time (days)": supplier.lead_time_days,
        }
        for supplier in suppliers
    ], width="stretch")
    if suppliers:
        supplier = st.selectbox(
            "Edit supplier",
            suppliers,
            format_func=lambda item: item.name,
        )
        with st.form(f"edit_supplier_{supplier.id}"):
            name = st.text_input("Name", value=supplier.name)
            email = st.text_input("Email", value=supplier.email or "")
            phone = st.text_input("Phone", value=supplier.phone or "")
            lead_time = st.number_input(
                "Lead time (days)", min_value=0, value=supplier.lead_time_days
            )
            submitted = st.form_submit_button("Save supplier")
        if submitted:
            if not name.strip():
                st.error("Supplier name is required.")
            else:
                supplier.name = name.strip()
                supplier.email = email.strip() or None
                supplier.phone = phone.strip() or None
                supplier.lead_time_days = lead_time
                db.session.commit()
                st.success("Supplier updated.")
                st.rerun()
        confirm = st.checkbox(
            f"Confirm deleting {supplier.name}", key=f"delete_supplier_{supplier.id}"
        )
        if st.button("Delete supplier", disabled=not confirm):
            Product.query.filter_by(
                business_id=business.id, supplier_id=supplier.id
            ).update({"supplier_id": None})
            db.session.delete(supplier)
            db.session.commit()
            st.success("Supplier deleted.")
            st.rerun()


def show_intelligence(business, products):
    st.title("Inventory intelligence")
    total_units = sum(product.quantity for product in products)
    cost = sum(product.quantity * (product.cost_price or 0) for product in products)
    retail = sum(product.quantity * (product.price or 0) for product in products)
    healthy = [product for product in products
               if product.quantity > product.reorder_level]
    low = [product for product in products
           if 0 < product.quantity <= product.reorder_level]
    out = [product for product in products if product.quantity <= 0]
    metrics = st.columns(5)
    metrics[0].metric("Products", len(products))
    metrics[1].metric("Units", total_units)
    metrics[2].metric("Inventory cost", money(cost, business))
    metrics[3].metric("Retail value", money(retail, business))
    metrics[4].metric("Potential profit", money(retail - cost, business))
    stock_health = round(len(healthy) * 100 / len(products)) if products else 0
    st.progress(stock_health / 100, text=f"Stock health · {stock_health}%")
    categories = {}
    for product in products:
        category = product.category or "Uncategorized"
        categories[category] = categories.get(category, 0) + (
            product.quantity * (product.cost_price or 0)
        )
    left, right = st.columns(2)
    with left:
        st.subheader("Inventory value by category")
        st.bar_chart(categories)
    with right:
        st.subheader("Highest inventory cost")
        st.dataframe(
            product_rows(sorted(
                products,
                key=lambda item: item.quantity * (item.cost_price or 0),
                reverse=True,
            )[:5], business),
            width="stretch",
        )
    st.caption(
        f"{len(healthy)} healthy · {len(low)} low stock · {len(out)} out of stock"
    )


def show_alerts(business, products):
    st.title("Alerts")
    today = date.today()
    expiry_window = today + timedelta(days=30)
    alerts = []
    for product in products:
        if product.quantity <= 0:
            alerts.append(("Critical", "Out of stock", product,
                           f"Reorder at least {max(product.reorder_level, 1)}."))
        elif product.quantity <= product.reorder_level:
            alerts.append(("Warning", "Low stock", product,
                           f"Reorder {product.reorder_level - product.quantity}."))
        if business.expiry_tracking and product.expiry_date:
            if product.expiry_date < today:
                alerts.append(("Critical", "Expired", product,
                               f"Expired on {product.expiry_date}."))
            elif product.expiry_date <= expiry_window:
                alerts.append(("Warning", "Expiring soon", product,
                               f"Expires on {product.expiry_date}."))
    critical = sum(alert[0] == "Critical" for alert in alerts)
    warning = sum(alert[0] == "Warning" for alert in alerts)
    columns = st.columns(3)
    columns[0].metric("Total alerts", len(alerts))
    columns[1].metric("Critical", critical)
    columns[2].metric("Warnings", warning)
    if not alerts:
        st.success("No active alerts.")
    for severity, title, product, detail in alerts:
        (st.error if severity == "Critical" else st.warning)(
            f"**{title}: {product.name}** — {detail}"
        )


def show_search(business):
    st.title("Search")
    query = st.text_input("Search products and suppliers", key="global_search")
    if query:
        pattern = f"%{query.strip()}%"
        products = Product.query.filter(
            Product.business_id == business.id,
            db.or_(
                Product.name.ilike(pattern),
                Product.sku.ilike(pattern),
                Product.category.ilike(pattern),
            ),
        ).all()
        suppliers = Supplier.query.filter(
            Supplier.business_id == business.id,
            Supplier.name.ilike(pattern),
        ).all()
        st.subheader("Products")
        st.dataframe(product_rows(products, business), width="stretch")
        st.subheader("Suppliers")
        st.dataframe([
            {"Supplier": supplier.name, "Email": supplier.email or "—",
             "Phone": supplier.phone or "—"}
            for supplier in suppliers
        ], width="stretch")


def run():
    if not os.environ.get("DATABASE_URL"):
        try:
            if "DATABASE_URL" in st.secrets:
                os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]
        except FileNotFoundError:
            pass

    flask_app = get_flask_app()
    with flask_app.app_context():
        business = Business.query.first()
        st.sidebar.title("📦 StockWise")
        st.sidebar.caption(business.name if business else "Inventory intelligence")
        page = st.sidebar.radio("Workspace", PAGES, label_visibility="collapsed")
        if business:
            st.sidebar.divider()
            st.sidebar.metric("Products", Product.query.filter_by(
                business_id=business.id
            ).count())
            st.sidebar.metric("Active alerts", sum(
                product.quantity <= product.reorder_level
                for product in get_products(business)
            ))

        if not business:
            show_setup()
            return
        if page == "Settings":
            show_setup(business)
            return
        products = get_products(business)
        if page == "Overview":
            show_overview(business, products)
        elif page == "Inventory":
            show_inventory(business, products)
        elif page == "Add product":
            st.title("Add product")
            product_form(business)
        elif page == "Import inventory":
            show_import(business)
        elif page == "Stock movements":
            show_movements(business, products)
        elif page == "Suppliers":
            show_suppliers(business)
        elif page == "Intelligence":
            show_intelligence(business, products)
        elif page == "Alerts":
            show_alerts(business, products)
        elif page == "Search":
            show_search(business)


run()
