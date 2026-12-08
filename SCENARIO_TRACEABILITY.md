# Gherkin-to-pytest traceability

All 38 named scenarios in the supplied `Automation-Ready Test Cases Org.txt` file are represented below. Scenario Outline examples are expanded through `pytest.mark.parametrize`.

| # | Gherkin scenario | pytest function |
|---:|---|---|
| 1 | Add organization modal shows all expected fields | `test_add_organization_modal_shows_all_expected_fields` |
| 2 | Mandatory fields show an asterisk and optional fields do not | `test_mandatory_fields_have_asterisks_and_address_line_2_does_not` |
| 3 | Cancel closes the Add modal without creating an organization | `test_cancel_add_modal_does_not_create_organization` |
| 4 | Create an organization with mandatory fields only | `test_create_organization_with_mandatory_fields_only` |
| 5 | Create an organization with all fields and a valid logo | `test_create_organization_with_all_fields_and_valid_logo` |
| 6 | Creating an organization with a blank mandatory field is blocked (8 examples) | `test_blank_mandatory_field_blocks_creation` |
| 7 | Address line 2 is optional | `test_address_line_2_is_optional` |
| 8 | Invalid email format is rejected (4 examples) | `test_invalid_email_format_is_rejected` |
| 9 | Invalid mobile number is rejected (3 examples) | `test_invalid_mobile_number_is_rejected` |
| 10 | Invalid postal code is rejected (4 examples) | `test_invalid_postal_code_is_rejected` |
| 11 | Login password rules are enforced (5 examples) | `test_login_password_rules_are_enforced` |
| 12 | Duplicate organization name is rejected (3 examples) | `test_duplicate_organization_name_is_rejected` |
| 13 | Duplicate organization email is rejected (2 examples) | `test_duplicate_organization_email_is_rejected` |
| 14 | Script content in the organization name is not executed | `test_script_content_in_organization_name_is_not_executed` |
| 15 | Logo file type and size rules are enforced (6 examples) | `test_logo_file_type_and_size_rules_are_enforced` |
| 16 | Double-clicking Create makes only one organization | `test_double_clicking_create_makes_only_one_organization` |
| 17 | Edit modal opens prefilled with current values | `test_edit_modal_opens_prefilled_with_current_values` |
| 18 | Update the organization name | `test_update_organization_name` |
| 19 | Saving without changes raises no uniqueness error | `test_saving_without_changes_raises_no_uniqueness_error` |
| 20 | Editing to another organization's unique value is rejected (2 examples) | `test_editing_to_another_organizations_unique_value_is_rejected` |
| 21 | Clearing a mandatory field in Edit is blocked | `test_clearing_mandatory_field_in_edit_is_blocked` |
| 22 | A blank New password keeps the current password | `test_blank_new_password_keeps_current_password` |
| 23 | A valid New password replaces the old one | `test_valid_new_password_replaces_old_password_and_old_password_is_rejected` |
| 24 | A weak New password is rejected | `test_weak_new_password_is_rejected` |
| 25 | Removing the logo shows the letter avatar | `test_removing_logo_shows_letter_avatar_and_restores_logo` |
| 26 | Cancel discards edits | `test_cancel_edit_discards_changes` |
| 27 | Delete confirmation dialog content | `test_delete_confirmation_dialog_content` |
| 28 | Cancel keeps the organization | `test_cancel_delete_keeps_organization` |
| 29 | Confirming delete removes the organization and updates the dashboard | `test_confirming_delete_removes_organization_and_updates_dashboard` |
| 30 | Toggling status to Inactive persists after refresh | `test_status_toggle_to_inactive_persists_after_refresh` |
| 31 | Search by name or email filters the list (4 examples) | `test_search_by_name_or_email_filters_list` |
| 32 | Search with no match shows an empty list | `test_search_with_no_match_shows_empty_list_and_clear_restores_rows` |
| 33 | Pagination with more than 20 organizations | `test_pagination_with_more_than_20_organizations` |
| 34 | Dashboard Organizations card matches the list total | `test_dashboard_organizations_card_matches_list_total` |
| 35 | Creating an organization increments the dashboard count | `test_creating_organization_increments_dashboard_count` |
| 36 | Client and inspector counts match the child pages | `test_client_and_inspector_counts_match_child_pages` |
| 37 | Unauthenticated user is redirected to login | `test_unauthenticated_user_is_redirected_to_login` |
| 38 | Organization-level user cannot open the Organizations page | `test_organization_level_user_cannot_open_organizations_page` |

**Collection count:** 38 named Gherkin scenarios; 69 pytest cases after outline parameterization.
