import os
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, callback_context, dash_table, dcc, html
from plotly.colors import qualitative as q


DEFAULT_DATA_PATH = Path("data/cache/dash_ready_trade_data.csv")
FALLBACK_DATA_PATH = DEFAULT_DATA_PATH
DATA_PATH = Path(os.environ.get("TRADE_DATA_CSV", DEFAULT_DATA_PATH))
if not DATA_PATH.exists():
    DATA_PATH = FALLBACK_DATA_PATH
if not DATA_PATH.exists():
    raise SystemExit(
        "No cached trade dataset found. Run `python dataweb_client.py` first "
        "to create data/cache/dash_ready_trade_data.csv."
    )

IDENTITY_COLUMNS = ["HTS", "description", "country", "year"]
UNIT_PRICE = "$/unit"

COUNTRY_COLORS = {
    "Rest of World": "#8d99ae",
    "Rest of ASEAN": "#b9ddf1",
    "Australia": "#fddc02",
    "Belgium": "#ffa15a",
    "Brazil": "#ef553b",
    "Cambodia": "#93c0df",
    "Canada": "#36711f",
    "Chile": "#ff6692",
    "China": "#e20000",
    "Egypt": "#ab62fb",
    "France": "#13375a",
    "Germany": "#000000",
    "Hong Kong": "#ff98ff",
    "Hungary": "#e5a07c",
    "India": "#f9d33c",
    "Indonesia": "#a80000",
    "Ireland": "#499c2b",
    "Israel": "#8bcee8",
    "Italy": "#ff98b7",
    "Japan": "#912785",
    "Malaysia": "#4878a6",
    "Mexico": "#e7c4e4",
    "Netherlands": "#f6b900",
    "New Zealand": "#00cc97",
    "Poland": "#ffff00",
    "Singapore": "#ca66c0",
    "South Korea": "#ff9500",
    "Spain": "#ffcb51",
    "Sweden": "#636efb",
    "Switzerland": "#bb0000",
    "Taiwan": "#41c151",
    "Thailand": "#6a9bc3",
    "Turkey": "#933c06",
    "UK": "#123557",
    "Vietnam": "#2a5782",
    "Algeria": "#6a9bc3",
}

FALLBACK_PALETTE = (
    q.Dark24 + q.Safe + q.Set3 + q.Bold + q.Pastel + q.T10 + q.Alphabet
)


def country_color(country):
    country = str(country)
    if country in COUNTRY_COLORS:
        return COUNTRY_COLORS[country]
    return FALLBACK_PALETTE[abs(hash(country)) % len(FALLBACK_PALETTE)]


def load_data(path):
    df = pd.read_csv(path)
    rename_columns = {
        "HTS Number": "HTS",
        "Country": "country",
        "Description": "description",
        "First Unit of Quantity": "First Unit",
        "Second Unit of Quantity": "Second Unit",
    }
    df = df.rename(columns=rename_columns)

    for col in IDENTITY_COLUMNS:
        if col not in df.columns:
            raise ValueError(f"{path} is missing required column: {col}")

    df["HTS"] = df["HTS"].astype(str).str.replace(r"\.0$", "", regex=True)
    df["country"] = df["country"].astype(str)
    df["description"] = df["description"].astype(str)
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["year"])
    for col in ["HTS", "country", "description"]:
        df = df[~df[col].str.lower().isin(["", "nan", "none", "<na>"])]

    for col in df.columns:
        if col not in IDENTITY_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    if UNIT_PRICE not in df.columns and {"Customs Value", "First Unit"}.issubset(df.columns):
        df[UNIT_PRICE] = 0.0
        nonzero_unit = df["First Unit"] != 0
        df.loc[nonzero_unit, UNIT_PRICE] = (
            df.loc[nonzero_unit, "Customs Value"] / df.loc[nonzero_unit, "First Unit"]
        )

    return df


master_df = load_data(DATA_PATH)
value_columns = [
    col for col in master_df.columns
    if col not in IDENTITY_COLUMNS and pd.api.types.is_numeric_dtype(master_df[col])
]
years = sorted(master_df["year"].dropna().astype(int).unique().tolist())
countries = sorted(master_df["country"].dropna().unique().tolist())
hts_lookup = (
    master_df[["HTS", "description"]]
    .drop_duplicates("HTS")
    .sort_values("HTS")
)
hts_options = [
    {"label": f"{row.HTS} - {row.description}", "value": row.HTS}
    for row in hts_lookup.itertuples(index=False)
]


def first_available_metric():
    preferred = ["Customs Value", "First Unit", UNIT_PRICE]
    for metric in preferred:
        if metric in value_columns:
            return metric
    return value_columns[0]


def default_selections():
    metric = first_available_metric()
    candidates = master_df[master_df[metric].fillna(0) != 0]
    if candidates.empty:
        row = master_df.iloc[0]
    else:
        row = candidates.sort_values("year", ascending=False).iloc[0]
    return row["HTS"], int(row["year"]), metric


DEFAULT_HTS_VALUE, DEFAULT_YEAR_VALUE, DEFAULT_METRIC = default_selections()


def aggregate_metric(df, group_cols, metric):
    if df.empty:
        return pd.DataFrame(columns=group_cols + [metric])

    if not group_cols:
        if metric == UNIT_PRICE and {"Customs Value", "First Unit"}.issubset(df.columns):
            customs_value = df["Customs Value"].sum()
            first_unit = df["First Unit"].sum()
            value = customs_value / first_unit if first_unit else 0
        else:
            value = df[metric].sum()
        return pd.DataFrame({metric: [value]})

    if metric == UNIT_PRICE and {"Customs Value", "First Unit"}.issubset(df.columns):
        grouped = (
            df.groupby(group_cols, dropna=False)
            .agg({"Customs Value": "sum", "First Unit": "sum"})
            .reset_index()
        )
        grouped[metric] = 0.0
        nonzero_unit = grouped["First Unit"] != 0
        grouped.loc[nonzero_unit, metric] = (
            grouped.loc[nonzero_unit, "Customs Value"] /
            grouped.loc[nonzero_unit, "First Unit"]
        )
        return grouped[group_cols + [metric]]

    return (
        df.groupby(group_cols, dropna=False)[metric]
        .sum()
        .reset_index()
    )


def filtered_data(selected_hts, selected_years, selected_countries):
    df = master_df[
        master_df["HTS"].isin(selected_hts) &
        master_df["year"].isin(selected_years)
    ]
    if selected_countries:
        df = df[df["country"].isin(selected_countries)]
    return df


def top_countries_for_metric(df, metric, top_n):
    ranking = aggregate_metric(df, ["country"], metric)
    ranking = ranking[ranking[metric] != 0].sort_values(metric, ascending=False)
    return ranking["country"].head(max(top_n or 1, 1)).tolist()


def add_rest_of_world(df, top_countries, group_cols, metric):
    top_df = df[df["country"].isin(top_countries)]
    rest_df = df[~df["country"].isin(top_countries)]
    grouped = aggregate_metric(top_df, group_cols, metric)

    if rest_df.empty:
        return grouped

    rest_group_cols = [col for col in group_cols if col != "country"]
    if rest_group_cols:
        rest_grouped = aggregate_metric(rest_df, rest_group_cols, metric)
    else:
        rest_grouped = aggregate_metric(rest_df.assign(_all="all"), ["_all"], metric).drop(columns="_all")
    rest_grouped["country"] = "Rest of World"
    return pd.concat([grouped, rest_grouped[group_cols + [metric]]], ignore_index=True)


def metric_label(metric):
    labels = {
        "Customs Value": "Import Customs Value (USD)",
        "First Unit": "First Unit of Quantity",
        "Second Unit": "Second Unit of Quantity",
        UNIT_PRICE: "Customs Value per First Unit",
    }
    return labels.get(metric, metric)


def make_empty_figure(message):
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font={"size": 16, "color": "#566"},
    )
    fig.update_layout(
        template="plotly_white",
        height=620,
        margin={"l": 70, "r": 30, "t": 70, "b": 80},
    )
    return fig


def add_metric_traces(fig, df, metric, group_options, bar_mode, top_n):
    by_hts = "by_hts" in group_options
    by_year = "by_year" in group_options
    time_series = "time_series" in group_options
    top_countries = top_countries_for_metric(df, metric, top_n)
    if not top_countries:
        return

    if time_series:
        grouped = add_rest_of_world(df, top_countries, ["year", "country"], metric)
        grouped["country"] = pd.Categorical(
            grouped["country"],
            categories=top_countries + ["Rest of World"],
            ordered=True,
        )
        grouped = grouped.sort_values(["country", "year"])
        for country, country_df in grouped.groupby("country", observed=False):
            name = str(country) if len(grouped.columns) else metric
            fig.add_trace(go.Bar(
                x=country_df["year"].astype(str),
                y=country_df[metric],
                name=name,
                marker_color=country_color(country),
                hovertemplate=f"{country}<br>Year=%{{x}}<br>{metric_label(metric)}=%{{y:,.2f}}<extra></extra>",
            ))
        return

    group_cols = ["country"]
    if by_hts:
        group_cols.append("HTS")
    if by_year:
        group_cols.append("year")

    grouped = add_rest_of_world(df, top_countries, group_cols, metric)
    grouped["country"] = pd.Categorical(
        grouped["country"],
        categories=top_countries + ["Rest of World"],
        ordered=True,
    )

    if by_hts and by_year:
        for (hts, year), group in grouped.groupby(["HTS", "year"], observed=False):
            add_country_axis_trace(fig, group, metric, f"{metric} | HTS {hts} | {year}")
    elif by_hts:
        for hts, group in grouped.groupby("HTS", observed=False):
            add_country_axis_trace(fig, group, metric, f"{metric} | HTS {hts}")
    elif by_year:
        for year, group in grouped.groupby("year", observed=False):
            add_country_axis_trace(fig, group, metric, f"{metric} | {year}")
    else:
        add_country_axis_trace(fig, grouped, metric, metric)


def add_country_axis_trace(fig, group, metric, name):
    group = group.sort_values("country")
    fig.add_trace(go.Bar(
        x=group["country"].astype(str),
        y=group[metric],
        name=name,
        marker={"color": [country_color(country) for country in group["country"]]},
        hovertemplate=f"Country=%{{x}}<br>{metric_label(metric)}=%{{y:,.2f}}<extra>{name}</extra>",
    ))


def build_figure(selected_hts, selected_metrics, selected_years, group_options, bar_mode, top_n, selected_countries):
    if not selected_hts or not selected_metrics or not selected_years:
        return make_empty_figure("Select at least one HTS code, metric, and year.")

    df = filtered_data(selected_hts, selected_years, selected_countries)
    if df.empty:
        return make_empty_figure("No records match the current filters.")

    fig = go.Figure()
    for metric in selected_metrics:
        if metric in df.columns:
            add_metric_traces(fig, df[df[metric] != 0], metric, group_options, bar_mode, top_n)

    if not fig.data:
        return make_empty_figure("All selected metric values are zero for the current filters.")

    time_series = "time_series" in group_options
    fig.update_layout(
        template="plotly_white",
        barmode=bar_mode,
        title={"text": "HTS Trade Data", "x": 0.02, "xanchor": "left"},
        xaxis={
            "title": "Year" if time_series else "Country",
            "type": "category",
            "categoryorder": "array" if time_series else "category ascending",
            "categoryarray": [str(year) for year in years] if time_series else None,
        },
        yaxis={"title": metric_label(selected_metrics[0]) if len(selected_metrics) == 1 else "Value"},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
        height=620,
        margin={"l": 70, "r": 30, "t": 90, "b": 110},
        hovermode="closest",
    )
    return fig


def summary_cards(df, selected_metrics):
    if df.empty:
        return [
            metric_card("Rows", "0"),
            metric_card("Countries", "0"),
            metric_card("HTS Codes", "0"),
            metric_card("Years", "0"),
        ]

    primary = selected_metrics[0] if selected_metrics else first_available_metric()
    primary_value = aggregate_metric(df, [], primary)[primary].iloc[0] if primary in df.columns else 0
    return [
        metric_card("Rows", f"{len(df):,}"),
        metric_card("Countries", f"{df['country'].nunique():,}"),
        metric_card("HTS Codes", f"{df['HTS'].nunique():,}"),
        metric_card(metric_label(primary), f"{primary_value:,.2f}"),
    ]


def metric_card(label, value):
    return html.Div([
        html.Div(label, className="metric-label"),
        html.Div(value, className="metric-value"),
    ], className="metric-card")


def preview_rows(df, selected_metrics):
    if df.empty:
        return [], []

    columns = ["HTS", "description", "country", "year"] + [
        metric for metric in selected_metrics if metric in df.columns
    ]
    preview = df[columns].copy().head(200)
    table_columns = [{"name": col, "id": col} for col in preview.columns]
    return preview.to_dict("records"), table_columns


app = Dash(__name__)
app.title = "Trade Data Explorer"

app.layout = html.Div([
    html.Div([
        html.Div([
            html.H1("HTS Trade Data"),
            html.Div(f"Source: {DATA_PATH}", className="source-line"),
        ], className="title-block"),
        html.Div(id="summary-cards", className="metrics-row"),
    ], className="topbar"),

    html.Div([
        html.Div([
            html.Label("HTS Codes"),
            dcc.Checklist(
                id="select-all-hts",
                options=[{"label": "Select all", "value": "all"}],
                value=[],
                className="inline-check",
            ),
            dcc.Dropdown(
                id="hts-dropdown",
                options=hts_options,
                multi=True,
                value=[DEFAULT_HTS_VALUE] if hts_options else [],
                placeholder="Select HTS codes",
            ),
        ], className="control-block wide"),

        html.Div([
            html.Label("Metrics"),
            dcc.Dropdown(
                id="metric-dropdown",
                options=[{"label": metric_label(metric), "value": metric} for metric in value_columns],
                multi=True,
                value=[DEFAULT_METRIC],
            ),
        ], className="control-block"),

        html.Div([
            html.Label("Years"),
            dcc.Checklist(
                id="select-all-years",
                options=[{"label": "Select all", "value": "all"}],
                value=[],
                className="inline-check",
            ),
            dcc.Dropdown(
                id="year-dropdown",
                options=[{"label": str(year), "value": year} for year in years],
                value=[DEFAULT_YEAR_VALUE] if years else [],
                multi=True,
            ),
        ], className="control-block"),

        html.Div([
            html.Label("Countries"),
            dcc.Dropdown(
                id="country-dropdown",
                options=[{"label": country, "value": country} for country in countries],
                multi=True,
                placeholder="All countries",
            ),
        ], className="control-block"),

        html.Div([
            html.Label("Segregate Data By"),
            dcc.Checklist(
                id="aggregate-checklist",
                options=[
                    {"label": "HTS code", "value": "by_hts"},
                    {"label": "Year", "value": "by_year"},
                    {"label": "Time series", "value": "time_series"},
                ],
                value=[],
                className="option-stack",
            ),
        ], className="control-block compact"),

        html.Div([
            html.Label("Top Countries"),
            dcc.Input(
                id="top-countries-input",
                type="number",
                value=9,
                min=1,
                max=50,
                step=1,
            ),
        ], className="control-block compact"),

        html.Div([
            html.Label("Bar Mode"),
            dcc.RadioItems(
                id="bar-mode-toggle",
                options=[
                    {"label": "Group", "value": "group"},
                    {"label": "Stack", "value": "stack"},
                ],
                value="group",
                className="option-stack",
            ),
        ], className="control-block compact"),
    ], className="controls-grid"),

    dcc.Graph(id="bar-graph", config={"displaylogo": False, "responsive": True}),

    html.Div([
        html.H2("Filtered Records"),
        dash_table.DataTable(
            id="preview-table",
            page_size=12,
            sort_action="native",
            filter_action="native",
            style_table={"overflowX": "auto"},
            style_cell={
                "fontFamily": "Inter, system-ui, sans-serif",
                "fontSize": "12px",
                "padding": "8px",
                "maxWidth": "360px",
                "overflow": "hidden",
                "textOverflow": "ellipsis",
            },
            style_header={
                "backgroundColor": "#edf2f7",
                "fontWeight": "700",
                "border": "0",
            },
            style_data={"border": "0", "borderBottom": "1px solid #edf2f7"},
        ),
    ], className="table-section"),
], className="page")

app.index_string = """
<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        {%css%}
        <style>
            body { margin: 0; background: #f6f8fb; color: #172033; font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
            .page { padding: 24px; }
            .topbar { display: grid; grid-template-columns: minmax(260px, 1fr) minmax(420px, 1.4fr); gap: 18px; align-items: stretch; margin-bottom: 18px; }
            h1 { font-size: 28px; margin: 0 0 6px; letter-spacing: 0; }
            h2 { font-size: 17px; margin: 0 0 12px; letter-spacing: 0; }
            label { display: block; font-size: 12px; font-weight: 700; color: #435166; margin-bottom: 7px; }
            .source-line { color: #65758b; font-size: 13px; }
            .metrics-row { display: grid; grid-template-columns: repeat(4, minmax(110px, 1fr)); gap: 10px; }
            .metric-card { background: #ffffff; border: 1px solid #dbe3ee; border-radius: 8px; padding: 12px 14px; min-height: 58px; }
            .metric-label { color: #64748b; font-size: 12px; line-height: 1.2; }
            .metric-value { color: #172033; font-size: 19px; font-weight: 750; margin-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            .controls-grid { display: grid; grid-template-columns: minmax(320px, 2fr) minmax(220px, 1fr) minmax(180px, 0.9fr) minmax(220px, 1fr) minmax(150px, 0.7fr) minmax(120px, 0.55fr) minmax(120px, 0.55fr); gap: 12px; align-items: end; margin-bottom: 16px; }
            .control-block { min-width: 0; }
            .control-block input[type="number"] { width: 100%; height: 38px; border: 1px solid #cbd5e1; border-radius: 4px; padding: 0 10px; font-size: 14px; box-sizing: border-box; }
            .inline-check, .option-stack { color: #435166; font-size: 13px; }
            .option-stack label { display: block; font-size: 13px; font-weight: 500; margin-bottom: 4px; }
            #bar-graph { background: #ffffff; border: 1px solid #dbe3ee; border-radius: 8px; padding: 8px; margin-bottom: 16px; }
            .table-section { background: #ffffff; border: 1px solid #dbe3ee; border-radius: 8px; padding: 16px; }
            @media (max-width: 1180px) {
                .topbar { grid-template-columns: 1fr; }
                .controls-grid { grid-template-columns: repeat(2, minmax(220px, 1fr)); }
            }
            @media (max-width: 720px) {
                .page { padding: 14px; }
                .metrics-row, .controls-grid { grid-template-columns: 1fr; }
            }
        </style>
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>
"""


@app.callback(
    Output("hts-dropdown", "value"),
    Input("select-all-hts", "value"),
    Input("hts-dropdown", "value"),
    prevent_initial_call=True,
)
def toggle_select_all_hts(select_all, current_selection):
    triggered_id = next(iter(callback_context.triggered), {}).get("prop_id", "").split(".")[0]
    if triggered_id == "select-all-hts":
        return [option["value"] for option in hts_options] if "all" in select_all else []
    return current_selection


@app.callback(
    Output("year-dropdown", "value"),
    Input("select-all-years", "value"),
    Input("year-dropdown", "value"),
    prevent_initial_call=True,
)
def toggle_select_all_years(select_all, current_selection):
    triggered_id = next(iter(callback_context.triggered), {}).get("prop_id", "").split(".")[0]
    if triggered_id == "select-all-years":
        return years if "all" in select_all else []
    return current_selection


@app.callback(
    Output("bar-graph", "figure"),
    Output("summary-cards", "children"),
    Output("preview-table", "data"),
    Output("preview-table", "columns"),
    Input("hts-dropdown", "value"),
    Input("metric-dropdown", "value"),
    Input("year-dropdown", "value"),
    Input("aggregate-checklist", "value"),
    Input("bar-mode-toggle", "value"),
    Input("top-countries-input", "value"),
    Input("country-dropdown", "value"),
)
def update_dashboard(selected_hts, selected_metrics, selected_years, group_options, bar_mode, top_n, selected_countries):
    selected_hts = selected_hts or []
    selected_metrics = selected_metrics or []
    selected_years = selected_years or []
    group_options = group_options or []
    df = filtered_data(selected_hts, selected_years, selected_countries)
    fig = build_figure(selected_hts, selected_metrics, selected_years, group_options, bar_mode, top_n, selected_countries)
    cards = summary_cards(df, selected_metrics)
    table_data, table_columns = preview_rows(df, selected_metrics)
    return fig, cards, table_data, table_columns


if __name__ == "__main__":
    debug = os.environ.get("DASH_DEBUG", "").lower() in {"1", "true", "yes"}
    app.run(debug=debug, use_reloader=False)
