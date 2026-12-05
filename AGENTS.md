# Ferroviere AI development rules

These rules apply across this repository. They adapt the shared rules from
Hai Solo Questo and GainPace to Ferroviere's Django and HTMX stack.

## Simplicity and scope

- Make the smallest complete change in the feature that owns the behavior.
  Reuse existing templates, styles, and Python logic. Extract a helper only
  when it makes the workflow easier to understand or protects a real boundary.
- Keep provider requests and parsing out of templates. Use Django templates,
  shared CSS, and declarative HTMX for browser interactions. Standard links
  and forms should work without JavaScript.
- Preserve accessibility, validation, existing URLs, and unrelated changes.
  Treat provider errors, unavailable data, and an empty result as distinct
  outcomes. Verify external integrations against real responses where available.
- Follow the existing screen's layout, labels, and shared focus and spacing
  styles. Review UI changes in a browser at desktop, 390 px, and 320 px widths.
- Write all user-facing interface text in Italian, including accessibility
  labels, validation, and status messages. Call the train lookup page
  "Ricerca treno". Keep code, technical documentation, and conversation in English.

## Verification and delivery

- Work in the current checkout on `main` unless the user asks otherwise.
  Announce a short, numbered plan for multi-step changes and report the
  completion percentage of each task at each checkpoint.
- For behavior changes, write a focused regression test and confirm it fails
  before fixing the behavior. Test observable outcomes. Keep fixtures small
  and avoid tests that just mirror code or CSS.
- Before delivery, run `python manage.py check`, `python manage.py test`,
  and `python manage.py collectstatic --noinput` for application changes.
  Check both working and staged diffs for whitespace errors. Repeat checks
  only when work changes or a concern calls for another check.
- Commit verified changes and push each working checkpoint. Report what
  was verified, including any external check that was blocked.
- Run the full Django test suite before every push. Push only if it passes.
