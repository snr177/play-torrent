# Security

Play Torrent runs a web server on your computer. It is designed to accept connections only from your own computer:

- it listens on `127.0.0.1` only and rejects requests for other host names (DNS rebinding);
- requests that change something require a custom header that other websites cannot send;
- video and thumbnail URLs require secret tokens;
- library file ids cannot point outside the library folder.

If you find a way around any of these, please **don't open a public issue**. Report it privately through
GitHub's "Report a vulnerability" button on the repository's Security tab.
