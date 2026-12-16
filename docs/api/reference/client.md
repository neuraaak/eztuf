# Client

Update client: checks for updates, downloads them through python-tuf and installs them.

The optional Rust GUI is selected with `download_and_apply_update(gui=True)`.
Python still downloads and verifies targets with TUF. The native window confirms
installation and waits for this Python process to finish before changing files.
See [GUI handoff](updater.md#install-with-the-native-gui) for appearance, restart
and fallback options. The historical installer remains the default.

## 🔍 API

::: eztuf.client.Client
    options:
      show_source: false
      show_root_heading: true
      show_root_full_path: false
      show_symbol_type_heading: true
      show_symbol_type_toc: true
      members_order: source
      group_by_category: true
      show_category_heading: true
      show_if_no_docstring: false
      show_signature_annotations: true
      separate_signature: true
      signature_crossrefs: true
      merge_init_into_class: true
      docstring_style: google
      docstring_section_style: table

::: eztuf.client.AuthUrllib3Fetcher
    options:
      show_source: false
      show_root_heading: true
      show_root_full_path: false
      show_symbol_type_heading: true
      show_symbol_type_toc: true
      members_order: source
      group_by_category: true
      show_category_heading: true
      show_if_no_docstring: false
      show_signature_annotations: true
      separate_signature: true
      signature_crossrefs: true
      merge_init_into_class: true
      docstring_style: google
      docstring_section_style: table
