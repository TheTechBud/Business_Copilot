r"""Launcher: python src\run_statistics.py   (reads PostgreSQL read-only, writes reports\stats\)"""

from analysis.inputs import load_stats_inputs
from analysis.loan_statistics import run_statistics
from db_config import PROJECT_DIR


def main() -> None:
    print("Reading inputs from PostgreSQL (read-only) ...", flush=True)
    features, activity = load_stats_inputs()
    out = run_statistics(features, activity, PROJECT_DIR / "reports" / "stats")
    for r in out["results"]:
        print(f"\n{r['id']}  {r['question']}\n    {r['test']}\n    {r['statistic']}   {r['effect']}\n    {r['verdict']}")
    print(f"\nReport and figures saved to {PROJECT_DIR / 'reports' / 'stats'}")


if __name__ == "__main__":
    main()
