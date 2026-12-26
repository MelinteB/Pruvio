# Offline Romanian OCR scoring

From backend, run `python -m scripts.receipt_benchmark labels.json scans.json` with two private JSON arrays. Keep them outside version control. Use random case IDs, never a fiscal identifier, user name, photo or coordinates. Prepare at least 100 distinct photos with independent manual labels. Include faint, folded, rotated, supermarket and restaurant receipts. Keep failed attempts. Count one row per photo, including all retries and provider spend converted to millionths of one RON.

Example label

    [{"id":"r1","tags":["weight","decimal","discount","tip"],"total_bani":1080,"items_bani":[1000,-20,100],"expected_credits":1}]

Example scan

    [{"id":"r1","accepted":true,"total_bani":1080,"items_bani":[1000,-20,100],"corrections":0,"elapsed_ms":5000,"provider_calls":1,"cost_micros_ron":12000,"credits":1}]

Use raw pre-correction totals and extended line amounts including discounts and tips exactly once. A failed scan requires accepted=false, elapsed_ms, provider_calls, cost_micros_ron and credits. Record credit deltas against the label's plan expectation. A missing result counts as failure and leaves cost and credit coverage incomplete. Compare exact amounts independently of order. Item names and price-to-name associations still require manual review. Sample completeness only measures coverage. Investigate every mismatched credit or unreconciled sum before launch.
