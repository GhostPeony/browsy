---
name: fill-web-forms
description: Fill in any web form, application or questionnaire in the browser quickly and correctly with the browsy tools.
kind: execution
profiles: browser_use
---
Open the page, then use two tools for the whole form. If they are not listed yet, call search_tools once with "browsy read_form fill_form".

1. mcp_browsy_read_form lists every field with a number. Do not call browser state or content first.
2. mcp_browsy_fill_form fills every field in one call. Use the numbers from the list. A field's exact name also works. Do not fill fields one at a time with the browser tool.

fill_form answers with what each field now holds, read back from the page. Check that every value is beside the right name. If one is not, correct those fields with fill_form. When all are right, the form is done: do not read it again or retype anything. If it lists a field as NOT SET, or new fields as available, call fill_form again for those fields only.

A page may change capitals or punctuation, such as "DUNLEVY & SONS" for "Dunlevy & Sons" or "2,350.00" for "2350". That is a correct value.

After filling, never open the address again or reload the page: that empties the form. If you are asked to check it, use mcp_browsy_read_form.

Put each detail in the box made for it. If there is a separate box for a middle initial, an apartment number or a phone extension, use it and keep that detail out of the other box.

Leave fields alone when the request gives no value for them. Never submit unless the request says to. Finish with one or two sentences.
