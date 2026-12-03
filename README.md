# StockWise

StockWise is an inventory management app built with Streamlit and Flask-SQLAlchemy.
It includes a dashboard, inventory catalog, CSV import, stock movements, supplier
management, inventory insights, alerts, and workspace settings.

## Run locally

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The app creates a local SQLite database automatically. To use another database,
set `DATABASE_URL` in the environment or in Streamlit secrets:

```toml
DATABASE_URL = "postgresql+psycopg://user:password@host:5432/database"
```

## Deploy on Streamlit Community Cloud

1. Push this repository into GitHub.
2. In [Streamlit Community Cloud](https://share.streamlit.io/), create an app from
   this repository and select `streamlit_app.py` as the entry point.
3. If you need data to survive app restarts, configure a persistent database and
   add its connection string as the `DATABASE_URL` secret in the app settings.
   The default SQLite database on Community Cloud is not durable across rebuilds.
