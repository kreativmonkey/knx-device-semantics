## Device and changes

List the manufacturer, order number, ETS application number and covered versions.
Summarize the functions you mapped and link the public source.

## Checklist

- [ ] `uv run kds validate --full <device-directory>` and `uv run kds validate` passed.
- [ ] Public source cited and verification level recorded.
- [ ] Each committed fingerprint contains the referenced subset or the full OpenKNX
  fingerprint. The diff contains
  no product files or manufacturer text, including generated scaffold comments.
- [ ] The family checklist is filled for each covered version. If no family exists,
  the PR describes which features were checked.
