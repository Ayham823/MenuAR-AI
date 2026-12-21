# Ledger report checks

Run python -m unittest discover -s tests -p test_ledger_reports.py in the
locked environment. The three checks reconstruct all 50 stored metrics for
L10 through L14 from reviewed report fields. They evaluate bookkeeping only.
No raw photos, data acquisition, new training or phone measurements are used.
