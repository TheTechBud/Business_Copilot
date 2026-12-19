"""
make_mini_berka.py — Generate tiny, synthetic Berka fixture files for CI mechanics tests (T4.2).

Creates synthetic, small .asc files with the exact schema and quirks of the real Berka dataset:
  - 5 districts (including '?' placeholder in unemployment columns)
  - 20 accounts across the districts
  - 25 clients (males and females, where month + 50 represents female birth numbers)
  - 25 dispositions (OWNER and DISPONENT)
  - 6 credit/debit cards (with 'YYMMDD 00:00:00' timestamp format)
  - 6 loans (statuses A, B, C, D)
  - 30 standing orders (with various k_symbols, empty strings, and spaces)
  - 340 transactions (PRIJEM, VYDAJ, and the special VYBER type; realistic running balance)

Deterministic generation via random.seed(42).
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import random


def generate_mini_berka(output_dir: Path) -> dict[str, int]:
    """Generates synthetic Berka files into output_dir. Returns row counts."""
    random.seed(42)
    output_dir.mkdir(parents=True, exist_ok=True)
    counts = {}

    # 1. district.asc
    # Header: A1;A2;A3;A4;A5;A6;A7;A8;A9;A10;A11;A12;A13;A14;A15;A16
    district_path = output_dir / "district.asc"
    districts = [
        (1, "Hl.m. Praha", "Prague", "1204953", "0", "0", "0", "1", "1", "100.0", "12541", "0.29", "0.43", "167", "85677", "99107"),
        (2, "Benesov", "central Bohemia", "88884", "80", "26", "6", "2", "5", "46.7", "8507", "1.67", "1.85", "132", "2159", "2674"),
        (3, "Beroun", "central Bohemia", "75232", "55", "26", "4", "1", "5", "51.4", "8555", "?", "2.21", "111", "2824", "2813"),
        (4, "Kladno", "central Bohemia", "149892", "63", "16", "6", "2", "6", "67.4", "9181", "3.32", "4.01", "124", "5892", "5610"),
        (5, "Kolin", "central Bohemia", "95616", "65", "30", "4", "1", "6", "51.4", "8544", "2.11", "2.43", "118", "2616", "3040"),
    ]
    with district_path.open("w", encoding="latin-1", newline="") as f:
        f.write("A1;A2;A3;A4;A5;A6;A7;A8;A9;A10;A11;A12;A13;A14;A15;A16\n")
        for row in districts:
            quoted = [f'"{col}"' if any(c.isalpha() or c in " .?" for c in str(col)) else str(col) for col in row]
            f.write(";".join(quoted) + "\n")
    counts["district"] = len(districts)

    # 2. account.asc
    # Header: "account_id";"district_id";"frequency";"date"
    account_path = output_dir / "account.asc"
    accounts = []
    freq_options = ["POPLATEK MESICNE", "POPLATEK TYDNE", "POPLATEK PO OBRATU"]
    for acc_id in range(1, 21):
        dist_id = ((acc_id - 1) % 5) + 1
        freq = freq_options[acc_id % 3]
        date_val = 930100 + acc_id  # YYMMDD (930101 to 930120)
        accounts.append((acc_id, dist_id, freq, date_val))

    with account_path.open("w", encoding="latin-1", newline="") as f:
        f.write('"account_id";"district_id";"frequency";"date"\n')
        for acc_id, dist_id, freq, d in accounts:
            f.write(f'{acc_id};{dist_id};"{freq}";{d}\n')
    counts["account"] = len(accounts)

    # 3. client.asc
    # Header: "client_id";"birth_number";"district_id"
    # Females have month + 50 (e.g. 706213 -> 1970, month 12, day 13)
    client_path = output_dir / "client.asc"
    clients = []
    for client_id in range(1, 26):
        dist_id = ((client_id - 1) % 5) + 1
        yy = 50 + (client_id * 2) % 45  # 50 to 94
        day = (client_id % 27) + 1
        if client_id % 2 == 0:
            mm = (client_id % 12) + 1 + 50  # female
        else:
            mm = (client_id % 12) + 1       # male
        b_num = f"{yy:02d}{mm:02d}{day:02d}"
        clients.append((client_id, b_num, dist_id))

    with client_path.open("w", encoding="latin-1", newline="") as f:
        f.write('"client_id";"birth_number";"district_id"\n')
        for c_id, b_num, d_id in clients:
            f.write(f'{c_id};"{b_num}";{d_id}\n')
    counts["client"] = len(clients)

    # 4. disp.asc
    # Header: "disp_id";"client_id";"account_id";"type"
    disp_path = output_dir / "disp.asc"
    disps = []
    # First 20 are primary owners for accounts 1..20
    for i in range(1, 21):
        disps.append((i, i, i, "OWNER"))
    # 5 disponents
    for i in range(21, 26):
        target_acc = i - 20
        disps.append((i, i, target_acc, "DISPONENT"))

    with disp_path.open("w", encoding="latin-1", newline="") as f:
        f.write('"disp_id";"client_id";"account_id";"type"\n')
        for d_id, c_id, a_id, d_type in disps:
            f.write(f'{d_id};{c_id};{a_id};"{d_type}"\n')
    counts["disp"] = len(disps)

    # 5. card.asc
    # Header: "card_id";"disp_id";"type";"issued"
    # Issued format has time suffix 'YYMMDD 00:00:00'
    card_path = output_dir / "card.asc"
    cards = []
    card_types = ["classic", "junior", "gold"]
    for c_idx, disp_id in enumerate([1, 3, 5, 7, 21, 22], start=1):
        ctype = card_types[c_idx % 3]
        # Real format is "YYMMDD 00:00:00" (e.g. "931107 00:00:00"); month must be 01-12.
        issued = f"94{((c_idx - 1) % 12) + 1:02d}15 00:00:00"
        cards.append((c_idx, disp_id, ctype, issued))

    with card_path.open("w", encoding="latin-1", newline="") as f:
        f.write('"card_id";"disp_id";"type";"issued"\n')
        for card_id, disp_id, ctype, issued in cards:
            f.write(f'{card_id};{disp_id};"{ctype}";{issued}\n')
    counts["card"] = len(cards)

    # 6. loan.asc
    # Header: "loan_id";"account_id";"date";"amount";"duration";"payments";"status"
    # Statuses: A (finished/good), B (finished/default), C (running/good), D (running/distress)
    loan_path = output_dir / "loan.asc"
    loans = [
        (101, 1, 940510, 50000.0, 12, 4166.67, "A"),
        (102, 2, 950615, 96000.0, 24, 4000.00, "B"),
        (103, 3, 960720, 120000.0, 36, 3333.33, "C"),
        (104, 4, 970825, 240000.0, 48, 5000.00, "D"),
        (105, 5, 980110, 60000.0, 12, 5000.00, "A"),
        (106, 6, 980215, 180000.0, 60, 3000.00, "C"),
    ]
    with loan_path.open("w", encoding="latin-1", newline="") as f:
        f.write('"loan_id";"account_id";"date";"amount";"duration";"payments";"status"\n')
        for l_id, a_id, d, amt, dur, pay, st in loans:
            f.write(f'{l_id};{a_id};{d};{amt:.0f};{dur};{pay:.2f};"{st}"\n')
    counts["loan"] = len(loans)

    # 7. order.asc
    # Header: "order_id";"account_id";"bank_to";"account_to";"amount";"k_symbol"
    order_path = output_dir / "order.asc"
    orders = []
    ksymbols_order = ["SIPO", "LEASING", "POJISTNE", "UVER", "", " "]
    banks = ["AB", "CD", "EF", "GH", "IJ"]
    for o_id in range(1, 31):
        a_id = ((o_id - 1) % 20) + 1
        bank = banks[o_id % len(banks)]
        acc_to = f"{10000000 + o_id * 12345}"
        amt = 500.0 + (o_id * 75.5)
        ksym = ksymbols_order[o_id % len(ksymbols_order)]
        orders.append((o_id, a_id, bank, acc_to, amt, ksym))

    with order_path.open("w", encoding="latin-1", newline="") as f:
        f.write('"order_id";"account_id";"bank_to";"account_to";"amount";"k_symbol"\n')
        for o_id, a_id, bank, acc_to, amt, ksym in orders:
            f.write(f'{o_id};{a_id};"{bank}";"{acc_to}";{amt:.2f};"{ksym}"\n')
    counts["order"] = len(orders)

    # 8. trans.asc
    # Header: "trans_id";"account_id";"date";"type";"operation";"amount";"balance";"k_symbol";"bank";"account"
    trans_path = output_dir / "trans.asc"
    transactions = []
    t_id = 1
    trans_ksymbols = ["", " ", "SIPO", "SLUZBY", "POJISTNE", "UROK", "SANKC. UROK"]

    # Initial opening deposit for every account
    balances = {}
    for a_id in range(1, 21):
        opening_amt = 10000.0 + (a_id * 500.0)
        balances[a_id] = opening_amt
        transactions.append((
            t_id, a_id, 930101 + a_id, "PRIJEM", "VKLAD", opening_amt, opening_amt, "", "", ""
        ))
        t_id += 1

    # Generate multi-year transaction flow per account
    for a_id in range(1, 21):
        for step in range(1, 17):
            year = 93 + (step % 6)
            month = (step % 12) + 1
            day = (step * 2) % 28 + 1
            date_int = year * 10000 + month * 100 + day

            # Interleave credits, normal withdrawals, and VYBER
            if step % 3 == 0:
                t_type = "PRIJEM"
                op = "PREVOD Z UCTU" if step % 2 == 0 else "VKLAD"
                amt = 2000.0 + (step * 150.0)
                balances[a_id] += amt
                bank = "AB" if op == "PREVOD Z UCTU" else ""
                acc_num = "12345678" if op == "PREVOD Z UCTU" else ""
                ksym = trans_ksymbols[step % len(trans_ksymbols)]
            elif step % 4 == 0:
                # Awkward case: type='VYBER' (withdrawal in cash)
                t_type = "VYBER"
                op = "VYBER"
                amt = 500.0 + (step * 50.0)
                balances[a_id] -= amt
                bank = ""
                acc_num = ""
                ksym = ""
            else:
                t_type = "VYDAJ"
                op = "PREVOD NA UCET" if step % 2 == 0 else "VYBER"
                amt = 800.0 + (step * 80.0)
                balances[a_id] -= amt
                bank = "CD" if op == "PREVOD NA UCET" else ""
                acc_num = "87654321" if op == "PREVOD NA UCET" else ""
                ksym = trans_ksymbols[step % len(trans_ksymbols)]

            transactions.append((
                t_id, a_id, date_int, t_type, op, amt, round(balances[a_id], 2), ksym, bank, acc_num
            ))
            t_id += 1

    with trans_path.open("w", encoding="latin-1", newline="") as f:
        f.write('"trans_id";"account_id";"date";"type";"operation";"amount";"balance";"k_symbol";"bank";"account"\n')
        for tr in transactions:
            t_id, a_id, d, t_type, op, amt, bal, ksym, bank, acc = tr
            b_str = f'"{bank}"' if bank else ""
            acc_str = f'"{acc}"' if acc else ""
            ks_str = f'"{ksym}"' if ksym != "" else '""'
            f.write(f'{t_id};{a_id};{d};"{t_type}";"{op}";{amt:.2f};{bal:.2f};{ks_str};{b_str};{acc_str}\n')
    counts["trans"] = len(transactions)

    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic mini Berka fixture dataset.")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "mini_raw",
                        help="Target directory for synthetic .asc files")
    args = parser.parse_args()

    generated_counts = generate_mini_berka(args.out_dir)
    print(f"Generated synthetic mini Berka dataset in {args.out_dir}:")
    for tbl, count in generated_counts.items():
        print(f"  {tbl}.asc: {count} rows")
