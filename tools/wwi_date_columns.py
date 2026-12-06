"""Adds the Date columns the WWI cube project expects to a local copy of WideWorldImportersDW.

The public WideWorldImportersDW backups have 14 columns in Dimension.Date; the sample cube's data source view has 62.
The rest are added as computed columns derived from [Date], [Fiscal Year] and [Fiscal Month Number]. Their labels are
our own, not the original ones, which is enough for an equivalence test: both engines read the same values.

Usage: python tools/wwi_date_columns.py [--server <instance>] [--database WideWorldImportersDW]
"""
import argparse

import pyodbc

Y, M, D = "YEAR([Date])", "MONTH([Date])", "DAY([Date])"
Q, H = "DATEPART(quarter, [Date])", "((MONTH([Date]) - 1) / 6 + 1)"
W, DOY, DOW = "DATEPART(week, [Date])", "DATEPART(dayofyear, [Date])", "DATEPART(weekday, [Date])"
FQ, FH = "(([Fiscal Month Number] - 1) / 3 + 1)", "(([Fiscal Month Number] - 1) / 6 + 1)"
BM = f"DATEFROMPARTS({Y}, {M}, 1)"
BQ = f"DATEFROMPARTS({Y}, ({Q} - 1) * 3 + 1, 1)"
BH = f"DATEFROMPARTS({Y}, ({H} - 1) * 6 + 1, 1)"
BY = f"DATEFROMPARTS({Y}, 1, 1)"


def s(x):
    return f"CONVERT(nvarchar(10), {x})"


def key(d):
    return f"(YEAR({d}) * 10000 + MONTH({d}) * 100 + DAY({d}))"


COLUMNS = {
    "DateKey": f"({Y} * 10000 + {M} * 100 + {D})",
    "Date Key": f"({Y} * 10000 + {M} * 100 + {D})",
    "Day of Year": s(DOY), "Day of Year Number": DOY,
    "Day of Week": "DATENAME(weekday, [Date])", "Day of Week Number": DOW,
    "Week of Year": s(W), "Quarter": f"N'Q' + {s(Q)}", "Half of Year": f"N'H' + {s(H)}",
    "Beginning of Month": f"CONVERT(datetime, {BM})", "Beginning of Quarter": f"CONVERT(datetime, {BQ})",
    "Beginning of Half Year": f"CONVERT(datetime, {BH})", "Beginning of Year": f"CONVERT(datetime, {BY})",
    "Beginning of Month Label": f"FORMAT({BM}, 'MMMM yyyy', 'en-US')",
    "Beginning of Month Label Short": f"FORMAT({BM}, 'MMM yy', 'en-US')",
    "Beginning of Quarter Label": f"N'Quarter of ' + FORMAT({BQ}, 'MMMM yyyy', 'en-US')",
    "Beginning of Quarter Label Short": f"N'Q of ' + FORMAT({BQ}, 'MMM yy', 'en-US')",
    "Beginning of Half Year Label": f"N'Half of ' + FORMAT({BH}, 'MMMM yyyy', 'en-US')",
    "Beginning of Half Year Label Short": f"N'H of ' + FORMAT({BH}, 'MMM yy', 'en-US')",
    "Beginning of Year Label": f"N'Year ' + {s(Y)}", "Beginning of Year Label Short": f"N'Y' + {s(Y)}",
    "Calendar Day Label": "FORMAT([Date], 'd MMMM yyyy', 'en-US')",
    "Calendar Day Label Short": "FORMAT([Date], 'yyyy-MM-dd', 'en-US')",
    "Calendar Week Number": W, "Calendar Week Label": f"N'CY' + {s(Y)} + N'-W' + {s(W)}",
    "Calendar Month Year Label": f"N'CY' + {s(Y)} + N'-' + FORMAT([Date], 'MMM', 'en-US')",
    "Calendar Quarter Number": Q, "Calendar Quarter Label": f"N'CY Q' + {s(Q)}",
    "Calendar Quarter Year Label": f"N'CY' + {s(Y)} + N'-Q' + {s(Q)}",
    "Calendar Half of Year Number": H, "Calendar Half of Year Label": f"N'CY H' + {s(H)}",
    "Calendar Year Half of Year Label": f"N'CY' + {s(Y)} + N'-H' + {s(H)}",
    "Fiscal Quarter Number": FQ, "Fiscal Quarter Label": f"N'FY Q' + {s(FQ)}",
    "Fiscal Half of Year Number": FH, "Fiscal Half of Year Label": f"N'FY H' + {s(FH)}",
    "Year Week Key": f"({Y} * 100 + {W})", "Year Month Key": f"({Y} * 100 + {M})",
    "Year Quarter Key": f"({Y} * 10 + {Q})", "Year Half of Year Key": f"({Y} * 10 + {H})",
    "Beginning of Month Key": key(BM), "Beginning of Quarter Key": key(BQ),
    "Beginning of Half Year Key": key(BH), "Beginning of Year Key": key(BY),
    "Fiscal Year Month Key": "([Fiscal Year] * 100 + [Fiscal Month Number])",
    "Fiscal Year Quarter Key": f"([Fiscal Year] * 10 + {FQ})",
    "Fiscal Year Half of Year Key": f"([Fiscal Year] * 10 + {FH})",
    "Year Key": Y,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=r"(localdb)\MSSQLLocalDB")
    ap.add_argument("--database", default="WideWorldImportersDW")
    a = ap.parse_args()
    cn = pyodbc.connect(f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={a.server};DATABASE={a.database};"
                        "Trusted_Connection=yes;TrustServerCertificate=yes", autocommit=True)
    have = {r[0].lower() for r in cn.execute("SELECT name FROM sys.columns WHERE object_id = OBJECT_ID('Dimension.Date')")}
    added = 0
    for name, expr in COLUMNS.items():
        if name.lower() not in have:
            cn.execute(f"ALTER TABLE Dimension.[Date] ADD [{name}] AS {expr}")
            added += 1
    print(f"added {added} of {len(COLUMNS)} columns")


if __name__ == "__main__":
    main()
