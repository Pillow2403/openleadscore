"""Download a company website politely and prepare its content for the fit stage (section 8).

Network code (`http`, `robots`, `limiter`, `site`) is kept apart from pure functions that only
transform HTML or text (`urls`, `problems`, `decode`, `links`, `extract`, `signals`, `content`), so
the pure part is tested without a network. Tests inject an `httpx.MockTransport`.
"""
