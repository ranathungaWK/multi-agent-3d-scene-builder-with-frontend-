# tests

All tests run offline. `unit/` tests single modules, `full_runs/` whole runs with a pretend AI team, `resume/` kills
runs and continues them, `security/` attacks the sandbox and the file reader.

`web/` tests the app: `test_server.py` its functions and protection, `test_browser.py` every function in a real browser.
`fake_run.py` is the normal program with a pretend AI team, so no test can call a real model.
