# Independent benchmark

**There is no test data here, on purpose. No independent test data exists and no benchmark has been run.**
Rules, formats and commands: [M19_INDEPENDENT_BENCHMARK_PROTOCOL.md](../../docs/M19_INDEPENDENT_BENCHMARK_PROTOCOL.md).

| Place | Content | In Git |
|---|---|---|
| `evaluate.py` | Checks a dataset and scores saved answers. Tests: `backend/tests/test_benchmark.py` | Yes |
| `used_data.json`, `used_media.csv` | What was used in development. New data is compared with it | Yes |
| `dataset_versions.csv` | Fingerprint of each frozen dataset | Yes |
| `templates/` | Empty tables and forms. The tables hold column names only | Yes |
| `registrations/` | Test plans, committed before the labels are opened | Yes |
| `results/` | Reports and run records | Yes, after the run |
| `test_use_log.csv` | One line each time a test set is opened. The tool writes it | Yes |
| `../datasets/benchmark/` | Files, claims, passages, cases and labels | **No.** Git ignores it. Keep a second copy elsewhere |

Never put test claims, test labels or passages in this folder: the repository is public and the app searches the web.
