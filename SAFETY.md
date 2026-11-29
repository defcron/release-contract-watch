# Execution limits

- Requests use HTTPS GET against the fixed `api.github.com` host. Redirects are disabled.
- Release descriptions, asset download URLs, and response text never become commands, instructions, or destinations.
- The check uses a 45-second overall deadline, limits each response to 2 MB, and tries a transient failure at most three times. A rate-limit response or upstream retry instruction ends the run as unverified.
- Ctrl+C and SIGTERM interrupt the check. The program writes reports by replacing a temporary file in the output directory.
