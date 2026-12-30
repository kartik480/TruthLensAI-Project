# C2PA trust lists

Unchanged copies of the official lists, downloaded on 30 December 2026 from
[c2pa-org/conformance-public](https://github.com/c2pa-org/conformance-public/tree/main/trust-list),
published by the C2PA under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Latest change to the signer list at that time: commit `0b7dcb2b`, 21 December 2026.

| File | Original name | Use |
|---|---|---|
| `signers.pem` | `C2PA-TRUST-LIST.pem` | Who may sign Content Credentials |
| `timestamps.pem` | `C2PA-TSA-TRUST-LIST.pem` | Who may state when something was signed |

The app never downloads these. With an old copy, a newer signer shows as "cannot be verified", and a signer that was
removed from the list still shows as recognised. Replace both files to update.
