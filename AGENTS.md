# GRAFITE Corda development

Work on develop. Reserve main for explicitly approved consolidation.
Read docs/STATUS.md before editing and update it in every increment.
Keep docs/ROADMAP.md current with implemented features and proposed work.
Record the baseline, decisions, checks actually run, open issues and next
executable step. Keep historical measurement reports reproducible.

Use English for code, identifiers, tests, comments, UI and documentation.
Keep legacy spellings at input boundaries. Follow GRAFITE conventions,
PEP 8 for Python and camelCase for browser functions. Group related
changes with their tests and documentation.

Run ./audit/check_all.sh, ./audit/check_native.sh and git diff --check.
Run the socket tests separately where loopback is available.
Report hardware, browser and hosted CI results separately. Keep generated
data under develop/output/.
