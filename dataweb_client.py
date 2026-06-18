import argparse
import base64
import json
import os
import re
import ssl
import sys
import time
from pathlib import Path
from urllib import error, request

import pandas as pd


BASE_URL = "https://datawebws.usitc.gov/dataweb"
RUN_REPORT_URL = f"{BASE_URL}/api/v2/report2/runReport"

DEFAULT_HTS_GROUP = "All USITC format"

DEFAULT_HTS_CODES = [
    "7610", "7604", "73069010", "7308909590", "730890", "7214200000",
    "7610900080", "73063050", "731816", "8302303060", "73182100",
    "7616107030", "8479899599", "7326908688", "731815", "73082000",
    "850421", "8536908530", "8535400000", "8537200020", "854460",
    "85389000", "853710", "85364900", "850422", "85462000",
    "8536308000", "8537109120", "7326908605", "850423", "8536200040",
    "85369080", "84122100", "83024960", "8535210000", "8504314065",
    "8479899899", "850434", "85011060", "854620", "853529",
    "8479909596", "8537109170", "84834050", "853720", "8501",
    "8538906000", "8536200020", "8535904000", "84798995", "85371090",
    "84879000", "84718010", "85013140",
]

METRIC_CODES = {
    "customs_value": "CONS_CUSTOMS_VALUE",
    "first_unit": "CONS_FIR_UNIT_QUANT",
    "second_unit": "CONS_SEC_UNIT_QUANT",
    "landed_duty_paid": "CONS_COST_INS_FREIGHT+CONS_CALC_DUTY",
    "dutiable_value": "CONS_CUSTOMS_VALUE_SUB_DUTY",
    "calculated_duties": "CONS_CALC_DUTY",
    "import_charges": "CONS_CHARGES_INS_FREIGHT",
    "cif_import_value": "CONS_COST_INS_FREIGHT",
    "customs_value_per_first_unit": "#CONS_CUSTOMS_VALUE$CONS_FIR_UNIT_QUANT",
}

METRIC_NAME_MAP = {
    "Customs Value": "Customs Value",
    "First Unit of Quantity": "First Unit",
    "Second Unit of Quantity": "Second Unit",
    "Landed Duty-Paid Value": "Landed Duty-Paid Value",
    "Dutiable Value": "Dutiable Value",
    "Calculated Duties": "Calculated Duties",
    "Import Charges": "Import Charges",
    "CIF Import Value": "CIF Import Value",
}

FILTER_PRESETS = {
    "imports_by_country_annual": {
        "trade_type": "Import",
        "classification_system": "HTS",
        "years": [str(year) for year in range(2013, 2026)],
        "metrics": [
            "customs_value",
            "first_unit",
            "second_unit",
            "landed_duty_paid",
            "dutiable_value",
            "calculated_duties",
            "import_charges",
            "cif_import_value",
        ],
        "country_aggregation": "Break Out Countries",
        "country_select_type": "all",
        "commodity_aggregation": "Break Out Commodities",
        "commodity_granularity": "10",
        "district_aggregation": "Aggregate District",
        "program_aggregation": "Aggregate CSC",
        "provision_aggregation": "Aggregate RPCODE",
        "scale": "1",
        "timeframe_select_type": "fullYears",
        "years_timeline": "Annual",
        "total_records": "20000",
        "export_combine_tables": False,
        "export_raw_data": False,
    },
}


def dedupe_preserve_order(values):
    seen = set()
    out = []
    for value in values:
        value = str(value).strip()
        if value and value not in seen:
            out.append(value)
            seen.add(value)
    return out


def parse_codes_from_text(text):
    return dedupe_preserve_order(re.findall(r"\d+(?:\.\d+)*", text))


def read_hts_codes(path, group_name):
    path = Path(path)
    if not path.exists():
        return []

    lines = path.read_text().splitlines()
    groups = {}
    for line in lines:
        if "-" not in line:
            continue
        name, codes_text = line.split("-", 1)
        name = name.strip()
        codes = parse_codes_from_text(codes_text)
        if name and codes:
            groups[name.lower()] = codes

    if group_name.lower() not in groups:
        available = ", ".join(sorted(groups))
        raise ValueError(f"HTS group '{group_name}' not found in {path}. Available: {available}")

    return groups[group_name.lower()]


def chunked(values, size):
    for start in range(0, len(values), size):
        yield values[start:start + size]


def build_query(hts_codes, years, metrics, preset_name):
    preset = FILTER_PRESETS[preset_name]
    codes = dedupe_preserve_order(hts_codes)
    year_values = [str(year).strip() for year in years if str(year).strip()]
    metric_values = [METRIC_CODES[name] for name in metrics]

    return {
        "savedQueryName": "",
        "savedQueryDesc": "",
        "isOwner": True,
        "runMonthly": False,
        "unitConversion": "0",
        "manualConversions": [],
        "reportOptions": {
            "tradeType": preset["trade_type"],
            "classificationSystem": preset["classification_system"],
        },
        "searchOptions": {
            "MiscGroup": {
                "districts": {
                    "aggregation": preset["district_aggregation"],
                    "districtGroups": {"userGroups": []},
                    "districts": [],
                    "districtsExpanded": [{"name": "All Districts", "value": "all"}],
                    "districtsSelectType": "all",
                },
                "importPrograms": {
                    "aggregation": None,
                    "importPrograms": [],
                    "programsSelectType": "all",
                },
                "extImportPrograms": {
                    "aggregation": preset["program_aggregation"],
                    "extImportPrograms": [],
                    "extImportProgramsExpanded": [],
                    "programsSelectType": "all",
                },
                "provisionCodes": {
                    "aggregation": preset["provision_aggregation"],
                    "provisionCodesSelectType": "all",
                    "rateProvisionCodes": [],
                    "rateProvisionCodesExpanded": [],
                    "rateProvisionGroups": {"systemGroups": []},
                },
            },
            "commodities": {
                "aggregation": preset["commodity_aggregation"],
                "codeDisplayFormat": "YES",
                "commodities": codes,
                "commoditiesExpanded": [{"name": code, "value": code} for code in codes],
                "commoditiesManual": ",".join(codes),
                "commodityGroups": {"systemGroups": [], "userGroups": []},
                "commoditySelectType": "list",
                "granularity": preset["commodity_granularity"],
                "groupGranularity": None,
                "searchGranularity": None,
            },
            "componentSettings": {
                "dataToReport": metric_values,
                "scale": preset["scale"],
                "timeframeSelectType": preset["timeframe_select_type"],
                "years": year_values,
                "startDate": None,
                "endDate": None,
                "startMonth": None,
                "endMonth": None,
                "yearsTimeline": preset["years_timeline"],
            },
            "countries": {
                "aggregation": preset["country_aggregation"],
                "countries": [],
                "countriesExpanded": [{"name": "All Countries", "value": "all"}],
                "countriesSelectType": preset["country_select_type"],
                "countryGroups": {"systemGroups": [], "userGroups": []},
            },
        },
        "sortingAndDataFormat": {
            "DataSort": {
                "columnOrder": [],
                "fullColumnOrder": [],
                "sortOrder": [],
            },
            "reportCustomizations": {
                "exportCombineTables": preset["export_combine_tables"],
                "showAllSubtotal": True,
                "subtotalRecords": "",
                "totalRecords": preset["total_records"],
                "exportRawData": preset["export_raw_data"],
            },
        },
        "deletedCountryUserGroups": [],
        "deletedCommodityUserGroups": [],
        "deletedDistrictUserGroups": [],
    }


def get_columns(column_groups, columns=None):
    if columns is None:
        columns = []

    for group in column_groups:
        if isinstance(group, dict) and "columns" in group:
            get_columns(group["columns"], columns)
        elif isinstance(group, dict) and "label" in group:
            columns.append(group["label"])
        elif isinstance(group, list):
            get_columns(group, columns)

    return columns


def get_rows(rows):
    return [[entry.get("value") for entry in row["rowEntries"]] for row in rows]


def is_year_column(column):
    return bool(re.fullmatch(r"\d{4}", str(column)))


def table_to_metric_frame(table):
    columns = get_columns(table["column_groups"])
    rows = get_rows(table["row_groups"][0]["rowsNew"])
    df = pd.DataFrame(rows, columns=columns)

    year_columns = [col for col in df.columns if is_year_column(col)]
    id_columns = [col for col in df.columns if col not in year_columns]
    key_columns = [col for col in ["HTS Number", "Country", "Description"] if col in id_columns]
    extra_columns = [col for col in id_columns if col not in key_columns]
    tab_name = table.get("tab_name") or table.get("name") or "Value"
    metric_name = METRIC_NAME_MAP.get(tab_name, tab_name)

    long_df = df.melt(
        id_vars=id_columns,
        value_vars=year_columns,
        var_name="year",
        value_name=metric_name,
    )

    if extra_columns:
        rename_extra = {col: f"{metric_name} {col}" for col in extra_columns}
        long_df = long_df.rename(columns=rename_extra)

    return long_df


def response_to_dataframe(payload):
    tables = payload["dto"]["tables"]
    frames = [table_to_metric_frame(table) for table in tables]
    key_columns = ["HTS Number", "Country", "Description", "year"]

    merged = frames[0]
    for frame in frames[1:]:
        merge_keys = [col for col in key_columns if col in merged.columns and col in frame.columns]
        merged = pd.merge(merged, frame, on=merge_keys, how="outer")

    return merged


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


def make_dash_ready(df):
    rename_columns = {
        "HTS Number": "HTS",
        "Country": "country",
        "Description": "description",
        "First Unit of Quantity": "First Unit",
        "Second Unit of Quantity": "Second Unit",
    }
    dash_df = df.rename(columns=rename_columns).copy()
    dash_df = dash_df.drop(
        columns=[col for col in dash_df.columns if col.endswith(" Quantity Description")],
        errors="ignore",
    )

    metric_columns = [
        col for col in METRIC_NAME_MAP.values()
        if col in dash_df.columns
    ]
    keep_columns = ["HTS", "description", "country", "year"] + metric_columns
    dash_df = dash_df[[col for col in keep_columns if col in dash_df.columns]]

    dash_df["HTS"] = dash_df["HTS"].astype(str).str.replace(r"\.0$", "", regex=True)
    dash_df["year"] = pd.to_numeric(dash_df["year"], errors="coerce").astype("Int64")
    for col in metric_columns:
        dash_df[col] = pd.to_numeric(dash_df[col], errors="coerce").fillna(0)

    group_keys = ["HTS", "description", "country", "year"]
    dash_df = dash_df.groupby(group_keys, as_index=False)[metric_columns].sum()

    if {"Customs Value", "First Unit"}.issubset(dash_df.columns):
        dash_df["$/unit"] = 0.0
        nonzero_unit = dash_df["First Unit"] != 0
        dash_df.loc[nonzero_unit, "$/unit"] = (
            dash_df.loc[nonzero_unit, "Customs Value"] /
            dash_df.loc[nonzero_unit, "First Unit"]
        )

    return dash_df


def post_report(token, request_data, verify_tls=True):
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Authorization": f"Bearer {token}",
    }
    http_request = request.Request(
        RUN_REPORT_URL,
        data=json.dumps(request_data).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    context = None if verify_tls else ssl._create_unverified_context()
    with request.urlopen(http_request, timeout=180, context=context) as response:
        return json.loads(response.read().decode("utf-8"))


def jwt_expiration(token):
    parts = token.split(".")
    if len(parts) != 3:
        return None

    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload.encode("utf-8"))
        return json.loads(decoded).get("exp")
    except (ValueError, json.JSONDecodeError):
        return None


def resolve_hts_codes(args):
    if args.hts:
        return dedupe_preserve_order(args.hts)

    if args.hts_file:
        return read_hts_codes(args.hts_file, args.hts_group)

    return DEFAULT_HTS_CODES


def parse_args():
    parser = argparse.ArgumentParser(
        description="Download USITC DataWeb HTS import data with predefined filters."
    )
    parser.add_argument("--hts", nargs="*", help="HTS codes to query.")
    parser.add_argument("--hts-file", default="hts_codes.txt", help="File containing HTS groups.")
    parser.add_argument("--hts-group", default=DEFAULT_HTS_GROUP, help="Group name in --hts-file.")
    parser.add_argument(
        "--preset",
        default="imports_by_country_annual",
        choices=sorted(FILTER_PRESETS),
        help="Predefined DataWeb filter set.",
    )
    parser.add_argument("--years", nargs="*", help="Override preset years, e.g. --years 2020 2021.")
    parser.add_argument(
        "--metrics",
        nargs="*",
        choices=sorted(METRIC_CODES),
        help="Override preset metrics.",
    )
    parser.add_argument("--batch-size", type=int, default=20, help="HTS codes per API request.")
    parser.add_argument("--output-dir", default="data/cache/batches")
    parser.add_argument("--combined-output", default="data/cache/combined_imports.csv")
    parser.add_argument(
        "--dash-ready-output",
        default="data/cache/dash_ready_trade_data.csv",
        help="Normalized CSV for the Dash plotting app.",
    )
    parser.add_argument(
        "--raw-output-dir",
        default="data/cache/raw_api",
        help="Directory for raw query and response JSON files.",
    )
    parser.add_argument(
        "--no-save-raw-json",
        action="store_true",
        help="Do not save raw DataWeb query/response JSON files.",
    )
    parser.add_argument("--token-env", default="DATAWEB_API_TOKEN")
    parser.add_argument(
        "--insecure-skip-tls-verify",
        action="store_true",
        help="Disable TLS certificate verification for corporate/self-signed certificate chains.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print first request payload only.")
    return parser.parse_args()


def main():
    args = parse_args()
    preset = FILTER_PRESETS[args.preset]
    hts_codes = resolve_hts_codes(args)
    years = args.years or preset["years"]
    metrics = args.metrics or preset["metrics"]

    if not hts_codes:
        print("No HTS codes found.", file=sys.stderr)
        return 2

    batches = list(chunked(hts_codes, args.batch_size))
    first_query = build_query(batches[0], years, metrics, args.preset)

    if args.dry_run:
        print(json.dumps(first_query, indent=2))
        print(f"\nHTS codes: {len(hts_codes)} across {len(batches)} batch(es).", file=sys.stderr)
        return 0

    token = os.environ.get(args.token_env)
    if not token:
        print(f"Set {args.token_env} to your DataWeb API key.", file=sys.stderr)
        return 2

    expires_at = jwt_expiration(token)
    if expires_at is not None and expires_at <= time.time():
        print(
            f"The DataWeb API key in {args.token_env} is expired. "
            "Generate a new key at https://dataweb.usitc.gov/api-key.",
            file=sys.stderr,
        )
        return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_output_dir = Path(args.raw_output_dir)

    frames = []
    for batch_index, hts_batch in enumerate(batches, start=1):
        query = build_query(hts_batch, years, metrics, args.preset)
        batch_file = output_dir / f"{args.preset}_batch_{batch_index:03d}.csv"
        print(f"Downloading batch {batch_index}/{len(batches)} ({len(hts_batch)} HTS codes)...")

        if not args.no_save_raw_json:
            write_json(raw_output_dir / f"{args.preset}_batch_{batch_index:03d}_query.json", query)

        try:
            payload = post_report(token, query, verify_tls=not args.insecure_skip_tls_verify)
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            print(f"DataWeb API error {exc.code} on batch {batch_index}: {body}", file=sys.stderr)
            return 1
        except error.URLError as exc:
            print(f"DataWeb connection error on batch {batch_index}: {exc}", file=sys.stderr)
            if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                print(
                    "If you are behind a corporate TLS proxy, retry with "
                    "--insecure-skip-tls-verify.",
                    file=sys.stderr,
                )
            return 1

        if not args.no_save_raw_json:
            write_json(raw_output_dir / f"{args.preset}_batch_{batch_index:03d}_response.json", payload)

        df = response_to_dataframe(payload)
        df.insert(0, "download_batch", batch_index)
        df.insert(1, "requested_hts_codes", ",".join(hts_batch))
        df.to_csv(batch_file, index=False)
        frames.append(df)
        print(f"Wrote {len(df):,} rows to {batch_file}")

    combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    combined_output = Path(args.combined_output)
    combined_output.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(combined_output, index=False)
    print(f"Wrote {len(combined):,} combined rows to {combined_output}")

    dash_ready = make_dash_ready(combined)
    dash_ready_output = Path(args.dash_ready_output)
    dash_ready_output.parent.mkdir(parents=True, exist_ok=True)
    dash_ready.to_csv(dash_ready_output, index=False)
    print(f"Wrote {len(dash_ready):,} Dash-ready rows to {dash_ready_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
