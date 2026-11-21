# Project Control Center generator

The generator joins the versioned task IDs and roles to live GitHub Issues
and open pull requests read by authenticated GitHub CLI. It never updates
GitHub and embeds only the returned task fields and reviewed evidence images.
The result is a local snapshot with a UTC refresh time. Regenerate it to see
changes. Treat the output as private and keep it out of version control.

Pass `--showcase-url` to add a navigation link from the internal dashboard
to the separate presentation build.

Evidence coverage checks indexed local file references and explicit links in
issue descriptions. The next column resolves open prerequisites against the
GitHub state of the corresponding issues. Filters match both columns.
