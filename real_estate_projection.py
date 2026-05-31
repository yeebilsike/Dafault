"""
Real Estate / Construction Project - 10-Year Financial Projection Generator
Outputs multiple CSV sheets covering costs, income, cash flow, and key metrics.
"""

import csv
import os
from datetime import date

# ─────────────────────────────────────────────
#  PROJECT ASSUMPTIONS  (edit these to fit your project)
# ─────────────────────────────────────────────
PROJECT = {
    "name": "Riverside Mixed-Use Development",
    "start_year": 2026,
    "hold_years": 10,

    # Acquisition & Construction Costs
    "land_cost":            2_500_000,
    "hard_construction":   12_000_000,
    "soft_costs_pct":           0.15,   # % of hard construction
    "contingency_pct":          0.08,   # % of hard construction
    "construction_months":        18,   # months to complete

    # Financing
    "total_equity":         4_000_000,
    "loan_amount":         12_000_000,
    "loan_interest_rate":      0.065,   # annual
    "loan_term_years":            25,
    "io_period_years":             2,   # interest-only during construction

    # Income (post-construction, Year 1 stabilized)
    "gross_rental_income":  2_400_000,  # annual
    "vacancy_rate":              0.05,
    "income_growth_rate":        0.03,  # annual rent growth

    # Operating Expenses (Year 1)
    "property_mgmt_pct":         0.08,  # % of EGI
    "property_tax":           120_000,
    "insurance":               36_000,
    "maintenance":             60_000,
    "utilities_common":        24_000,
    "reserves_pct":            0.02,    # % of EGI
    "expense_growth_rate":     0.025,

    # Exit / Disposition
    "exit_cap_rate":           0.055,
    "selling_costs_pct":       0.04,

    # Discount rate for NPV
    "discount_rate":           0.08,
}

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ─────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────

def fmt(v):
    if v is None:
        return ""
    if isinstance(v, float) and abs(v) < 1 and v != 0:
        return f"{v:.2%}"
    return f"${v:,.0f}" if isinstance(v, (int, float)) else str(v)

def pmt(rate, nper, pv):
    """Monthly mortgage payment (principal + interest)."""
    r = rate / 12
    if r == 0:
        return pv / nper
    return pv * r * (1 + r) ** nper / ((1 + r) ** nper - 1)

def npv(rate, cashflows):
    total = 0.0
    for i, cf in enumerate(cashflows):
        total += cf / (1 + rate) ** (i + 1)
    return total

def irr_approx(cashflows, guess=0.10, tol=1e-6, max_iter=1000):
    """Newton-Raphson IRR approximation."""
    r = guess
    for _ in range(max_iter):
        f  = sum(cf / (1 + r) ** t for t, cf in enumerate(cashflows))
        df = sum(-t * cf / (1 + r) ** (t + 1) for t, cf in enumerate(cashflows))
        if df == 0:
            break
        r_new = r - f / df
        if abs(r_new - r) < tol:
            return r_new
        r = r_new
    return r

# ─────────────────────────────────────────────
#  SHEET 1 – PROJECT COST SUMMARY
# ─────────────────────────────────────────────

def build_cost_summary(p):
    hard = p["hard_construction"]
    soft = hard * p["soft_costs_pct"]
    contingency = hard * p["contingency_pct"]
    total_dev = p["land_cost"] + hard + soft + contingency
    total_capitalized = total_dev  # simplified (no pre-dev fees here)

    rows = [
        ["PROJECT COST SUMMARY", "", ""],
        ["Project", p["name"], ""],
        ["Projection Start", str(p["start_year"]), ""],
        ["Generated", str(date.today()), ""],
        ["", "", ""],
        ["CATEGORY", "AMOUNT", "% OF TOTAL DEV COST"],
        ["Land Acquisition", p["land_cost"], p["land_cost"] / total_dev],
        ["Hard Construction Costs", hard, hard / total_dev],
        ["Soft Costs (Architecture, Legal, Permits)", soft, soft / total_dev],
        ["Contingency", contingency, contingency / total_dev],
        ["TOTAL DEVELOPMENT COST", total_dev, 1.0],
        ["", "", ""],
        ["FINANCING", "", ""],
        ["Equity", p["total_equity"], p["total_equity"] / total_dev],
        ["Loan", p["loan_amount"], p["loan_amount"] / total_dev],
        ["TOTAL CAPITALIZATION", p["total_equity"] + p["loan_amount"],
         (p["total_equity"] + p["loan_amount"]) / total_dev],
        ["", "", ""],
        ["Loan-to-Cost (LTC)", p["loan_amount"] / total_dev, ""],
        ["Equity-to-Cost", p["total_equity"] / total_dev, ""],
    ]
    return rows, total_dev

# ─────────────────────────────────────────────
#  SHEET 2 – LOAN AMORTIZATION (annual summary)
# ─────────────────────────────────────────────

def build_amortization(p):
    loan  = p["loan_amount"]
    rate  = p["loan_interest_rate"]
    nper  = p["loan_term_years"] * 12
    io    = p["io_period_years"]
    hold  = p["hold_years"]

    monthly_pmt = pmt(rate, nper, loan)
    balance = loan
    rows = [["LOAN AMORTIZATION (Annual Summary)", "", "", "", "", ""]]
    rows.append(["Year", "Opening Balance", "Total Payment", "Interest Paid",
                 "Principal Paid", "Closing Balance"])

    for yr in range(1, hold + 1):
        open_bal = balance
        yr_interest = 0.0
        yr_principal = 0.0
        yr_payment = 0.0

        for _ in range(12):
            interest = balance * rate / 12
            if yr <= io:
                principal = 0
                payment = interest
            else:
                payment = monthly_pmt
                principal = payment - interest
            yr_interest  += interest
            yr_principal += principal
            yr_payment   += payment
            balance      -= principal

        rows.append([
            p["start_year"] + yr,
            open_bal, yr_payment, yr_interest, yr_principal, balance
        ])

    return rows, balance  # balance = remaining at end of hold

# ─────────────────────────────────────────────
#  SHEET 3 – 10-YEAR INCOME & CASH FLOW PRO FORMA
# ─────────────────────────────────────────────

def build_proforma(p, amort_rows):
    hold  = p["hold_years"]
    gri0  = p["gross_rental_income"]
    ig    = p["income_growth_rate"]
    vac   = p["vacancy_rate"]
    eg    = p["expense_growth_rate"]
    rate  = p["loan_interest_rate"]
    loan  = p["loan_amount"]
    io    = p["io_period_years"]
    nper  = p["loan_term_years"] * 12
    monthly_pmt = pmt(rate, nper, loan)

    headers = ["METRIC"] + [str(p["start_year"] + yr) for yr in range(1, hold + 1)]
    rows = [["10-YEAR INCOME & CASH FLOW PRO FORMA"], headers]

    # collect column data
    gri_list, egi_list, vac_list = [], [], []
    mgmt_list, tax_list, ins_list, maint_list, util_list, res_list, toe_list = [], [], [], [], [], [], []
    noi_list, ds_list, cf_list, coc_list = [], [], [], []

    balance = loan
    for yr in range(1, hold + 1):
        gri = gri0 * (1 + ig) ** (yr - 1)
        vac_loss = gri * vac
        egi = gri - vac_loss

        tax  = p["property_tax"]  * (1 + eg) ** (yr - 1)
        ins  = p["insurance"]     * (1 + eg) ** (yr - 1)
        maint= p["maintenance"]   * (1 + eg) ** (yr - 1)
        util = p["utilities_common"] * (1 + eg) ** (yr - 1)
        mgmt = egi * p["property_mgmt_pct"]
        res  = egi * p["reserves_pct"]
        toe  = tax + ins + maint + util + mgmt + res

        noi  = egi - toe

        # debt service for the year (from amort sheet, row index yr+1 due to headers)
        ds = amort_rows[yr + 1][2]  # Total Payment column

        cf   = noi - ds
        coc  = cf / p["total_equity"]

        gri_list.append(gri); vac_list.append(vac_loss); egi_list.append(egi)
        mgmt_list.append(mgmt); tax_list.append(tax); ins_list.append(ins)
        maint_list.append(maint); util_list.append(util); res_list.append(res)
        toe_list.append(toe); noi_list.append(noi); ds_list.append(ds)
        cf_list.append(cf); coc_list.append(coc)

    def row(label, vals, is_pct=False):
        return [label] + [f"{v:.2%}" if is_pct else v for v in vals]

    rows.append(row("Gross Rental Income (GRI)", gri_list))
    rows.append(row("Vacancy Loss", [-v for v in vac_list]))
    rows.append(row("Effective Gross Income (EGI)", egi_list))
    rows.append([""] * (hold + 1))
    rows.append(["OPERATING EXPENSES"] + [""] * hold)
    rows.append(row("  Property Management", mgmt_list))
    rows.append(row("  Property Tax", tax_list))
    rows.append(row("  Insurance", ins_list))
    rows.append(row("  Maintenance & Repairs", maint_list))
    rows.append(row("  Common Area Utilities", util_list))
    rows.append(row("  Capital Reserves", res_list))
    rows.append(row("Total Operating Expenses", toe_list))
    rows.append([""] * (hold + 1))
    rows.append(row("Net Operating Income (NOI)", noi_list))
    rows.append(row("Debt Service", [-v for v in ds_list]))
    rows.append(row("Cash Flow Before Tax (CFBT)", cf_list))
    rows.append([""] * (hold + 1))
    rows.append(row("Cash-on-Cash Return", coc_list, is_pct=True))
    rows.append(row("Debt Coverage Ratio (DCR)",
                    [round(n / d, 2) if d else 0 for n, d in zip(noi_list, ds_list)]))

    return rows, noi_list, cf_list

# ─────────────────────────────────────────────
#  SHEET 4 – EXIT ANALYSIS & INVESTOR RETURNS
# ─────────────────────────────────────────────

def build_exit_analysis(p, noi_list, cf_list, remaining_loan_balance):
    hold = p["hold_years"]
    exit_noi = noi_list[-1]  # Year 10 NOI
    gross_sale = exit_noi / p["exit_cap_rate"]
    selling_costs = gross_sale * p["selling_costs_pct"]
    net_sale = gross_sale - selling_costs - remaining_loan_balance
    total_equity_invested = p["total_equity"]

    # Equity multiple & IRR
    equity_cfs = [-total_equity_invested] + cf_list[:-1] + [cf_list[-1] + net_sale]
    irr = irr_approx(equity_cfs)
    npv_val = npv(p["discount_rate"], equity_cfs[1:]) + equity_cfs[0]
    equity_multiple = (sum(cf_list) + net_sale) / total_equity_invested

    total_dev_cost = (p["land_cost"] + p["hard_construction"] *
                      (1 + p["soft_costs_pct"] + p["contingency_pct"]))

    rows = [
        ["EXIT ANALYSIS & INVESTOR RETURNS", ""],
        ["", ""],
        ["EXIT ASSUMPTIONS", ""],
        ["Exit Year", p["start_year"] + hold],
        ["Year 10 NOI", exit_noi],
        ["Exit Cap Rate", p["exit_cap_rate"]],
        ["Gross Sale Price", gross_sale],
        ["Selling Costs", -selling_costs],
        ["Remaining Loan Balance", -remaining_loan_balance],
        ["Net Sale Proceeds to Equity", net_sale],
        ["", ""],
        ["INVESTOR RETURN METRICS", ""],
        ["Total Equity Invested", total_equity_invested],
        ["Total Cash Flow (10 yrs)", sum(cf_list)],
        ["Net Sale Proceeds", net_sale],
        ["Total Profit", sum(cf_list) + net_sale - 0],  # before equity return of capital
        ["Equity Multiple (EM)", round(equity_multiple, 2)],
        ["IRR (Levered)", irr],
        ["NPV @ Discount Rate", npv_val],
        ["Discount Rate Used", p["discount_rate"]],
        ["", ""],
        ["PROJECT-LEVEL METRICS (Unlevered)", ""],
        ["Total Development Cost", total_dev_cost],
        ["Year 1 NOI", noi_list[0]],
        ["Going-In Cap Rate", noi_list[0] / total_dev_cost],
        ["Exit Cap Rate", p["exit_cap_rate"]],
        ["Gross Sale Price", gross_sale],
        ["Project Profit", gross_sale - selling_costs - total_dev_cost],
    ]
    return rows, irr, equity_multiple

# ─────────────────────────────────────────────
#  SHEET 5 – SENSITIVITY TABLE (Cap Rate vs Growth)
# ─────────────────────────────────────────────

def build_sensitivity(p, noi_list, remaining_loan_balance):
    cap_rates  = [0.045, 0.050, 0.055, 0.060, 0.065, 0.070]
    growth_rates = [0.01, 0.02, 0.03, 0.04, 0.05]

    rows = [["SENSITIVITY ANALYSIS – Exit Value by Cap Rate & Rent Growth Rate"]]
    rows.append(["Exit NOI / Cap Rate →"] + [f"{c:.1%}" for c in cap_rates])

    for g in growth_rates:
        # recalc Year 10 NOI with different growth rate
        gri10 = p["gross_rental_income"] * (1 + g) ** (p["hold_years"] - 1)
        egi10 = gri10 * (1 - p["vacancy_rate"])
        tax10 = p["property_tax"]  * (1 + p["expense_growth_rate"]) ** (p["hold_years"] - 1)
        ins10 = p["insurance"]     * (1 + p["expense_growth_rate"]) ** (p["hold_years"] - 1)
        maint10 = p["maintenance"] * (1 + p["expense_growth_rate"]) ** (p["hold_years"] - 1)
        util10 = p["utilities_common"] * (1 + p["expense_growth_rate"]) ** (p["hold_years"] - 1)
        mgmt10 = egi10 * p["property_mgmt_pct"]
        res10  = egi10 * p["reserves_pct"]
        noi10  = egi10 - (tax10 + ins10 + maint10 + util10 + mgmt10 + res10)

        row = [f"Rent Growth {g:.0%}"]
        for cap in cap_rates:
            sale = noi10 / cap
            net  = sale * (1 - p["selling_costs_pct"]) - remaining_loan_balance
            row.append(round(net, 0))
        rows.append(row)

    return rows

# ─────────────────────────────────────────────
#  WRITE CSV FILES
# ─────────────────────────────────────────────

def write_csv(filename, rows):
    path = os.path.join(OUT_DIR, filename)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        for row in rows:
            formatted = []
            for cell in row:
                if isinstance(cell, float) and 0 < abs(cell) < 1 and "%" not in str(cell):
                    formatted.append(f"{cell:.2%}")
                elif isinstance(cell, (int, float)):
                    formatted.append(round(cell, 2))
                else:
                    formatted.append(cell)
            writer.writerow(formatted)
    print(f"  Written: {filename}")

# ─────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────

def main():
    p = PROJECT
    print(f"\nGenerating 10-Year Financial Projection for: {p['name']}")
    print("=" * 60)

    cost_rows, total_dev = build_cost_summary(p)
    amort_rows, remaining_bal = build_amortization(p)
    proforma_rows, noi_list, cf_list = build_proforma(p, amort_rows)
    exit_rows, irr, em = build_exit_analysis(p, noi_list, cf_list, remaining_bal)
    sens_rows = build_sensitivity(p, noi_list, remaining_bal)

    write_csv("01_project_cost_summary.csv",    cost_rows)
    write_csv("02_loan_amortization.csv",        amort_rows)
    write_csv("03_10yr_proforma_cashflow.csv",   proforma_rows)
    write_csv("04_exit_analysis_returns.csv",    exit_rows)
    write_csv("05_sensitivity_analysis.csv",     sens_rows)

    print("\nKEY METRICS SNAPSHOT")
    print(f"  Total Development Cost : ${total_dev:>14,.0f}")
    print(f"  Year 1 NOI             : ${noi_list[0]:>14,.0f}")
    print(f"  Year 10 NOI            : ${noi_list[-1]:>14,.0f}")
    print(f"  Levered IRR            : {irr:>14.2%}")
    print(f"  Equity Multiple        : {em:>14.2f}x")
    print(f"  Remaining Loan Balance : ${remaining_bal:>14,.0f}")
    print("\nAll CSV files generated successfully.")

if __name__ == "__main__":
    main()
