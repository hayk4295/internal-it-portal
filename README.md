# Internal IT Portal

A read-only, local service directory for finding the right IT support route. Search descriptions and categories without editing the catalog or posting tickets. Different from a runbook: it tells users **where to go**, not how to execute operational procedures. The included data is fictional.

```text
python portal.py serve
```

Open `http://127.0.0.1:8765/`, search for **laptop**, and select **Hardware**. The server uses loopback only and has no authentication, submission, or credential flows. Don't expose it to a network or use real user data. Search text is not written to a log; it can still appear in browser history. Ctrl+C stops the server.

To inspect an offline HTML snapshot:

```text
python portal.py render --query laptop --category Hardware > directory.html
```

The exported page is a snapshot; interactive filtering requires the localhost server. Use `--config PATH` before a subcommand to load another catalog. Fields are validated and escaped, pages make no external requests, and service contacts display only as text. Requires Python 3.10+, standard library only.

## Exercise

Copy the sample catalog and add a new service under **Hardware**. Start the server using the copy. Verify it is visible under Hardware and disappears for the Access category. Add angle brackets to a description and check that they render as literal text.

```text
python -m unittest discover -v
```
